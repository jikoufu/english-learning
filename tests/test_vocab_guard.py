import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
import vocab_guard
import library


def entry(word, body):
    fields = []
    for line in body.splitlines():
        name, value = line.strip().removeprefix("- ").split("：", 1)
        translation = None
        if name == "例句":
            english, translation = value.split(". ", 1)
            value = english + "."
        fields.append({"depth": (len(line) - len(line.lstrip())) // 2, "name": name,
                       "value": value, "translation": translation})
    return {"date": "2026-08-20", "word": word, "fields": fields}


LEGAL = """- 中文意思：测试
- 读音：TES-t；音标：/test/
- 分开读：test，重音在 TES
- 词性：名词 noun；动词 verb
- 不同词性意思：名词：测试；动词：测试
- 构词分析：这是基础词，没有单独的核心动词。
- 核心词说明：这是基础词，核心意思是测试。
- 例句：This is a test. 这是测试。
- 记忆提示：test 就是测试。
"""

CORE_VERB = """- 中文意思：测试过程
- 读音：TES-ting；音标：/ˈtestɪŋ/
- 分开读：test-ing，重音在 TES
- 词性：名词 noun
- 构词分析：test + -ing，表示测试过程。
- 核心动词：test
  - 构词分析：test 是基础动词，核心意思是测试。
  - 中文意思：测试
  - 读音：TEST；音标：/test/
  - 分开读：test，单音节
  - 词性：动词 verb
  - 动词变化：test / tests / testing / tested / tested
  - 例句：We test the code. 我们测试代码。
- 例句：Testing takes time. 测试需要时间。
- 记忆提示：test 是测试。
"""


