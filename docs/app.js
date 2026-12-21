"use strict";

const state = { data: null, selectedQuiz: null };

const $ = (id) => document.getElementById(id);

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else node.setAttribute(key, value);
  }
  for (const child of [].concat(children)) {
    if (child == null) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

const pct = (x) => (x == null ? "–" : `${Math.round(x * 100)}%`);

function rateColor(x) {
  if (x == null) return "var(--line)";
  if (x >= 0.75) return "var(--good)";
  if (x >= 0.5) return "var(--mid)";
  return "var(--bad)";
}

function bar(x) {
  const fill = el("span");
  fill.style.width = `${Math.max(0, Math.min(1, x || 0)) * 100}%`;
  fill.style.background = rateColor(x);
  return el("div", { class: "bar", title: pct(x) }, fill);
}

function fmtScore(score, max) {
  const s = Number.isInteger(score) ? score : score.toFixed(1);
  return `${s} / ${max}`;
}

function renderOverview() {
  const { quizzes } = state.data;
  const host = $("overview");
  host.replaceChildren();
  if (!quizzes.length) {
    host.append(el("p", { class: "empty", text: "No results published yet. 暂无成绩。" }));
    return;
  }
  const head = el("tr", {}, [
    el("th", { text: "Quiz" }),
    el("th", { class: "hide-sm", text: "Topic" }),
    el("th", { class: "num", text: "Attempts" }),
    el("th", { class: "num", text: "Mean" }),
    el("th", { class: "num hide-sm", text: "Median" }),
    el("th", { class: "num hide-sm", text: "Range" }),
    el("th", { text: "" }),
  ]);
  const body = el("tbody");
  let week = null;
  for (const quiz of quizzes) {
    if (quiz.week !== week) {
      week = quiz.week;
      body.append(el("tr", { class: "week-row" }, el("td", { colspan: "7", text: `Week ${week} · 第${week}周` })));
    }
    const p = quiz.percent;
    const row = el("tr", { class: "clickable", tabindex: "0", "data-quiz": quiz.id }, [
      el("td", {}, el("b", { text: quiz.id })),
      el("td", { class: "hide-sm", text: quiz.title }),
      el("td", { class: "num", text: quiz.attempts }),
      el("td", { class: "num", text: pct(p && p.mean) }),
      el("td", { class: "num hide-sm", text: pct(p && p.median) }),
      el("td", { class: "num hide-sm", text: p ? `${pct(p.min)}–${pct(p.max)}` : "–" }),
      el("td", {}, bar(p && p.mean)),
    ]);
    row.addEventListener("click", () => selectQuiz(quiz.id));
    row.addEventListener("keydown", (e) => { if (e.key === "Enter") selectQuiz(quiz.id); });
    body.append(row);
  }
  host.append(el("table", {}, [el("thead", {}, head), body]));
}

function selectQuiz(quizId) {
  state.selectedQuiz = quizId;
  for (const row of document.querySelectorAll("tr[data-quiz]")) {
    row.classList.toggle("selected", row.dataset.quiz === quizId);
  }
  const quiz = state.data.quizzes.find((q) => q.id === quizId);
  const section = $("quiz-detail");
  section.hidden = false;
  $("detail-title").textContent = `Quiz ${quiz.id}${quiz.title ? " — " + quiz.title : ""}`;
  const p = quiz.percent;
  $("detail-summary").textContent = p
    ? `${quiz.attempts} attempts · mean ${pct(p.mean)} · median ${pct(p.median)} · SD ${pct(p.sd)}`
    : `${quiz.attempts} attempts`;
  const host = $("detail-items");
  host.replaceChildren();
  if (!quiz.item_correct_rate) {
    host.append(el("p", { class: "empty", text: "Only total scores were recorded for this quiz. 本测验只有总分。" }));
  } else {
    const list = el("div", { class: "items" });
    quiz.item_correct_rate.forEach((rate, i) => {
      list.append(el("div", { class: "item" }, [
        el("span", { class: "qn", text: `Q${i + 1}` }),
        el("span", { class: "stem", text: quiz.stems[i] || "" }),
        el("span", { class: "rate" }, [bar(rate), el("span", { text: pct(rate) })]),
      ]));
    });
    host.append(list);
  }
  section.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function sha256Hex(text) {
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function normaliseCode(raw) {
  const compact = raw.toUpperCase().replace(/[^A-Z0-9]/g, "");
  const body = compact.startsWith("TF") ? compact.slice(2) : compact;
  if (body.length !== 8) return null;
  return `TF-${body.slice(0, 4)}-${body.slice(4)}`;
}

function renderMine(record) {
  const host = $("my-results");
  host.replaceChildren();
  const quizzes = state.data.quizzes.filter((q) => record[q.id]);
  const mine = quizzes.map((q) => record[q.id].score / record[q.id].max);
  const avg = mine.reduce((a, b) => a + b, 0) / (mine.length || 1);
  const classAvg = quizzes.reduce((a, q) => a + (q.percent ? q.percent.mean : 0), 0) / (quizzes.length || 1);

  host.append(el("div", { class: "summary-grid" }, [
    el("div", { class: "stat" }, [el("b", { text: quizzes.length }), el("small", { text: "quizzes taken · 已参加" })]),
    el("div", { class: "stat" }, [el("b", { text: pct(avg) }), el("small", { text: "your average · 你的平均" })]),
    el("div", { class: "stat" }, [el("b", { text: pct(classAvg) }), el("small", { text: "class average on the same quizzes · 全班平均" })]),
  ]));

  const body = el("tbody");
  for (const quiz of quizzes) {
    const r = record[quiz.id];
    const chips = el("div", { class: "chips" });
    if (r.items) {
      r.items.forEach((v, i) => {
        const cls = v === 1 ? "ok" : v === 0 ? "no" : "na";
        const mark = v === 1 ? "✓" : v === 0 ? "✗" : "–";
        chips.append(el("span", { class: `chip ${cls}`, title: quiz.stems[i] || `Q${i + 1}`, text: `${i + 1}${mark}` }));
      });
    } else {
      chips.append(el("span", { class: "empty", text: "total only" }));
    }
    body.append(el("tr", {}, [
      el("td", {}, el("b", { text: quiz.id })),
      el("td", { class: "num", text: fmtScore(r.score, r.max) }),
      el("td", { class: "num", text: pct(r.score / r.max) }),
      el("td", { class: "num hide-sm", text: pct(quiz.percent && quiz.percent.mean) }),
      el("td", {}, chips),
    ]));
  }
  host.append(el("table", {}, [
    el("thead", {}, el("tr", {}, [
      el("th", { text: "Quiz" }),
      el("th", { class: "num", text: "Score" }),
      el("th", { class: "num", text: "%" }),
      el("th", { class: "num hide-sm", text: "Class mean" }),
      el("th", { text: "Questions (✓ right · ✗ wrong)" }),
    ])),
    body,
  ]));
}

async function onLookup(event) {
  event.preventDefault();
  const message = $("code-message");
  message.textContent = "";
  const code = normaliseCode($("code-input").value);
  if (!code) {
    message.textContent = "Codes look like TF-XXXX-XXXX. 代码格式应为 TF-XXXX-XXXX。";
    return;
  }
  if (!window.crypto || !crypto.subtle) {
    message.textContent = "Your browser cannot check codes here; open the https:// page. 请使用 https 页面。";
    return;
  }
  const record = state.data.students[await sha256Hex(code)];
  if (!record) {
    $("my-results").replaceChildren();
    message.textContent = "No results found for this code. 未找到该代码的成绩。";
    return;
  }
  renderMine(record);
  $("code-clear").hidden = false;
}

function onClear() {
  $("code-input").value = "";
  $("my-results").replaceChildren();
  $("code-message").textContent = "";
  $("code-clear").hidden = true;
}

async function init() {
  try {
    const response = await fetch("data/results.json", { cache: "no-store" });
    if (!response.ok) throw new Error(response.statusText);
    state.data = await response.json();
  } catch (err) {
    $("overview").append(el("p", { class: "message", text: `Could not load results (${err.message}).` }));
    $("lookup").hidden = true;
    return;
  }
  $("course").textContent = state.data.course;
  $("updated").textContent = `Last updated ${state.data.generated}`;
  renderOverview();
  $("code-form").addEventListener("submit", onLookup);
  $("code-clear").addEventListener("click", onClear);
}

init();
