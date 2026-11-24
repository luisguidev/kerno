import { api } from "./api.js";
import { escapeHtml, requireSession, setupAllocation, toast } from "./ui.js";

let session = null;
let currentCard = null;
const dropZone = document.getElementById("drop-zone");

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

function allocateCard(cardId) {
  if (!allCards.some((card) => card.id === cardId)) return;
  setCurrentCard(cardId);
  renderCardGroups();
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
  if (card) document.getElementById("explanation").focus();
}

function renderCardGroups() {
  const filter = document.getElementById("card-filter").value.trim().toLowerCase();
  const visible = allCards.filter((card) =>
    [card.topico, card.assunto?.name, card.subject?.name, card.subject?.area]
      .filter(Boolean)
      .some((value) => value.toLowerCase().includes(filter))
  );
  const groups = new Map();
  visible.forEach((card) => {
    const area = card.subject?.area || "Sem área";
    if (!groups.has(area)) groups.set(area, []);
    groups.get(area).push(card);
  });

  const root = document.getElementById("card-groups");
  root.innerHTML = groups.size
    ? Array.from(groups.entries())
        .map(
          ([area, items]) => `
        <div class="area-group">
          <div class="area-title">
            <span class="area-dot" style="background:${escapeHtml(items[0].subject?.color_hex || "#94a3b8")}"></span>
            ${escapeHtml(area)}
          </div>
          ${items
            .map(
              (card) => `
            <div class="palette-card ${currentCard === card.id ? "selected" : ""}"
                 style="--tile-color:${escapeHtml(card.subject?.color_hex || "#94a3b8")}"
                 data-card-id="${card.id}" data-allocation-id="${card.id}" draggable="true" tabindex="0">
              <div>
                <strong>${escapeHtml(card.topico)}</strong>
                <small>${escapeHtml(card.subject?.name || "")}${card.assunto?.name ? ` · ${escapeHtml(card.assunto.name)}` : ""}</small>
              </div>
            </div>`
            )
            .join("")}
        </div>`
        )
        .join("")
    : '<p class="empty-hint">Nenhum card encontrado.</p>';

  setupAllocation({
    root,
    target: dropZone,
    selector: "[data-card-id]",
    kind: "card",
    onAllocate: allocateCard,
  });
}

document.getElementById("card-filter").addEventListener("input", renderCardGroups);

document.getElementById("save-note").addEventListener("click", async () => {
  const content = document.getElementById("explanation").value.trim();
  if (!currentCard || !content) {
    toast("Escolha um card e escreva uma explicação", "error");
    return;
  }
  try {
    await api(`/api/cards/${currentCard}/notes`, { method: "POST", body: { content } });
    document.getElementById("explanation").value = "";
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
    renderCardGroups();
    const requested = Number(new URLSearchParams(location.search).get("card"));
    if (requested) allocateCard(requested);
  } catch (error) {
    toast(error.message, "error");
  }
});
