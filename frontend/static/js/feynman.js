import { api } from "./api.js";
import { autosizeTextarea, escapeHtml, requireSession, setupAllocation, toast } from "./ui.js";
import { createCardTree, readTreeState } from "./card-tree.js";

let session = null;
let currentCard = null;
const dropZone = document.getElementById("drop-zone");
const explanationInput = document.getElementById("explanation");
explanationInput?.addEventListener("input", () => autosizeTextarea(explanationInput));
autosizeTextarea(explanationInput);

function analysisHtml(analysis) {
  if (!analysis) return "";
  return `
    <div class="analysis">
      <span class="score">${Number(analysis.score).toFixed(1)}</span>
      <span class="muted">/ 10 · ${escapeHtml(analysis.model)}</span>
      <p><strong>Pontos fortes:</strong> ${escapeHtml(analysis.strengths)}</p>
      <p><strong>A melhorar:</strong> ${escapeHtml(analysis.improvements)}</p>
      <p><strong>Recomendações:</strong> ${escapeHtml(analysis.recommendations)}</p>
    </div>`;
}

async function loadNotes() {
  if (!currentCard) return;
  try {
    const notes = await api(`/api/cards/${currentCard}/notes`);
    const canAnalyze = session.features.ai_enabled && session.features.ai_allowed;
    document.getElementById("versions").innerHTML = notes.length
      ? notes
          .map(
            (note) => `
        <article class="note">
          <small class="muted">${new Date(note.created_at).toLocaleString("pt-BR")}</small>
          <pre>${escapeHtml(note.content)}</pre>
          ${analysisHtml(note.analysis)}
          ${canAnalyze ? `<div class="form-actions"><button class="btn btn-small btn-secondary" data-note="${note.id}" type="button">Analisar com IA</button></div>` : ""}
        </article>`
          )
          .join("")
      : '<p class="muted">Nenhuma explicação salva para este card.</p>';
  } catch (error) {
    toast(error.message, "error");
  }
}

document.getElementById("versions").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-note]");
  if (!button) return;
  button.disabled = true;
  button.textContent = "Analisando...";
  try {
    await api(`/api/ai/analyze/${button.dataset.note}`, { method: "POST" });
    toast("Análise concluída", "success");
    await loadNotes();
  } catch (error) {
    button.disabled = false;
    button.textContent = "Analisar com IA";
    toast(error.message, "error");
  }
});

let allCards = [];
const pickerState = {
  filter: "all",
  collapsedAreas: readTreeState("kerno.feynman.areas.collapsed"),
  collapsedSubjects: readTreeState("kerno.feynman.subjects.collapsed"),
  collapsedAssuntos: readTreeState("kerno.feynman.assuntos.collapsed"),
};

const cardTree = createCardTree({
  filtersRoot: document.getElementById("card-filters"),
  groupsRoot: document.getElementById("card-groups"),
  getCards: () => allCards,
  getFilter: () => pickerState.filter,
  setFilter: (filter) => {
    pickerState.filter = filter;
    renderPicker();
  },
  getQuery: () => document.getElementById("card-filter").value,
  collapsedAreas: pickerState.collapsedAreas,
  collapsedSubjects: pickerState.collapsedSubjects,
  collapsedAssuntos: pickerState.collapsedAssuntos,
  storageKeys: {
    area: "kerno.feynman.areas.collapsed",
    subject: "kerno.feynman.subjects.collapsed",
    assunto: "kerno.feynman.assuntos.collapsed",
  },
  getSelectedId: () => currentCard,
  draggable: () => true,
  allocationId: true,
  showAreaDot: false,
  showSubjectDot: false,
});

function renderPicker() {
  cardTree.render();
  setupAllocation({
    root: document.getElementById("card-groups"),
    target: dropZone,
    selector: "[data-card-id]",
    kind: "card",
    onAllocate: allocateCard,
  });
}

function allocateCard(cardId) {
  if (!allCards.some((card) => card.id === cardId)) return;
  setCurrentCard(cardId);
  renderPicker();
}

function setCurrentCard(cardId) {
  currentCard = cardId;
  const card = allCards.find((item) => item.id === cardId);
  const title = document.getElementById("selected-card-title");
  const subject = document.getElementById("selected-card-subject");
  if (card?.subject?.color_hex) dropZone.style.setProperty("--tile-color", card.subject.color_hex);
  else dropZone.style.removeProperty("--tile-color");
  title.textContent = card ? card.topico : "";
  subject.textContent = card
    ? `${card.subject?.name || ""}${card.assunto?.name ? ` · ${card.assunto.name}` : ""}`
    : "";
  title.classList.toggle("hidden", !card);
  document.getElementById("drop-hint").classList.toggle("hidden", Boolean(card));
  loadNotes();
  autosizeTextarea(explanationInput);
  if (card) explanationInput.focus();
}

document.getElementById("card-filter").addEventListener("input", renderPicker);

document.getElementById("save-note").addEventListener("click", async () => {
  const content = document.getElementById("explanation").value.trim();
  if (!currentCard || !content) {
    toast("Escolha um card e escreva uma explicação", "error");
    return;
  }
  try {
    await api(`/api/cards/${currentCard}/notes`, { method: "POST", body: { content } });
    explanationInput.value = "";
    autosizeTextarea(explanationInput);
    toast("Versão salva", "success");
    loadNotes();
  } catch (error) {
    toast(error.message, "error");
  }
});

requireSession().then(async (user) => {
  session = user;
  if (!session) return;
  try {
    allCards = await api("/api/cards");
    renderPicker();
    const requested = Number(new URLSearchParams(location.search).get("card"));
    if (requested) allocateCard(requested);
  } catch (error) {
    toast(error.message, "error");
  }
});
