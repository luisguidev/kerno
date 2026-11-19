import { api } from "./api.js";
import { escapeHtml, requireSession, toast } from "./ui.js";

let session = null;
let currentCard = null;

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
          ${canAnalyze ? `<div class="form-actions"><button class="btn btn-small" data-note="${note.id}" type="button">Analisar com IA</button></div>` : ""}
        </article>`
          )
          .join("")
      : '<p class="muted">Nenhuma explicação salva para este card.</p>';
  } catch (error) {
    toast(error.message, "error");
  }
}

async function pollJob(jobId, button) {
  button.disabled = true;
  button.textContent = "Analisando...";
  const startedAt = Date.now();
  let waitingNotified = false;
  while (true) {
    await new Promise((resolve) => setTimeout(resolve, 1500));
    try {
      const job = await api(`/api/ai/jobs/${jobId}`);
      if (job.status === "done") {
        toast("Análise concluída", "success");
        await loadNotes();
        return;
      }
      if (job.status === "error") {
        button.disabled = false;
        button.textContent = "Analisar com IA";
        toast(job.error || "Falha na análise", "error");
        await loadNotes();
        return;
      }
      if (job.status === "pending") {
        button.textContent = "Aguardando PC local...";
        if (!waitingNotified && Date.now() - startedAt > 10000) {
          toast("Aguardando o PC local com LM Studio...", "");
          waitingNotified = true;
        }
      } else {
        button.textContent = "Analisando...";
      }
    } catch (error) {
      button.disabled = false;
      button.textContent = "Analisar com IA";
      toast(error.message, "error");
      await loadNotes();
      return;
    }
  }
}

document.getElementById("versions").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-note]");
  if (!button) return;
  try {
    const job = await api(`/api/ai/analyze/${button.dataset.note}`, { method: "POST" });
    await pollJob(job.id, button);
  } catch (error) {
    toast(error.message, "error");
  }
});

let allCards = [];

function setCurrentCard(cardId) {
  currentCard = cardId;
  const card = allCards.find((item) => item.id === cardId);
  const title = document.getElementById("selected-card-title");
  const subject = document.getElementById("selected-card-subject");
  title.textContent = card ? card.title : "";
  subject.textContent = card ? card.subject?.name || "" : "";
  title.classList.toggle("hidden", !card);
  document.getElementById("drop-hint").classList.toggle("hidden", Boolean(card));
  loadNotes();
  if (card) document.getElementById("explanation").focus();
}

function renderCardGroups() {
  const filter = document.getElementById("card-filter").value.trim().toLowerCase();
  const visible = allCards.filter((card) =>
    [card.title, card.subject?.name, card.subject?.area]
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
                 data-card-id="${card.id}" draggable="true" tabindex="0">
              <span class="dot" style="background:${escapeHtml(card.subject?.color_hex || "#94a3b8")}"></span>
              <div>
                <strong>${escapeHtml(card.title)}</strong>
                <small>${escapeHtml(card.subject?.name || "")}</small>
              </div>
            </div>`
            )
            .join("")}
        </div>`
        )
        .join("")
    : '<p class="empty-hint">Nenhum card encontrado.</p>';

  root.querySelectorAll(".palette-card").forEach((element) => {
    const id = Number(element.dataset.cardId);
    element.addEventListener("click", () => setCurrentCard(id));
    element.addEventListener("keydown", (event) => {
      if (event.key === "Enter") setCurrentCard(id);
    });
    element.addEventListener("dragstart", (event) => {
      event.dataTransfer.setData("text/plain", JSON.stringify({ kind: "card", id }));
      event.dataTransfer.effectAllowed = "move";
    });
  });
}

document.getElementById("card-filter").addEventListener("input", renderCardGroups);

const dropZone = document.getElementById("drop-zone");
dropZone.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropZone.classList.add("drag-over");
  event.dataTransfer.dropEffect = "move";
});
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
dropZone.addEventListener("drop", (event) => {
  event.preventDefault();
  dropZone.classList.remove("drag-over");
  try {
    const payload = JSON.parse(event.dataTransfer.getData("text/plain"));
    if (payload.kind === "card") {
      setCurrentCard(payload.id);
      renderCardGroups();
    }
  } catch {
    toast("Não foi possível ler o card solto", "error");
  }
});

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
    if (requested && allCards.some((card) => card.id === requested)) {
      setCurrentCard(requested);
      renderCardGroups();
    }
  } catch (error) {
    toast(error.message, "error");
  }
});
