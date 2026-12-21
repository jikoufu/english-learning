// Shared by the daily practice and the eight-week overview.
function courseView() {
  return !state.query.trim() && ["dialogue", "plan"].includes(state.activeView);
}

function shortDate(date) {
  return date.slice(5).replace("-", "/");
}

function openLesson(day) {
  state.lesson = day;
  selectView("dialogue");
}

function updatePracticeProgress() {
  if (!reviewDb || !state.lesson) return;
  const scores = new Map(readPractice(reviewDb));
  const counts = state.weeks.map(week => week.days.filter(day => scores.has(day.date)).length);
  const total = counts.reduce((a,b) => a+b, 0);
  document.querySelector("#dialogueCount").textContent = total + "/56";
  if (!courseView()) return;
  document.querySelectorAll("[data-week-progress]").forEach(node => {
    node.textContent = counts[Number(node.dataset.weekProgress) - 1] + "/7";
  });
  el.content.querySelectorAll("[data-day]").forEach(button => {
    const done = scores.has(button.dataset.day);
    button.classList.toggle("completed", done);
    button.setAttribute("aria-label", button.title + (done ? "，已练习" : ""));
  });
  const score = scores.get(state.lesson.date);
  el.content.querySelectorAll("[data-score]").forEach(button => {
    button.setAttribute("aria-pressed", String(score === Number(button.dataset.score)));
  });
  const note = document.querySelector("#scoreNote");
  if (note) note.textContent = score == null ? "按实际情况选择，记录会保存在本机" : `上次独立回答了 ${score} 轮，可重新自评`;
  if (state.activeView === "plan") el.summary.textContent = `已练 ${total} / 56 天 · 每天 25 分钟`;
}

function routine() {
  return `<section class="course-card routine"><h3>每天 25 分钟</h3>
    <ol>
      <li><b>盲听</b><span>5 分钟</span><p>先猜对方想知道什么。漏掉的细节再听一次。</p></li>
      <li><b>接话与跟读</b><span>8 分钟</span><p>先自己回答，再听男声示范，模仿停顿和重音两遍。</p></li>
      <li><b>换成自己的话</b><span>8 分钟</span><p>收起提示，换时间、地点或人物，再反问一句。</p></li>
      <li><b>录音回听</b><span>4 分钟</span><p>用手机录音机录一段回答。回听后只改最影响理解的一句。</p></li>
    </ol></section>`;
}

