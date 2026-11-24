import { api } from "./api.js";
import { escapeHtml, requireSession, toast } from "./ui.js";

const ALL_OPERATIONS = ["add", "sub", "mul", "div", "percent", "power", "root", "fraction"];

const state = {
  session: null,
  index: 0,
  current: null,
  answered: false,
  startedAt: 0,
  timer: null,
  advanceTimer: null,
  correctCount: 0,
  score: 0,
  streak: 0,
  bestStreak: 0,
  mode: "fixed10",
  records: null,
  baselineRecords: null,
};

const scoreFor = (value) => (value >= 30000 ? "Lenda" : value >= 15000 ? "Mestre" : value >= 7000 ? "Especialista" : value >= 2500 ? "Intermediário" : "Iniciante");

function currentRecord() {
  return state.records?.modes?.[state.mode]?.best_streak ?? 0;
}

function updateProgress(answered = false) {
  const label = document.getElementById("q-progress");
  const track = document.getElementById("progress-track");
  const fill = document.getElementById("progress-fill");
  if (state.mode !== "fixed10") {
    label.textContent = "Sobrevivência";
    track.hidden = true;
    fill.style.width = "0%";
    return;
  }
  const total = state.session?.total_questions || 0;
  const current = Math.min(state.index + 1, total);
  label.textContent = `Round ${current} / ${total}`;
  track.hidden = false;
  fill.style.width = `${total ? ((state.index + (answered ? 1 : 0)) / total) * 100 : 0}%`;
}

function updateStreakHeader() {
  document.getElementById("s-streak").textContent = String(state.streak);
  document.getElementById("q-record").textContent = String(currentRecord());
  document.getElementById("arena-streak").classList.toggle(
    "is-record",
    state.streak > 0 && state.streak >= currentRecord()
  );
}

function showOnly(visibleId) {
  for (const id of ["config-card", "game-card", "summary-card"]) {
    document.getElementById(id).classList.toggle("hidden", id !== visibleId);
  }
}

function updateStats() {
  updateStreakHeader();
  updateProgress(true);
}

function clearTimers() {
  if (state.timer) clearInterval(state.timer);
  if (state.advanceTimer) clearTimeout(state.advanceTimer);
  state.timer = null;
  state.advanceTimer = null;
}

function tickTimer() {
  const timerLabel = document.getElementById("q-timer");
  const seconds = (Date.now() - state.startedAt) / 1000;
  timerLabel.textContent = `${seconds.toFixed(1)}s`;
  timerLabel.classList.toggle("is-urgent", seconds >= 15);
}

function startTimer() {
  clearTimers();
  state.startedAt = Date.now();
  tickTimer();
  state.timer = setInterval(tickTimer, 100);
}

function resumeTimer() {
  clearTimers();
  tickTimer();
  state.timer = setInterval(tickTimer, 100);
}

function renderQuestion() {
  const question = state.session.questions[state.index];
  state.current = question;
  state.answered = false;
  document.getElementById("arena-stage").classList.remove("is-correct", "is-wrong");
  document.getElementById("arena-streak").classList.remove("is-broken");
  document.getElementById("q-display").textContent = question.display;
  const feedback = document.getElementById("feedback");
  feedback.textContent = "";
  feedback.className = "arena-feedback";

  const options = question.alternatives
    .map(
      (alt, index) => `
        <button class="arena-alternative" data-index="${index}" type="button">
          <span>${String.fromCharCode(65 + index)}</span>
          <span>${escapeHtml(alt.label)}</span>
        </button>`,
    )
    .join("");
  document.getElementById("alternatives").innerHTML = options;
  updateProgress();
  updateStreakHeader();
  startTimer();
}

function scheduleAdvance(finished, correct) {
  if (state.advanceTimer) clearTimeout(state.advanceTimer);
  const delay = correct ? 340 : 900;
  state.advanceTimer = setTimeout(() => {
    state.advanceTimer = null;
    if (finished || state.index + 1 >= state.session.questions.length) {
      showSummary();
      return;
    }
    state.index += 1;
    renderQuestion();
  }, delay);
}

