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
};

const scoreFor = (value) => (value >= 30000 ? "Lenda" : value >= 15000 ? "Mestre" : value >= 7000 ? "Especialista" : value >= 2500 ? "Intermediário" : "Iniciante");

function showOnly(visibleId) {
  for (const id of ["config-card", "game-card", "summary-card"]) {
    document.getElementById(id).classList.toggle("hidden", id !== visibleId);
  }
}

function updateStats() {
  document.getElementById("s-score").textContent = state.score;
  document.getElementById("s-streak").textContent = state.streak;
  document.getElementById("s-correct").textContent = state.correctCount;
}

function clearTimers() {
  if (state.timer) clearInterval(state.timer);
  if (state.advanceTimer) clearTimeout(state.advanceTimer);
  state.timer = null;
  state.advanceTimer = null;
}

function startTimer() {
  clearTimers();
  const timerLabel = document.getElementById("q-timer");
  state.startedAt = Date.now();
  timerLabel.textContent = "0.0s";
  state.timer = setInterval(() => {
    timerLabel.textContent = `${((Date.now() - state.startedAt) / 1000).toFixed(1)}s`;
  }, 100);
}

function renderQuestion() {
  const question = state.session.questions[state.index];
  state.current = question;
  state.answered = false;
  document.getElementById("q-progress").textContent = `Pergunta ${state.index + 1} de ${state.session.total_questions}`;
  document.getElementById("q-display").textContent = question.display;
  document.getElementById("feedback").textContent = "";

  const options = question.alternatives
    .map(
      (alt, index) => `
        <button class="alternative" data-index="${index}" type="button">
          <span class="alternative-key">${String.fromCharCode(65 + index)}</span>
          <span>${escapeHtml(alt.label)}</span>
        </button>`,
    )
    .join("");
  document.getElementById("alternatives").innerHTML = options;
  startTimer();
}

function scheduleAdvance(finished) {
  if (state.advanceTimer) clearTimeout(state.advanceTimer);
  state.advanceTimer = setTimeout(() => {
    state.advanceTimer = null;
    if (finished || state.index + 1 >= state.session.questions.length) {
      showSummary();
      return;
    }
    state.index += 1;
    renderQuestion();
  }, 650);
}

async function answer(index) {
  if (state.answered || !state.session || !state.current) return;
  state.answered = true;
  clearTimers();

  const elapsedMs = Math.min(600000, Date.now() - state.startedAt);
  const result = await api(`/api/math/sessions/${state.session.id}/answers`, {
    method: "POST",
    body: { question_id: state.current.id, answer_index: index, elapsed_ms: elapsedMs },
  });

  document.querySelectorAll(".alternative").forEach((button) => {
    button.disabled = true;
    if (Number(button.dataset.index) === index) button.classList.add(result.correct ? "right" : "wrong");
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
  document.getElementById("q-combo").textContent = `Combo x${state.streak}`;
  document.getElementById("feedback").textContent = result.correct
    ? `Correto! +${result.points} pontos. Resposta: ${result.correct_label}`
    : `Não era dessa vez. A resposta era ${result.correct_label}.`;
  document.getElementById("feedback").className = `feedback ${result.correct ? "right" : "wrong"}`;

  scheduleAdvance(result.finished);
}

function statHtml(label, value) {
  return `<div class="stat"><strong>${escapeHtml(String(value))}</strong><span>${escapeHtml(label)}</span></div>`;
}

function renderModeRecords(records) {
  const modes = records?.modes ?? {};
  const formatTime = (value) => (value == null ? "—" : `${Number(value).toFixed(1)}s`);

  const countRounds = (record) => Number(record?.rounds ?? record?.plays ?? 0);

  const set = (mode, record, scoreText, timeText, roundsText, detailText) => {
    const root = document.querySelector(`[data-record="${mode}"]`);
    if (!root) return;
    const played = countRounds(record) > 0;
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
    renderModeRecords(await api("/api/math/records"));
  } catch (error) {
    toast(error.message, "error");
  }
}

async function showSummary() {
  clearTimers();
  const summary = await api(`/api/math/sessions/${state.session.id}/finish`, { method: "POST" });
  renderModeRecords(summary.records);
  showOnly("summary-card");

  document.getElementById("rank").textContent = `Faixa: ${scoreFor(summary.score)}`;
  document.getElementById("summary-stats").innerHTML = [
    statHtml("pontos", summary.score),
    statHtml("acertos", `${summary.correct_answers}/${summary.total_questions}`),
    statHtml("tempo médio", `${summary.avg_time_seconds.toFixed(1)}s`),
    statHtml("melhor sequência", summary.best_streak),
  ].join("");

  document.getElementById("records").innerHTML = [
    statHtml("melhor pontuação", summary.records.best_score),
    statHtml("melhor tempo", summary.records.best_avg_time == null ? "—" : `${summary.records.best_avg_time.toFixed(1)}s`),
    statHtml("rounds", summary.records.rounds ?? summary.records.plays ?? 0),
    statHtml("maior sequência", summary.records.best_streak),
  ].join("");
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

function syncCountControl() {
  const control = document.getElementById("count-control");
  const input = document.getElementById("question-count");
  const enabled = state.mode === "fixed10";
  control.classList.toggle("is-disabled", !enabled);
  input.disabled = !enabled;
}

document.querySelectorAll(".mode-card").forEach((card) => {
  card.addEventListener("click", () => {
    state.mode = card.dataset.mode;
    document.querySelectorAll(".mode-card").forEach((other) => {
      const selected = other === card;
      other.classList.toggle("selected", selected);
      other.setAttribute("aria-pressed", String(selected));
    });
    syncCountControl();
  });
});

document.getElementById("start").addEventListener("click", async () => {
  try {
    const input = document.getElementById("question-count");
    const parsed = Number(input.value);
    const questionCount = Math.min(100, Math.max(1, Number.isFinite(parsed) ? Math.trunc(parsed) : 10));
    input.value = String(questionCount);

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
    document.getElementById("q-combo").textContent = "Combo x0";
    updateStats();
    showOnly("game-card");
    renderQuestion();
  } catch (error) {
    toast(error.message, "error");
  }
});

document.getElementById("alternatives").addEventListener("click", (event) => {
  const button = event.target.closest(".alternative");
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