function renderCourse() {
  const day = state.lesson;
  const week = state.weeks[day.week - 1];
  const all = state.weeks.flatMap(w => w.days);
  const today = all.find(d => d.date === todayIso());
  const sidebar = document.querySelector("#weekList");
  sidebar.innerHTML = state.weeks.map(w => `<button class="date-button" type="button" data-week="${w.number}"
    aria-pressed="${w === week && state.activeView === "dialogue"}">第 ${w.number} 周<small>${escapeHtml(w.title)}</small></button>`).join("");
  sidebar.querySelector('[aria-pressed="true"]')?.scrollIntoView({block: "nearest"});
  sidebar.onclick = event => {
    const button = event.target.closest("[data-week]");
    if (button) openLesson(state.weeks[button.dataset.week - 1].days[0]);
  };
  if (state.activeView === "plan") {
    el.currentDate.textContent = "八周工作英语计划";
    el.content.innerHTML = `<div class="course-layout">
      <section class="course-card roadmap"><h3>从聊周末，到用英语开会</h3>
        <p>2026.12.21 — 2027.02.14 · 选一周开始练习</p>
        ${state.weeks.map(w => `<button type="button" data-week="${w.number}">
          <span>第 ${w.number} 周</span><strong>${escapeHtml(w.title)}</strong>
          <small>${shortDate(w.days[0].date)} – ${shortDate(w.days[6].date)}</small>
          <span data-week-progress="${w.number}"></span>
          <p>${escapeHtml(w.goal)}</p></button>`).join("")}
      </section>
      <div>${routine()}
        <section class="course-card"><h3>找搭档继续练</h3><p>从第 2 周起，用本周目标和真人或语音助手练习。可以这样开场。</p>
          <blockquote>请扮演我的英语同事，每次只说一两句，等我开口。中途临时改变一个条件。听不懂时用更简单的英语重说。结束后指出最影响理解的一处，让我再说一次。</blockquote>
          <p>周日换场景复测。还需要看稿的话，下周每天先用 5 分钟重练最难的一轮。</p></section>
      </div></div>`;
    el.content.querySelectorAll("[data-week]").forEach(button => {
      button.onclick = () => openLesson(state.weeks[button.dataset.week - 1].days[0]);
    });
    return;
  }

  el.currentDate.textContent = "每日对话";
  el.summary.textContent = mobile.matches ? "先听，开口回答后再看示范" : `第 ${week.number} 周 · ${week.title}`;
  const next = all[all.indexOf(day) + 1];
  el.content.innerHTML = `<div class="course-layout">
    <div>
      <div class="week-control">
        <select id="weekPicker" aria-label="选择练习周">${state.weeks.map(w =>
          `<option value="${w.number}" ${week === w ? "selected" : ""}>第 ${w.number} 周 · ${escapeHtml(w.title)}</option>`).join("")}</select>
        <button id="todayLesson" type="button" ${!today || today === day ? "hidden" : ""}>回到今天</button>
      </div>
      <div class="lesson-days" aria-label="练习日期">${week.days.map((d,i) => `
        <button type="button" data-day="${d.date}" title="${shortDate(d.date)} ${escapeHtml(d.title)}" aria-pressed="${d === day}">
          ${d === today ? "今天" : "周" + "一二三四五六日"[i]}<small>${shortDate(d.date)}</small>
        </button>`).join("")}</div>
      <section class="course-card conversation">
        <div class="scene-heading"><span>${icon("chat")}</span><h3>${escapeHtml(day.title)}</h3><small>3 轮对话</small></div>
        <p>${escapeHtml(day.scene)}</p>
        ${day.turns.map(t => `<div class="turn">
          <div class="turn-controls"><b>0${t.position}</b>
            <button type="button" class="listen" data-part="prompt" aria-pressed="false">${icon("play")}听对方说</button>
            <button type="button" class="reveal" aria-expanded="false" aria-controls="turn${t.position}">查看回答 ${icon("down")}</button>
          </div>
          <div id="turn${t.position}" class="transcript" hidden>
            <div><small>对方</small><p lang="en">${escapeHtml(t.prompt)}</p><p>${escapeHtml(t.promptZh)}</p></div>
            <div><small>你可以说</small><p lang="en">${escapeHtml(t.reply)}</p><p>${escapeHtml(t.replyZh)}</p>
              <button type="button" class="listen sample" data-part="reply" aria-pressed="false">${icon("volume")}男声示范</button>
            </div>
          </div></div>`).join("")}
        <div class="challenge"><b>脱稿再说一次</b><p>${escapeHtml(day.task)}</p></div>
      </section>
      <section class="course-card self-score"><h3>今天独立回答了几轮？</h3><p id="scoreNote" role="status"></p>
        <div>${[0,1,2,3].map(n => `<button type="button" data-score="${n}">${n} 轮</button>`).join("")}
          <button id="nextLesson" type="button">${next ? "下一课" : "回看计划"} ${icon("left")}</button></div>
      </section>
    </div>
    <div><section class="course-card goal"><div><h3>本周目标</h3><span data-week-progress="${week.number}"></span></div>
      <p>${escapeHtml(week.goal)}</p></section>${routine()}</div>
    </div>`;
  document.querySelector("#weekPicker").onchange = event => openLesson(state.weeks[event.target.value - 1].days[0]);
  document.querySelector("#todayLesson").onclick = () => openLesson(today);
  document.querySelector("#nextLesson").onclick = () => next ? openLesson(next) : selectView("plan");
  el.content.querySelectorAll("[data-day]").forEach((button,i) => button.onclick = () => openLesson(week.days[i]));
  el.content.querySelectorAll(".turn").forEach((row,i) => {
    const turn = day.turns[i];
    const reveal = row.querySelector(".reveal");
    const transcript = row.querySelector(".transcript");
    reveal.onclick = () => {
      if (player && transcript.contains(player.button)) stopAudio();
      transcript.hidden = !transcript.hidden;
      reveal.setAttribute("aria-expanded", String(!transcript.hidden));
      reveal.innerHTML = (transcript.hidden ? "查看回答 " : "收起回答 ") + icon("down");
    };
    row.querySelectorAll("[data-part]").forEach(button => {
      const part = button.dataset.part;
      button.dataset.clip = `./audio/dialogue/${day.date}/${turn.position}-${part}.mp3`;
      button.onclick = () => playAudio([turn[part]], button);
    });
  });
  el.content.querySelectorAll("[data-score]").forEach(button => {
    button.onclick = () => {
      saveSrs({}, [[day.date, Number(button.dataset.score), new Date().toISOString()]]);
      updatePracticeProgress();
    };
  });
}
