import { api } from "./api.js";
import { escapeHtml, requireSession, toast } from "./ui.js";

const operations = [
  ["add", "Adição"],
  ["sub", "Subtração"],
  ["mul", "Multiplicação"],
  ["div", "Divisão"],
  ["percent", "Porcentagem"],
  ["power", "Potenciação"],
  ["root", "Radiciação"],
  ["fraction", "Frações"],
];

const state = {
  session: null,
  mode: "fixed10",
  index: 0,
  answered: false,
  startedAt: 0,
  timer: null,
  streak: 0,
  correct: 0,
  score: 0,
};

document.getElementById("op-grid").innerHTML = operations
  .map(
    ([key, label]) => `
    <label class="op-option">
      <input type="checkbox" name="operation" value="${key}" checked>
      ${label}
    </label>`
  )
  .join("");

document.querySelectorAll(".mode-card").forEach((button) => {
  button.addEventListener("click", () => {
    state.mode = button.dataset.mode;
    document.querySelectorAll(".mode-card").forEach((card) => {
      const selected = card.dataset.mode === state.mode;
      card.classList.toggle("selected", selected);
      card.setAttribute("aria-pressed", String(selected));
    });
  });
});

function showOnly(id) {
  ["config-card", "game-card", "summary-card"].forEach((name) => {
    document.getElementById(name).classList.toggle("hidden", name !== id);
  });
}

function updateStats() {
  document.getElementById("s-score").textContent = state.score;
  document.getElementById("s-streak").textContent = state.streak;
  document.getElementById("s-correct").textContent = state.correct;
  document.getElementById("q-combo").textContent = `Combo x${state.streak}`;
}

function startTimer() {
  clearInterval(state.timer);
  state.startedAt = performance.now();
  document.getElementById("q-timer").textContent = "0.0s";
  state.timer = setInterval(() => {
    const seconds = (performance.now() - state.startedAt) / 1000;
    document.getElementById("q-timer").textContent = `${seconds.toFixed(1)}s`;
  }, 100);
}

function renderQuestion() {
  const question = state.session.questions[state.index];
  state.answered = false;
  document.getElementById("q-progress").textContent =
    `Pergunta ${state.index + 1} de ${state.session.total_questions}`;
  document.getElementById("q-display").textContent = question.display;
  document.getElementById("feedback").textContent = "";
  document.getElementById("next").classList.add("hidden");
  document.getElementById("alternatives").innerHTML = question.alternatives
    .map(
      (alternative) => `
      <button class="btn alternative" data-index="${alternative.index}" type="button">${escapeHtml(alternative.label)}</button>`
    )
    .join("");
  startTimer();
}

async function answer(answerIndex) {
  if (state.answered) return;
  state.answered = true;
  clearInterval(state.timer);
  const elapsed = Math.min(600000, Math.round(performance.now() - state.startedAt));
  const question = state.session.questions[state.index];
  try {
    const result = await api(`/api/math/sessions/${state.session.id}/answers`, {
      method: "POST",
      body: { question_id: question.id, answer_index: answerIndex, elapsed_ms: elapsed },
    });
    state.score = result.points > 0 ? state.score + result.points : state.score;
    if (result.correct) {
      state.correct += 1;
      state.streak = result.streak;
    } else {
      state.streak = 0;
    }
    updateStats();

    document.querySelectorAll(".alternative").forEach((button) => {
      button.disabled = true;
      if (Number(button.dataset.index) === answerIndex) {
        button.classList.add(result.correct ? "correct" : "wrong");
      }
      if (!result.correct && button.textContent.trim() === result.correct_label) {
        button.classList.add("correct");
      }
    });
  document.getElementById("feedback").textContent = result.correct
    ? `Acertou! +${result.points} pontos · combo ${result.streak}`
    : `O cálculo era ${result.correct_label}. O combo acabou aqui — próxima!`;

    if (result.finished) {
      await showSummary();
      return;
    }
    state.index += 1;
    const next = document.getElementById("next");
    next.classList.remove("hidden");
    next.onclick = () => {
      next.classList.add("hidden");
      renderQuestion();
    };
  } catch (error) {
    toast(error.message, "error");
    state.answered = false;
    startTimer();
  }
}

function statHtml(value, label) {
  return `<div class="stat"><strong>${escapeHtml(value)}</strong><span>${escapeHtml(label)}</span></div>`;
}

async function showSummary() {
  const summary = await api(`/api/math/sessions/${state.session.id}/finish`, { method: "POST" });
  const tiers = [
    [150, "Diamante"],
    [100, "Ouro"],
    [60, "Prata"],
    [0, "Bronze"],
  ];
  const tier = tiers.find(([minimum]) => summary.score >= minimum)[1];
  document.getElementById("rank").textContent = `Faixa ${tier} · ${summary.score} pontos`;
  document.getElementById("summary-stats").innerHTML =
    statHtml(summary.score, "pontos") +
    statHtml(`${summary.correct_answers}/${summary.total_questions}`, "acertos") +
    statHtml(summary.avg_time_seconds.toFixed(1) + "s", "tempo médio") +
    statHtml(summary.best_streak, "maior sequência");
  const records = summary.records;
  document.getElementById("records").innerHTML =
    statHtml(records.best_score, "melhor pontuação") +
    statHtml(records.best_avg_time ? records.best_avg_time.toFixed(1) + "s" : "—", "melhor tempo médio") +
    statHtml(records.best_streak, "maior sequência");
  showOnly("summary-card");
}

document.getElementById("alternatives").addEventListener("click", (event) => {
  const button = event.target.closest("[data-index]");
  if (button) answer(Number(button.dataset.index));
});

document.getElementById("start").addEventListener("click", async () => {
  const selected = Array.from(document.querySelectorAll('input[name="operation"]:checked')).map(
    (input) => input.value
  );
  if (!selected.length) {
    toast("Selecione ao menos uma operação", "error");
    return;
  }
  try {
    state.session = await api("/api/math/sessions", {
      method: "POST",
      body: {
        mode: state.mode,
        operations: selected,
      },
    });
    state.index = 0;
    state.streak = 0;
    state.correct = 0;
    state.score = 0;
    updateStats();
    showOnly("game-card");
    renderQuestion();
  } catch (error) {
    toast(error.message, "error");
  }
});

document.getElementById("play-again").addEventListener("click", () => showOnly("config-card"));

requireSession();