async function answer(index) {
  if (state.answered || !state.session || !state.current) return;
  state.answered = true;
  clearTimers();

  const elapsedMs = Math.min(600000, Date.now() - state.startedAt);
  let result;
  try {
    result = await api(`/api/math/sessions/${state.session.id}/answers`, {
      method: "POST",
      body: { question_id: state.current.id, answer_index: index, elapsed_ms: elapsedMs },
    });
  } catch (error) {
    state.answered = false;
    resumeTimer();
    toast(error.message, "error");
    return;
  }

  document.querySelectorAll(".arena-alternative").forEach((button) => {
    button.disabled = true;
    if (Number(button.dataset.index) === index) {
      button.classList.add(result.correct ? "is-correct" : "is-wrong");
    }
  });

  if (result.correct) {
    state.correctCount += 1;
    state.score += result.points;
    state.streak = result.streak;
    state.bestStreak = Math.max(state.bestStreak, state.streak);
  } else {
    state.streak = 0;
  }
  updateStats();

  const stage = document.getElementById("arena-stage");
  const feedback = document.getElementById("feedback");
  if (result.correct) {
    stage.classList.add("is-correct");
    feedback.textContent = `Correto · +${result.points} pts`;
    feedback.className = "arena-feedback is-correct";
  } else {
    stage.classList.add("is-wrong");
    document.getElementById("arena-streak").classList.add("is-broken");
    feedback.textContent = `A resposta era ${result.correct_label}. Sequência perdida.`;
    feedback.className = "arena-feedback is-wrong";
  }

  scheduleAdvance(result.finished, result.correct);
}

function statHtml(label, value) {
  return `<div class="arena-stat"><strong>${escapeHtml(String(value))}</strong><span>${escapeHtml(label)}</span></div>`;
}

function renderModeRecords(records) {
  const modes = records?.modes ?? {};
  const formatTime = (value) => (value == null ? "—" : `${Number(value).toFixed(1)}s`);

  const countRounds = (record) => Number(record?.rounds ?? record?.plays ?? 0);

  const set = (mode, record, scoreText, timeText, roundsText, detailText) => {
    const root = document.querySelector(`[data-record="${mode}"]`);
    if (!root) return;
    const played = countRounds(record) > 0;
    root.dataset.empty = String(!played);
    root.querySelector("[data-record-score]").textContent = played ? scoreText : "—";
    root.querySelector("[data-record-time]").textContent = played ? timeText : "—";
    root.querySelector("[data-record-rounds]").textContent = played ? roundsText : "—";
    root.querySelector("[data-record-detail]").textContent = played
      ? detailText
      : "Nenhuma partida finalizada";
  };

  const fixed = modes.fixed10 ?? {};
  const survival = modes.survival ?? {};
  set(
    "fixed10",
    fixed,
    `${fixed.best_score ?? 0} pts`,
    formatTime(fixed.best_avg_time),
    String(countRounds(fixed)),
    `sequência ${fixed.best_streak ?? 0}`,
  );
  set(
    "survival",
    survival,
    `${survival.best_score ?? 0} pts`,
    formatTime(survival.best_avg_time),
    String(countRounds(survival)),
    `sequência ${survival.best_streak ?? 0}`,
  );
}

async function loadRecords() {
  try {
    state.records = await api("/api/math/records");
    renderModeRecords(state.records);
    return state.records;
  } catch (error) {
    toast(error.message, "error");
    return null;
  }
}

function recordHighlights(summary) {
  const before = state.baselineRecords?.modes?.[state.mode] ?? {};
  const highlights = [];
  if ((summary.best_streak ?? 0) > (before.best_streak ?? 0)) highlights.push("maior sequência");
  if ((summary.score ?? 0) > (before.best_score ?? 0)) highlights.push("pontuação");
  if (
    before.best_avg_time != null &&
    summary.avg_time_seconds != null &&
    summary.avg_time_seconds < before.best_avg_time
  ) {
    highlights.push("tempo médio");
  }
  return highlights;
}

