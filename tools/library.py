"""Read the SQLite vocabulary and append a validated day's entries atomically."""
import argparse
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOCAB = ROOT / "learning.sqlite3"
REVIEWS = ROOT / "reviews.sqlite3"


def connect(path=VOCAB, *, write=False):
    mode = "rw" if write else "ro"
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode={mode}", uri=True)
    db.execute("PRAGMA foreign_keys=ON")
    if db.execute("PRAGMA user_version").fetchone()[0] != 1:
        db.close()
        raise ValueError(f"Unsupported database version: {path}")
    return db


def entries(db):
    rows = db.execute("""
        SELECT e.id, e.study_date, e.word, f.depth, f.name, f.value, f.translation
          FROM entries e LEFT JOIN fields f ON e.id=f.entry_id
         ORDER BY e.study_date,e.position,f.position
    """)
    entry = None
    for key, day, word, depth, name, value, translation in rows:
        if not entry or entry["id"] != key:
            if entry:
                yield entry
            entry = {"id": key, "date": day, "word": word, "fields": []}
        if name is not None:
            entry["fields"].append({"depth": depth, "name": name, "value": value,
                                    "translation": translation})
    if entry:
        yield entry


def append_entries(db, day, items):
    """Validate the complete batch before committing, including existing rules."""
    if __package__:
        from . import vocab_guard
    else:
        import vocab_guard

    if date.fromisoformat(day).isoformat() != day or not items:
        raise ValueError("Expected a valid YYYY-MM-DD and at least one word")
    with db:
        db.execute("INSERT OR IGNORE INTO study_days(study_date) VALUES(?)", (day,))
        pos = db.execute("SELECT COALESCE(MAX(position),0) FROM entries WHERE study_date=?",
                         (day,)).fetchone()[0]
        for index, item in enumerate(items, pos + 1):
            cursor = db.execute("INSERT INTO entries(study_date,position,word) VALUES(?,?,?)",
                                (day, index, item["word"].strip()))
            eid = cursor.lastrowid
            db.executemany("""
                INSERT INTO fields(entry_id,position,depth,name,value,translation)
                VALUES(?,?,?,?,?,?)
            """, ((eid, n, field.get("depth", 0), field["name"].strip(),
                   field["value"].strip(), field.get("translation"))
                  for n, field in enumerate(item["fields"], 1)))
        errors = vocab_guard.all_violations(db)
        if not vocab_guard.baseline_update_allowed(vocab_guard.load_baseline(), errors):
            raise ValueError(f"Validation failed, rolled back: {errors}")
        head = vocab_guard.load_head_baseline_keys()
        if head is not None and not vocab_guard.baseline_update_allowed(head, errors):
            raise ValueError("Validation failed against Git HEAD, rolled back")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Append entries from a JSON array on stdin")
    parser.add_argument("--date", default=date.today().isoformat())
    args = parser.parse_args()
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    connection = connect(write=True)
    try:
        append_entries(connection, args.date, data)
        print(f"Added {len(data)} entries for {args.date}")
    finally:
        connection.close()