class VocabGuardTests(unittest.TestCase):
    def test_legal_entry_passes(self):
        self.assertEqual(vocab_guard.check_entry(entry("test", LEGAL)), [])

    def test_missing_field_fails(self):
        self.assertTrue(any(v["rule_id"] == "required_memory" for v in vocab_guard.check_entry(entry("test", LEGAL.replace("- 记忆提示：test 就是测试。\n", "")))))

    def test_polysemy_must_be_defined(self):
        body = LEGAL.replace("- 不同词性意思：名词：测试；动词：测试\n", "")
        self.assertTrue(any(v["rule_id"] == "polysemy_meanings" for v in vocab_guard.check_entry(entry("test", body))))

    def test_changed_baseline_hash_is_not_allowed(self):
        e = entry("test", LEGAL.replace("- 记忆提示：test 就是测试。\n", ""))
        v = vocab_guard.check_entry(e)
        changed = dict(v[0], content_hash="changed")
        self.assertNotEqual(vocab_guard.key(changed), vocab_guard.key(v[0]))

    def test_baseline_cannot_expand(self):
        old = {("rule", "2026-08-20", "test", "old")}
        new = [{"rule_id": "rule", "date": "2026-08-20", "word": "test", "content_hash": "new"}]
        self.assertFalse(vocab_guard.baseline_update_allowed(old, new))
        self.assertTrue(vocab_guard.baseline_update_allowed(old, []))

    def test_verb_form_requires_every_field(self):
        body = LEGAL.replace("词性：名词 noun；动词 verb", "词性：动词 verb").replace("- 不同词性意思：名词：测试；动词：测试\n", "")
        body += "- 当前形式：made 的过去式\n"
        errors = {v["rule_id"] for v in vocab_guard.check_entry(entry("made", body))}
        self.assertIn("verb_form_base", errors)
        self.assertIn("verb_form_paradigm", errors)
        self.assertIn("verb_form_passive", errors)

    def test_noun_plural_is_not_verb_form(self):
        body = LEGAL.replace("词性：名词 noun；动词 verb", "词性：名词 noun").replace("- 不同词性意思：名词：测试；动词：测试\n", "")
        self.assertFalse(any(v["rule_id"].startswith("verb_form_") for v in vocab_guard.check_entry(entry("tests", body))))

    def test_noun_plural_with_current_form_is_not_verb_form(self):
        body = LEGAL.replace("词性：名词 noun；动词 verb", "词性：名词 noun").replace("- 不同词性意思：名词：测试；动词：测试\n", "")
        body += "- 当前形式：test 的复数形式\n- 单数形式：test\n"
        self.assertFalse(any(v["rule_id"].startswith("verb_form_") for v in vocab_guard.check_entry(entry("tests", body))))

    def test_adverb_does_not_match_verb(self):
        body = LEGAL.replace("词性：名词 noun；动词 verb", "词性：副词 adverb").replace("- 不同词性意思：名词：测试；动词：测试\n", "")
        self.assertFalse(any(v["rule_id"].startswith("verb_form_") for v in vocab_guard.check_entry(entry("apropos", body))))

    def test_gerund_requires_verb_form_fields(self):
        body = LEGAL.replace("词性：名词 noun；动词 verb", "词性：名词 noun；动名词 gerund")
        errors = {v["rule_id"] for v in vocab_guard.check_entry(entry("monitoring", body))}
        self.assertIn("verb_form_current", errors)
        self.assertIn("verb_form_base", errors)
        self.assertIn("verb_form_paradigm", errors)
        self.assertIn("verb_form_passive", errors)

    def test_negative_suffix_statement_is_allowed(self):
        body = LEGAL.replace("- 构词分析：这是基础词，没有单独的核心动词。\n", "- 构词分析：这是基础词，没有可可靠拆分的现代英语后缀。\n")
        self.assertFalse(any(v["rule_id"] == "suffix_function" for v in vocab_guard.check_entry(entry("test", body))))

    def test_nested_polysemy_does_not_satisfy_outer_field(self):
        body = LEGAL.replace("- 不同词性意思：名词：测试；动词：测试\n", "  - 不同词性意思：名词：测试；动词：测试\n")
        self.assertTrue(any(v["rule_id"] == "polysemy_meanings" for v in vocab_guard.check_entry(entry("test", body))))

    def test_complete_core_verb_passes(self):
        self.assertEqual(vocab_guard.check_entry(entry("testing", CORE_VERB)), [])

    def test_core_details_must_be_nested(self):
        body = CORE_VERB.replace("  - 构词分析：test 是基础动词，核心意思是测试。", "- 构词分析：test 是基础动词，核心意思是测试。")
        self.assertTrue(any(v["rule_id"] == "core_details" for v in vocab_guard.check_entry(entry("testing", body))))

    def test_core_pronunciation_requires_ipa(self):
        body = CORE_VERB.replace("  - 读音：TEST；音标：/test/", "  - 读音：TEST")
        self.assertTrue(any(v["rule_id"] == "core_pronunciation_ipa" for v in vocab_guard.check_entry(entry("testing", body))))

    def test_dates_keep_independent_entries(self):
        db = self.library_copy()
        item = entry("test", LEGAL)
        library.append_entries(db, "2030-01-01", [item])
        library.append_entries(db, "2030-01-02", [item])
        library.append_entries(db, "2030-01-02", [entry("sample", LEGAL)])
        self.assertEqual(list(db.execute(
            "SELECT study_date, position, word FROM entries WHERE study_date >= '2030-01-01' ORDER BY study_date,position"
        )), [("2030-01-01", 1, "test"), ("2030-01-02", 1, "test"), ("2030-01-02", 2, "sample")])

    def library_copy(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        source = library.connect()
        self.addCleanup(source.close)
        source.backup(db)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def test_invalid_batch_rolls_back_entire_day(self):
        db = self.library_copy()
        item = entry("sample", LEGAL)
        item["fields"].pop()
        with self.assertRaises(ValueError):
            library.append_entries(db, "2030-01-04", [entry("test", LEGAL), item])
        self.assertIsNone(db.execute("SELECT 1 FROM study_days WHERE study_date='2030-01-04'").fetchone())

    def test_example_requires_translation(self):
        db = self.library_copy()
        item = entry("sample", LEGAL)
        item["fields"][-2]["translation"] = None
        with self.assertRaises(sqlite3.IntegrityError):
            library.append_entries(db, "2030-01-05", [item])

    def test_library_preserves_repeated_examples(self):
        db = self.library_copy()
        release = next(e for e in library.entries(db) if e["word"] == "release" and e["date"] == "2026-12-20")
        examples = [f for f in release["fields"] if f["name"] == "例句"]
        self.assertEqual([f["value"] for f in examples],
                         ["We release a new version every month.", "The latest release fixes several bugs."])
        self.assertTrue(all(f["translation"] for f in examples))

    def test_invalid_field_depth_fails(self):
        item = entry("test", LEGAL)
        item["fields"][-1]["depth"] = 2
        self.assertIn("depth", {e["rule_id"] for e in vocab_guard.check_entry(item)})

    def test_nested_meaning_does_not_satisfy_outer_field(self):
        body = LEGAL.replace("- 中文意思：测试\n", "  - 中文意思：内部测试\n")
        self.assertTrue(any(v["rule_id"] == "required_meaning" for v in vocab_guard.check_entry(entry("test", body))))

    def test_nested_ipa_does_not_satisfy_outer_pronunciation(self):
        body = LEGAL.replace("- 读音：TES-t；音标：/test/\n", "- 读音：TES-t\n  - 读音：内部；音标：/test/\n")
        self.assertTrue(any(v["rule_id"] == "pronunciation_ipa" for v in vocab_guard.check_entry(entry("test", body))))

    def test_baseline_candidate_must_be_head_subset(self):
        self.assertTrue(vocab_guard.baseline_keys_are_subset({("a",)}, {("a",), ("b",)}))
        self.assertFalse(vocab_guard.baseline_keys_are_subset({("c",)}, {("a",), ("b",)}))


if __name__ == "__main__":
    unittest.main()