async function showSummary() {
  clearTimers();
  try {
    const summary = await api(`/api/math/sessions/${state.session.id}/finish`, { method: "POST" });
    state.records = summary.records;
    renderModeRecords(summary.records);
    showOnly("summary-card");

    document.getElementById("summary-title").textContent =
      state.mode === "survival" ? "Sequência encerrada" : "Missão concluída";
    document.getElementById("summary-rank").textContent = `Faixa: ${scoreFor(summary.score)}`;
    document.getElementById("summary-stats").innerHTML = [
      statHtml("acertos", `${summary.correct_answers}/${summary.total_questions}`),
      statHtml("maior sequência", summary.best_streak),
      statHtml("tempo médio", `${Number(summary.avg_time_seconds ?? 0).toFixed(1)}s`),
      statHtml("pontos", summary.score),
    ].join("");

    const highlights = recordHighlights(summary);
    const banner = document.getElementById("summary-record");
    banner.textContent = highlights.length
      ? `Novo recorde: ${highlights.join(" · ")}`
      : "";
    banner.classList.toggle("hidden", highlights.length === 0);
  } catch (error) {
    toast(error.message, "error");
    loadRecords();
    showOnly("config-card");
  }
}

async function exitSession() {
  clearTimers();
  if (state.session) {
    try {
      await api(`/api/math/sessions/${state.session.id}/finish`, { method: "POST" });
      await loadRecords();
      toast("Sessão encerrada e respostas registradas.", "success");
    } catch (error) {
      toast(error.message, "error");
    }
  }
  state.session = null;
  showOnly("config-card");
}

const questionCountInput = document.getElementById("question-count");

function clampQuestionCount(value) {
  const parsed = Number(value);
  const safe = Number.isFinite(parsed) ? Math.trunc(parsed) : 10;
  return Math.min(100, Math.max(1, safe));
}

function stepQuestionCount(delta) {
  questionCountInput.value = String(clampQuestionCount(Number(questionCountInput.value) + delta));
}

document.getElementById("count-down").addEventListener("click", () => stepQuestionCount(-1));
document.getElementById("count-up").addEventListener("click", () => stepQuestionCount(1));

function syncCountControl() {
  const control = document.getElementById("count-control");
  const enabled = state.mode === "fixed10";
  control.classList.toggle("is-disabled", !enabled);
  questionCountInput.disabled = !enabled;
  control.querySelectorAll("button").forEach((button) => {
    button.disabled = !enabled;
  });
}

document.querySelectorAll(".arena-mode").forEach((card) => {
  card.addEventListener("click", () => {
    state.mode = card.dataset.mode;
    document.querySelectorAll(".arena-mode").forEach((other) => {
      const selected = other === card;
      other.classList.toggle("is-selected", selected);
      other.setAttribute("aria-pressed", String(selected));
    });
    syncCountControl();
  });
});

document.getElementById("start").addEventListener("click", async () => {
  try {
    const questionCount = clampQuestionCount(questionCountInput.value);
    questionCountInput.value = String(questionCount);
    if (!state.records) await loadRecords();
    state.baselineRecords = state.records;

    state.session = await api("/api/math/sessions", {
      method: "POST",
      body: {
        mode: state.mode,
        operations: ALL_OPERATIONS,
        question_count: questionCount,
        min_range: 1,
        max_range: 100,
      },
    });
    state.index = 0;
    state.correctCount = 0;
    state.score = 0;
    state.streak = 0;
    state.bestStreak = 0;
    updateStats();
    showOnly("game-card");
    renderQuestion();
  } catch (error) {
    toast(error.message, "error");
  }
});

document.getElementById("alternatives").addEventListener("click", (event) => {
  const button = event.target.closest(".arena-alternative");
  if (button) answer(Number(button.dataset.index));
});

document.getElementById("play-again").addEventListener("click", () => {
  state.session = null;
  loadRecords();
  showOnly("config-card");
});

document.getElementById("quit-game").addEventListener("click", exitSession);
document.getElementById("quit-summary").addEventListener("click", exitSession);

syncCountControl();

requireSession().then((user) => {
  if (user) loadRecords();
});
