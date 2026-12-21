(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.ReviewProgress = api;
}(typeof globalThis !== "undefined" ? globalThis : this, function () {
  function rows(db, sql) {
    return db.exec(sql)[0]?.values || [];
  }

  function readLibrary(db) {
    const days = new Map();
    for (const [date, topic] of rows(db, "SELECT study_date, topic FROM study_days ORDER BY study_date DESC")) {
      days.set(date, { date, topic, words: [], review: [] });
    }
    for (const [date, note] of rows(db, "SELECT study_date, note FROM review_notes ORDER BY study_date, position")) {
      days.get(date).review.push(note);
    }
    const words = new Map();
    for (const [id, date, position, word] of rows(db,
      "SELECT id, study_date, position, word FROM entries ORDER BY study_date, position")) {
      const item = { word, index: String(position), fields: [] };
      days.get(date).words.push(item);
      words.set(id, item);
    }
    for (const [id, depth, name, value, translation] of rows(db,
      "SELECT entry_id, depth, name, value, translation FROM fields ORDER BY entry_id, position")) {
      let fields = words.get(id).fields;
      for (let i = 0; i < depth; i++) fields = fields[fields.length - 1].children;
      fields.push({ name, value, translation, children: [] });
    }
    if (!words.size) throw new Error("Empty vocabulary");
    return Array.from(days.values());
  }

  function readCourse(db) {
    const weeks = rows(db, "SELECT week,title,goal FROM course_weeks ORDER BY week")
      .map(([number,title,goal]) => ({ number, title, goal, days: [] }));
    const lessons = new Map();
    for (const [date,week,title,scene,task] of rows(db,
      "SELECT lesson_date,week,title,scene,task FROM lessons ORDER BY lesson_date")) {
      const lesson = { date, week, title, scene, task, turns: [] };
      lessons.set(date, lesson);
      weeks[week - 1].days.push(lesson);
    }
    for (const [date,position,prompt,promptZh,reply,replyZh] of rows(db,
      "SELECT lesson_date,position,prompt,prompt_zh,reply,reply_zh FROM dialogue_turns ORDER BY lesson_date,position")) {
      lessons.get(date).turns.push({ position, prompt, promptZh, reply, replyZh });
    }
    return weeks;
  }

  function readPractice(db) {
    // Older v1 backups only contain vocabulary reviews.
    if (!rows(db, "SELECT 1 FROM sqlite_master WHERE type='table' AND name='practice_results'").length) return [];
    const results = rows(db, "SELECT lesson_date,independent,updated_at FROM practice_results");
    for (const [date,score,time] of results) {
      if (typeof date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(Date.parse(date))
        || !Number.isInteger(score) || score < 0 || score > 3 || typeof time !== "string" || !Number.isFinite(Date.parse(time))) {
        throw new Error("Invalid practice result");
      }
    }
    return results;
  }

  function normalizeWord(value) {
    return String(value || "")
      .replace(/^\d+\.\s*/, "")
      .replace(/[^\w\s-]/g, " ")
      .replace(/\s+/g, " ")
      .trim()
      .toLowerCase();
  }

  function normalizeReviewRecord(record = {}) {
    return {
      interval: Math.max(0, Number(record.interval) || 0),
      due: record.due || "",
      reviews: Math.max(0, Number(record.reviews) || 0),
      streak: Math.max(0, Number(record.streak) || 0),
      last: record.last || "",
      updatedAt: record.updatedAt || ""
    };
  }

  function reviewRecordTime(record) {
    const normalized = normalizeReviewRecord(record);
    const value = normalized.updatedAt || (normalized.last ? `${normalized.last}T00:00:00Z` : "");
    const time = Date.parse(value);
    return Number.isNaN(time) ? 0 : time;
  }

  function mergeReviewRecords(localRecords = {}, fileRecords = {}) {
    const merged = {};
    for (const [word, value] of Object.entries(localRecords)) {
      const key = normalizeWord(word);
      if (key) merged[key] = normalizeReviewRecord(value);
    }
    for (const [word, value] of Object.entries(fileRecords)) {
      const key = normalizeWord(word);
      if (!key) continue;
      const incoming = normalizeReviewRecord(value);
      if (!merged[key] || reviewRecordTime(incoming) >= reviewRecordTime(merged[key])) {
        merged[key] = incoming;
      }
    }
    return merged;
  }

  function readReviews(db) {
    const records = {};
    const sql = "SELECT word, interval, due, reviews, streak, last, updated_at FROM review_progress";
    for (const [word, interval, due, reviews, streak, last, updatedAt] of rows(db, sql)) {
      if (!normalizeWord(word) || ![interval, reviews, streak].every(n => Number.isSafeInteger(n) && n >= 0)
        || ![due, last, updatedAt].every(d => typeof d === "string" && (!d || Number.isFinite(Date.parse(d))))) {
        throw new Error("Invalid review record");
      }
      records[word] = { interval, due, reviews, streak, last, updatedAt };
    }
    return records;
  }

  function writeReviews(db, records, practice = []) {
    db.run("BEGIN");
    try {
      const insert = db.prepare(`INSERT OR REPLACE INTO review_progress
        (word, interval, due, reviews, streak, last, updated_at) VALUES (?,?,?,?,?,?,?)`);
      try {
        for (const [word, r] of Object.entries(records)) {
          insert.run([word, r.interval, r.due, r.reviews, r.streak, r.last, r.updatedAt]);
        }
      } finally {
        insert.free();
      }
      for (const result of practice) {
        db.run(`INSERT INTO practice_results(lesson_date,independent,updated_at) VALUES(?,?,?)
          ON CONFLICT(lesson_date) DO UPDATE SET independent=excluded.independent, updated_at=excluded.updated_at
          WHERE julianday(excluded.updated_at) > julianday(practice_results.updated_at)`, result);
      }
      db.run("COMMIT");
    } catch (error) {
      db.run("ROLLBACK");
      throw error;
    }
  }

  function openDatabase(SQL, bytes) {
    const db = new SQL.Database(bytes);
    try {
      db.run("PRAGMA trusted_schema=OFF");
      if (rows(db, "PRAGMA user_version")[0][0] !== 1) throw new Error("Unsupported database version");
      return db;
    } catch (error) {
      db.close();
      throw error;
    }
  }

  return {
    mergeReviewRecords,
    normalizeReviewRecord,
    openDatabase,
    readLibrary,
    readCourse,
    readPractice,
    readReviews,
    writeReviews,
    reviewRecordTime
  };
}));
