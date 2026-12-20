#!/usr/bin/env python3
"""Validate structured vocabulary records and protect the historical baseline."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from contextlib import closing
if __package__:
    from .library import ROOT, VOCAB, REVIEWS, connect, entries
else:
    from library import ROOT, VOCAB, REVIEWS, connect, entries

BASELINE = ROOT / ".vocab-baseline.json"
IPA_RE = re.compile(r"音标\s*[:：].*?/[^\n]+/")

REQUIRED = {
    "meaning": "中文意思",
    "pronunciation": "读音",
    "syllables": "分开读",
    "part_of_speech": "词性",
    "word_formation": "构词分析",
    "example": "例句",
    "memory": "记忆提示",
}

CORE_REQUIRED = {
    "word_formation": "构词分析",
    "meaning": "中文意思",
    "pronunciation": "读音",
    "syllables": "分开读",
    "part_of_speech": "词性",
    "example": "例句",
}


def violation(entry, rule_id, detail):
    content = json.dumps(entry["fields"], ensure_ascii=False, sort_keys=True)
    return {
        "rule_id": rule_id,
        "date": entry["date"],
        "word": entry["word"],
        "content_hash": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "detail": detail,
    }


def check_entry(entry):
    result = []
    fields = entry["fields"]
    groups = []
    previous_depth = -1
    for field in fields:
        depth = field["depth"]
        if depth > previous_depth + 1 or depth not in (0, 1, 2):
            result.append(violation(entry, "depth", "子字段缺少上级字段"))
        previous_depth = depth
        if depth == 0:
            groups.append((field, []))
        elif groups:
            groups[-1][1].append(field)
        if field["name"].endswith("例句"):
            if not field.get("translation") or re.search(r"[\u3400-\u9fff]", field["value"]):
                result.append(violation(entry, "example_translation", "例句英文和译文必须分列"))
    top = {field["name"]: field["value"] for field, _ in groups}
    for rule_id, label in REQUIRED.items():
        if not top.get(label, "").strip():
            result.append(violation(entry, f"required_{rule_id}", f"缺少字段：{label}"))
    if "读音" in top and not IPA_RE.search(top["读音"]):
        result.append(violation(entry, "pronunciation_ipa", "读音字段必须包含 IPA 音标"))
    pos = top.get("词性", "")
    if re.search("[；;]", pos) and "不同词性意思" not in top:
        result.append(violation(entry, "polysemy_meanings", "多词性必须分别说明不同词性意思"))
    word = entry["word"].strip().lower()
    body = "\n".join(f"{f['name']}：{f['value']}" for f in fields)
    pos_is_verb = re.search(
        r"\bverb\b|动词(?:\s|；|;|，|,|$)|\bgerund\b|动名词|past tense|past participle", pos, re.I)
    explicit_form = re.search(r"过去式|过去分词|第三人称单数|ing 形式|变化形式|当前形式", body, re.I)
    if pos_is_verb and (re.search(r"(?:s|es|ies|ed|ing)$", word) or explicit_form):
        form_fields = {"current": "当前形式", "base": "动词原形",
                       "paradigm": "动词变化", "passive": "被动常用形式"}
        for field_id, label in form_fields.items():
            if not re.search(re.escape(label), body):
                result.append(violation(entry, f"verb_form_{field_id}", f"动词变化形式缺少字段：{label}"))
    for field, children in groups:
        if field["name"] not in {"核心动词", "核心形容词", "核心词"}:
            continue
        nested = {c["name"]: c["value"] for c in children if c["depth"] == 1}
        missing = [label for label in CORE_REQUIRED.values() if not nested.get(label)]
        if field["name"] == "核心动词" and not nested.get("动词变化"):
            missing.append("动词变化")
        if missing:
            result.append(violation(entry, "core_details",
                f"{field['name']} {field['value']} 缺少子字段：{'、'.join(missing)}"))
        if "读音" in nested and not IPA_RE.search(nested["读音"]):
            result.append(violation(entry, "core_pronunciation_ipa", f"{field['name']}的读音必须包含 IPA 音标"))
    for line in body.splitlines():
        no_suffix = re.search(r"没有|无|不含|不可可靠拆分|不建议硬拆|无法可靠拆分", line)
        if "后缀" in line and not no_suffix and not re.search(r"名词|形容词|动词|副词|表示|功能|作用|含义|意思", line):
            result.append(violation(entry, "suffix_function", "后缀说明必须包含词性功能和大致含义"))
            break
    if not re.search(r"核心(?:动词|形容词|词)(?:说明)?\s*[:：]|这是(?:基础词|基础动词|复合词)", body):
        result.append(violation(entry, "core_word_marker", "必须明确核心词，或说明是基础词、基础动词、复合词"))
    return result


def check_database(db):
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("SQLite integrity check failed")


def all_violations(db=None):
    if db is None:
        with closing(connect(REVIEWS)) as reviews:
            check_database(reviews)
            reviews.execute("SELECT word,interval,due,reviews,streak,last,updated_at FROM review_progress")
        with closing(connect()) as library:
            return all_violations(library)
    check_database(db)
    if not db.execute("SELECT 1 FROM entries LIMIT 1").fetchone():
        raise ValueError("Empty vocabulary database")
    return [v for e in entries(db) for v in check_entry(e)]


def key(v):
    return (v["rule_id"], v["date"], v["word"], v["content_hash"])


def load_baseline():
    if not BASELINE.exists():
        return set()
    data = json.loads(BASELINE.read_text(encoding="utf-8"))
    return {key(v) for v in data.get("violations", [])}


def baseline_update_allowed(old_keys, violations):
    """Return whether a new baseline only removes known violation keys."""
    return {key(v) for v in violations}.issubset(old_keys)


def baseline_keys_are_subset(candidate, reference):
    """Pure set check used for both on-disk and HEAD baseline protection."""
    return set(candidate).issubset(set(reference))


def load_head_baseline_keys():
    if not (ROOT / ".git").exists():
        return None
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "show", "HEAD:.vocab-baseline.json"],
        capture_output=True, text=True, encoding="utf-8",
    )
    if proc.returncode == 0:
        data = json.loads(proc.stdout)
        return {key(v) for v in data.get("violations", [])}
    if "does not exist" in proc.stderr or "exists on disk, but not in 'HEAD'" in proc.stderr:
        return None
    raise RuntimeError(proc.stderr.strip() or "unable to read HEAD baseline")


def write_baseline(violations):
    old_keys = load_baseline()
    if BASELINE.exists() and not baseline_update_allowed(old_keys, violations):
        raise ValueError("refusing to expand baseline: new or changed violation key detected")
    head_keys = load_head_baseline_keys()
    if head_keys is not None and not baseline_keys_are_subset((key(v) for v in violations), head_keys):
        raise ValueError("refusing to expand baseline beyond Git HEAD baseline")
    data = {"version": 1, "source": VOCAB.name, "violations": violations}
    BASELINE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("check", "baseline"))
    args = parser.parse_args()
    violations = all_violations()
    if args.command == "baseline":
        try:
            write_baseline(violations)
        except (ValueError, RuntimeError) as exc:
            print(f"baseline failed: {exc}", file=sys.stderr)
            return 1
        print(f"baseline: recorded {len(violations)} violation(s)")
        return 0
    current_keys = {key(v) for v in violations}
    head_keys = load_head_baseline_keys()
    if head_keys is not None and not baseline_keys_are_subset(current_keys, head_keys):
        print("check failed: current baseline would expand beyond Git HEAD baseline", file=sys.stderr)
        return 1
    fresh = [v for v in violations if key(v) not in load_baseline()]
    if fresh:
        for v in fresh:
            print(f"{v['date']} / {v['word']} / {v['rule_id']}: {v['detail']}", file=sys.stderr)
        print(f"check failed: {len(fresh)} new or changed violation(s)", file=sys.stderr)
        return 1
    print(f"check passed: {len(violations)} known violation(s), 0 new")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
