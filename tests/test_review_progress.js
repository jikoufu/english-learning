const test = require("node:test");
const assert = require("node:assert/strict");

const fs = require("node:fs");
const path = require("node:path");
const initSqlJs = require("../vendor/sql.js/sql-wasm.js");
const { mergeReviewRecords, readReviews, writeReviews, readLibrary, readCourse, readPractice, openDatabase } = require("../review-progress.js");

async function sample(name = "reviews.sqlite3") {
  return openDatabase(await initSqlJs(), fs.readFileSync(path.join(__dirname, "..", name)));
}

const older = {
  interval: 3,
  due: "2026-08-28",
  reviews: 2,
  streak: 2,
  last: "2026-08-25",
  updatedAt: "2026-08-25T08:00:00.000Z"
};

const newer = {
  interval: 8,
  due: "2026-09-02",
  reviews: 3,
  streak: 3,
  last: "2026-08-25",
  updatedAt: "2026-08-25T09:00:00.000Z"
};

test("the public review snapshot contains historical progress", async () => {
  const db = await sample();
  try {
    const records = readReviews(db);
    assert.ok(records.back.reviews >= 2);
    assert.ok(records.device.reviews >= 1);
  } finally { db.close(); }
});

test("SQLite backup round trip preserves every record", async () => {
  const db = await sample();
  try {
    const expected = { ...readReviews(db), access: older, memory: newer };
    writeReviews(db, {access: older, memory: newer});
    const copy = openDatabase(await initSqlJs(), db.export());
    try { assert.deepEqual(readReviews(copy), expected); }
    finally { copy.close(); }
  } finally { db.close(); }
});

test("an invalid batch is rolled back", async () => {
  const db = await sample();
  try {
    const before = readReviews(db);
    assert.throws(() => writeReviews(db, {access: newer, memory: {...older, interval: -1}}));
    assert.deepEqual(readReviews(db), before);
  } finally { db.close(); }
});

test("merge keeps untouched words and selects the newest record per word", () => {
  const local = { access: newer, memory: older };
  const file = { access: older, location: newer };
  assert.deepEqual(mergeReviewRecords(local, file), {
    access: newer,
    memory: older,
    location: newer
  });
});

test("the vocabulary keeps ordered fields, nested examples and review notes", async () => {
  const db = await sample("learning.sqlite3");
  try {
    assert.throws(() => readReviews(db));
    const days = readLibrary(db);
    const day = days.find(d => d.date === "2026-12-20");
    const word = day.words.find(w => w.word === "release");
    assert.equal(word.fields.filter(f => f.translation).length, 2);
    assert.ok(days.some(d => d.review.length >= 5));
    const core = days.flatMap(d => d.words).flatMap(w => w.fields)
      .find(f => f.name === "核心动词" && f.value === "confirm");
    assert.ok(core.children.some(c => c.value === "Please confirm your booking." && c.translation));
  } finally { db.close(); }
});

test("each day has three bilingual turns with both audio tracks", async () => {
  const db = await sample("learning.sqlite3");
  try {
    const weeks = readCourse(db);
    assert.equal(weeks.length, 8);
    let date = Date.UTC(2026, 11, 21);
    for (const week of weeks) {
      assert.equal(week.days.length, 7);
      for (const day of week.days) {
        assert.equal(day.date, new Date(date).toISOString().slice(0, 10));
        date += 86400000;
        assert.ok(day.title && day.scene && day.task);
        assert.deepEqual(day.turns.map(t => t.position), [1, 2, 3]);
        for (const turn of day.turns) {
          assert.ok(turn.prompt && turn.promptZh && turn.reply && turn.replyZh);
          for (const role of ["prompt", "reply"]) {
            const file = path.join(__dirname, "..", "audio", "dialogue", day.date, `${turn.position}-${role}.mp3`);
            assert.ok(fs.statSync(file).size > 0);
          }
        }
      }
    }
  } finally { db.close(); }
});

test("daily self-assessments merge by timestamp and preserve zero scores and word reviews", async () => {
  const db = await sample();
  try {
    const before = readReviews(db);
    const date = "2026-12-21";
    const results = [[date, 0, newer.updatedAt], ["2026-12-22", 3, newer.updatedAt]];
    writeReviews(db, {}, [[date, 1, older.updatedAt]]);
    writeReviews(db, {}, results);
    writeReviews(db, {}, [[date, 2, older.updatedAt]]);
    const copy = openDatabase(await initSqlJs(), db.export());
    try {
      assert.deepEqual(readPractice(copy), results);
      assert.deepEqual(readReviews(copy), before);
    } finally { copy.close(); }
    assert.throws(() => writeReviews(db, {access: newer}, [["2026-12-23", 4, newer.updatedAt]]));
    assert.deepEqual(readReviews(db), before);
    assert.deepEqual(readPractice(db), results);
  } finally { db.close(); }
});

test("a word-only backup still imports without touching practice results", async () => {
  const db = await sample();
  try {
    const before = readReviews(db);
    db.run("DROP TABLE practice_results");
    assert.deepEqual(readPractice(db), []);
    assert.deepEqual(readReviews(db), before);
  } finally { db.close(); }
});
