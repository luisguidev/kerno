import { api } from "./api.js";
import {
  datesForWeek,
  escapeHtml,
  mondayIso,
  openModal,
  requireSession,
  shiftWeek,
  toast,
  weekLabel,
} from "./ui.js";
import { createCardTree, readTreeState } from "./card-tree.js";

const state = {
  currentWeek: mondayIso(),
  focusWeek: null,
  focus: null,
  cards: [],
  selectedBacklogId: null,
  backlogFilter: "all",
  backlogQuery: "",
  collapsedAreas: readTreeState("kerno.backlog.areas.collapsed"),
  collapsedSubjects: readTreeState("kerno.backlog.subjects.collapsed"),
  collapsedAssuntos: readTreeState("kerno.backlog.assuntos.collapsed"),
};

const params = new URLSearchParams(location.search);
const requestedWeek = params.get("week");
if (requestedWeek && /^\d{4}-\d{2}-\d{2}$/.test(requestedWeek)) {
  state.focusWeek = requestedWeek;
}

const dayOptions = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
  .map((label, index) => `<option value="${index}">${label}</option>`)
  .join("");

const weekNotices = {
  current:
    "Esta é a única semana que você pode alterar. Clique em um agendamento para editar o conteúdo, marcar o estudo como feito ou abrir a Regra de Feynman. O card continua na fila mesmo depois de agendado: arraste-o quantas vezes quiser, desde que seja para dias diferentes.",
  next:
    "Você está olhando a próxima semana. Ela ainda não pode ser editada: use o botão “Hoje” para voltar ao presente e ajustar o plano. As revisões de três semanas atrás já aparecem aqui, agrupadas por card.",
  past:
    "Esta semana está congelada: o que foi estudado não muda mais. Ela serve como histórico e você ainda pode clicar em um agendamento para consultar as explicações salvas na Regra de Feynman.",
  future:
    "Semana futura: por enquanto só aparecem lembretes de revisão, gerados três semanas depois dos estudos. Vários estudos do mesmo card viram uma única revisão, com a quantidade de sessões que a originaram.",
};

const stateLabels = {
  current: "Atual · editável",
  next: "Próxima · leitura",
  past: "Histórico · leitura",
  future: "Futura · revisões",
};

const cardStatusLabels = {
  backlog: "Na fila",
  studying: "Em andamento",
  mastered: "Dominado",
};

function isPlanning() {
  return state.focus?.state === "current";
}

function setFocus(week) {
  state.focusWeek = week;
  state.selectedBacklogId = null;
  history.replaceState(null, "", `?week=${week}`);
  load();
}

function itemHtml(item) {
  const subject = item.subject || {};
  const tags = [];
  if (item.is_review) {
    const label = item.review_count > 1 ? `Revisão · ${item.review_count} estudos` : "Revisão";
    tags.push(`<span class="tag review">${label}</span>`);
  }
  if (item.completed) tags.push('<span class="tag mastered">Concluído</span>');
  else if (item.status === "mastered") tags.push('<span class="tag mastered">Dominado</span>');
  else if (item.status === "studying") tags.push('<span class="tag studying">Em andamento</span>');
  const draggable = isPlanning() && !item.is_review;
  return `
    <div class="study-card ${item.is_review ? "review" : ""} ${item.completed ? "done" : ""}"
         style="--tile-color:${escapeHtml(subject.color_hex || "#94a3b8")}"
         data-id="${item.id}" data-kind="${item.kind}"
         data-allocation-id="${item.allocation_id || ""}"
         draggable="${draggable}" tabindex="0">
      <strong>${escapeHtml(item.topico)}</strong>
      <div class="card-subject">
        <span class="dot" style="background:${escapeHtml(subject.color_hex || "#94a3b8")}"></span>
        ${escapeHtml(subject.name || "")}${item.assunto?.name ? ` · ${escapeHtml(item.assunto.name)}` : ""}
      </div>
      ${tags.join("")}
    </div>`;
}

async function allocateCard(cardId, day) {
  try {
    await api("/api/allocations", {
      method: "POST",
      body: { card_id: cardId, week_start: state.focusWeek, assigned_day: day },
    });
    state.selectedBacklogId = null;
    toast("Estudo agendado. O card continua disponível na fila.", "success");
    load();
  } catch (error) {
    toast(error.message, "error");
  }
}

async function handleDrop(event, day) {
  event.preventDefault();
  event.currentTarget.classList.remove("drag-over");
  if (!isPlanning()) return;
  let payload;
  try {
    payload = JSON.parse(event.dataTransfer.getData("text/plain"));
  } catch {
    return;
  }
  try {
    if (payload.kind === "backlog") {
      await allocateCard(payload.id, day);
      return;
    }
    if (payload.kind === "allocation") {
      await api(`/api/allocations/${payload.id}`, {
        method: "PATCH",
        body: { assigned_day: day },
      });
      toast("Card movido para outro dia", "success");
      load();
    }
  } catch (error) {
    toast(error.message, "error");
  }
}

function renderFocus() {
  const data = state.focus;
  document.getElementById("focus-title").textContent = weekLabel(data.week_start);
  document.getElementById("focus-dates").textContent =
    `${data.week_start} a ${data.week_end} · ${stateLabels[data.state] || ""}`;
  const stateTag = document.getElementById("week-state");
  stateTag.textContent = stateLabels[data.state] || "Semana";
  stateTag.className = `tag ${data.state === "current" ? "mastered" : ""}`;

  const dates = datesForWeek(data.week_start);
  const todayIndex = (new Date().getDay() + 6) % 7;
  const grid = document.getElementById("grid-focus");
  grid.innerHTML = data.days
    .map(
      (day, index) => `
      <section class="day-column ${data.week_start === state.currentWeek && index === todayIndex ? "today" : ""}"
               data-day="${index}">
        <div class="day-header"><span>${day.label}</span><small>${dates[index]}</small></div>
        ${day.items.length ? day.items.map(itemHtml).join("") : '<p class="empty-day">Dia livre</p>'}
      </section>`
    )
    .join("");

  const reviews = data.days.reduce((sum, day) => sum + day.items.filter((item) => item.is_review).length, 0);
  const done = data.days.reduce((sum, day) => sum + day.items.filter((item) => item.completed).length, 0);
  document.getElementById("stats-focus").innerHTML = `
    <div class="stat"><strong>${data.stats.total}</strong><span>itens na semana</span></div>
    <div class="stat"><strong>${reviews}</strong><span>revisões</span></div>
    <div class="stat"><strong>${done}</strong><span>concluídos</span></div>`;

  const notice = document.getElementById("notice-focus");
  notice.innerHTML = weekNotices[data.state] || weekNotices.future;

  grid.querySelectorAll(".study-card").forEach((element) => {
    const open = () => openItem(element.dataset.id, element.dataset.kind);
    element.addEventListener("click", open);
    element.addEventListener("keydown", (event) => {
      if (event.key === "Enter") open();
    });
    element.addEventListener("dragstart", (event) => {
      if (!isPlanning() || element.dataset.kind === "review") {
        return event.preventDefault();
      }
      event.dataTransfer.setData(
        "text/plain",
        JSON.stringify({ kind: "allocation", id: Number(element.dataset.allocationId) })
      );
      event.dataTransfer.effectAllowed = "move";
    });
  });

  grid.querySelectorAll(".day-column").forEach((column) => {
    const day = Number(column.dataset.day);
    column.addEventListener("dragover", (event) => {
      if (!isPlanning()) return;
      event.preventDefault();
      column.classList.add("drag-over");
      event.dataTransfer.dropEffect = "move";
    });
    column.addEventListener("dragleave", () => column.classList.remove("drag-over"));
    column.addEventListener("drop", (event) => handleDrop(event, day));
    column.addEventListener("click", (event) => {
      if (event.target.closest(".study-card")) return;
      if (!state.selectedBacklogId || !isPlanning()) return;
      allocateCard(state.selectedBacklogId, day);
    });
  });
}

function backlogCards() {
  // A fila é o estoque de cards: agendar nunca remove um card dela.
  return state.cards;
}

const backlogTree = createCardTree({
  filtersRoot: document.getElementById("backlog-filters"),
  groupsRoot: document.getElementById("backlog-groups"),
  getCards: backlogCards,
  getFilter: () => state.backlogFilter,
  setFilter: (filter) => {
    state.backlogFilter = filter;
    renderBacklog(backlogCards());
  },
  getQuery: () => state.backlogQuery,
  collapsedAreas: state.collapsedAreas,
  collapsedSubjects: state.collapsedSubjects,
  collapsedAssuntos: state.collapsedAssuntos,
  storageKeys: {
    area: "kerno.backlog.areas.collapsed",
    subject: "kerno.backlog.subjects.collapsed",
    assunto: "kerno.backlog.assuntos.collapsed",
  },
  getSelectedId: () => state.selectedBacklogId,
  cardExtraHtml: (card) => {
    const schedule = card.weekCount
      ? `<small class="schedule-count">${card.weekCount} agendamento${card.weekCount > 1 ? "s" : ""} nesta semana</small>`
      : "";
    if (!isPlanning() || state.selectedBacklogId !== card.id) return schedule;
    const days = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
    return `${schedule}
      <div class="allocation-options" role="group" aria-label="Alocar este card em um dia da semana">
        <small class="allocation-label">Alocar em</small>
        ${days
          .map(
            (label, index) =>
              `<button class="allocation-day" type="button" draggable="false" data-allocate-day="${index}">${label}</button>`
          )
          .join("")}
      </div>`;
  },
  draggable: () => isPlanning(),
  showAreaDot: false,
  showSubjectDot: false,
});

function renderBacklog() {
  const notice = document.getElementById("backlog-notice");
  const planning = isPlanning();
  notice.className = planning ? "prose muted" : "prose callout callout--warn";
  notice.innerHTML = planning
    ? "Selecione um card e clique em um dia da grade, ou arraste-o até lá. O mesmo card pode ir a vários dias."
    : "O planejamento só acontece na semana atual. Use o botão “Hoje” no cabeçalho para liberar a edição.";

  backlogTree.render();

  if (!planning) return;
  const root = document.getElementById("backlog-groups");
  root.querySelectorAll(".palette-card").forEach((element) => {
    const id = Number(element.dataset.cardId);
    element.addEventListener("click", () => {
      state.selectedBacklogId = state.selectedBacklogId === id ? null : id;
      renderBacklog();
    });
    element.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.target.closest("button")) element.click();
    });
    element.addEventListener("dragstart", (event) => {
      event.dataTransfer.setData("text/plain", JSON.stringify({ kind: "backlog", id }));
      event.dataTransfer.effectAllowed = "move";
    });
  });

  root.querySelectorAll("[data-allocate-day]").forEach((button) => {
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      const cardId = Number(button.closest("[data-card-id]")?.dataset.cardId);
      const day = Number(button.dataset.allocateDay);
      if (!Number.isFinite(cardId) || !Number.isFinite(day)) return;
      allocateCard(cardId, day);
    });
  });
}

function findItem(id, kind) {
  return state.focus.days
    .flatMap((day) => day.items)
    .find((item) => item.id === id && item.kind === kind);
}

function findDay(item) {
  for (const day of state.focus.days) {
    if (day.items.some((candidate) => candidate.id === item.id)) return day.day;
  }
  return 0;
}

async function openItem(id, kind) {
  const item = findItem(id, kind);
  if (!item) return;
  const isReview = kind === "review";
  const editable = isPlanning() && !isReview;
  const subjects = await api("/api/subjects").catch(() => []);
  const initialSubjectId = item.subject?.id || subjects[0]?.id || null;
  const assuntos = initialSubjectId
    ? await api(`/api/assuntos?subject_id=${initialSubjectId}`).catch(() => [])
    : [];
  const subjectOptions = subjects
    .map(
      (subject) =>
        `<option value="${subject.id}" ${subject.id === initialSubjectId ? "selected" : ""}>${escapeHtml(subject.name)}</option>`
    )
    .join("");
  const assuntoOptionsHtml = (items, selectedId) =>
    items.length
      ? items
          .map(
            (assunto) =>
              `<option value="${assunto.id}" ${assunto.id === selectedId ? "selected" : ""}>${escapeHtml(assunto.name)}</option>`
          )
          .join("")
      : '<option value="">Sem assunto</option>';
  const assuntoOptions = assuntoOptionsHtml(assuntos, item.assunto?.id || null);

  const body = `
    <div class="field">
      <label for="m-subject">Matéria</label>
      <select id="m-subject" ${editable ? "" : "disabled"}>${subjectOptions}</select>
    </div>
    <div class="field">
      <label for="m-assunto">Assunto</label>
      <select id="m-assunto" ${editable ? "" : "disabled"}>${assuntoOptions}</select>
    </div>
    <div class="field">
      <label for="m-topico">Tópico</label>
      <input id="m-topico" value="${escapeHtml(item.topico)}" ${editable ? "" : "disabled"}>
    </div>
    <div class="field">
      <label for="m-description">Descrição</label>
      <textarea id="m-description" style="min-height:90px" ${editable ? "" : "disabled"}>${escapeHtml(item.description || "")}</textarea>
    </div>
    <div class="field">
      <label>Status do card</label>
      <div>
        <span class="tag ${item.status === "mastered" ? "mastered" : item.status === "studying" ? "studying" : "muted"}">
          ${cardStatusLabels[item.status] || item.status}
        </span>
      </div>
      <small class="muted">Calculado pelos estudos e revisões: não é escolhido manualmente.</small>
    </div>
    <div class="form-actions">
      ${editable ? '<button class="btn btn-primary" id="m-save" type="button">Salvar</button>' : ""}
      <button class="btn btn-secondary" id="m-feynman" type="button">Regra de Feynman</button>
      ${editable ? `<button class="btn btn-secondary" id="m-studied" type="button">${item.completed ? "Desmarcar estudo" : "Marcar como estudado"}</button>` : ""}
      ${editable ? '<button class="btn btn-danger" id="m-delete" type="button">Devolver à fila</button>' : ""}
    </div>
    ${editable ? `
      <div class="modal-divider"></div>
      <div class="field">
        <label for="m-day">Mover para outro dia</label>
        <div class="form-actions">
          <select id="m-day">${dayOptions}</select>
          <button class="btn btn-secondary" id="m-move" type="button">Mover</button>
        </div>
      </div>` : ""}
    ${isReview ? `
      <div class="modal-divider"></div>
      ${item.review_count > 1 ? `<p class="muted">Esta revisão reúne ${item.review_count} estudos do mesmo card. Concluí-la marca todos como revisados.</p>` : ""}
      <div class="form-actions">
        <button class="btn btn-secondary" id="m-review" type="button">
          ${item.completed ? "Desfazer revisão" : "Marcar revisão como feita"}
        </button>
      </div>` : ""}`;

  openModal(item.topico, body, (root, close) => {
    const daySelect = root.querySelector("#m-day");
    if (daySelect) daySelect.value = String(findDay(item));
    const subjectSelect = root.querySelector("#m-subject");
    const assuntoSelect = root.querySelector("#m-assunto");
    subjectSelect?.addEventListener("change", async () => {
      const options = await api(`/api/assuntos?subject_id=${subjectSelect.value}`).catch(() => []);
      assuntoSelect.innerHTML = assuntoOptionsHtml(options, null);
    });

    root.querySelector("#m-feynman").addEventListener("click", () => {
      location.href = `feynman.html?card=${item.card_id}`;
    });

    const run = async (fn, success) => {
      try {
        await fn();
        toast(success, "success");
        close();
        load();
      } catch (error) {
        toast(error.message, "error");
      }
    };

    root.querySelector("#m-save")?.addEventListener("click", () => {
      if (!assuntoSelect.value) {
        toast("Escolha um assunto", "error");
        return;
      }
      run(
        () => api(`/api/cards/${item.card_id}`, {
          method: "PATCH",
          body: {
            topico: root.querySelector("#m-topico").value,
            subject_id: Number(subjectSelect.value),
            assunto_id: Number(assuntoSelect.value),
            description: root.querySelector("#m-description").value,
          },
        }),
        "Card atualizado"
      );
    });

    root.querySelector("#m-studied")?.addEventListener("click", () =>
      run(
        () => api(`/api/allocations/${item.allocation_id}/studied`, { method: "POST" }),
        "Status de estudo atualizado"
      )
    );

    root.querySelector("#m-delete")?.addEventListener("click", () =>
      run(
        () => api(`/api/allocations/${item.allocation_id}`, { method: "DELETE" }),
        "Agendamento removido. O card continua na fila."
      )
    );

    root.querySelector("#m-move")?.addEventListener("click", () =>
      run(
        () => api(`/api/allocations/${item.allocation_id}`, {
          method: "PATCH",
          body: { assigned_day: Number(daySelect.value) },
        }),
        "Card movido"
      )
    );

    root.querySelector("#m-review")?.addEventListener("click", () =>
      run(
        () => api(`/api/reviews/${item.source_allocation_id}/complete`, {
          method: item.completed ? "DELETE" : "POST",
        }),
        "Revisão atualizada"
      )
    );
  });
}

function render() {
  renderFocus();
  renderBacklog(backlogCards());
}

async function load() {
  try {
    const focus = await api(`/api/weeks/${state.focusWeek || mondayIso()}`);
    state.currentWeek = focus.stats.current_week;
    // A API normaliza a data para a segunda-feira da semana; acompanhamos o valor canônico.
    state.focusWeek = focus.week_start;

    const cards = await api("/api/cards");

    state.focus = focus;
    state.cards = cards;
    const counts = new Map();
    focus.days
      .flatMap((day) => day.items)
      .filter((item) => !item.is_review)
      .forEach((item) => counts.set(item.card_id, (counts.get(item.card_id) || 0) + 1));
    state.cards.forEach((card) => {
      card.weekCount = counts.get(card.id) || 0;
    });
    render();
  } catch (error) {
    toast(error.message, "error");
  }
}

document.getElementById("prev-week").addEventListener("click", () =>
  setFocus(shiftWeek(state.focusWeek || state.currentWeek, -7))
);
document.getElementById("next-week").addEventListener("click", () =>
  setFocus(shiftWeek(state.focusWeek || state.currentWeek, 7))
);
document.getElementById("this-week").addEventListener("click", () => setFocus(state.currentWeek));

document.getElementById("backlog-search").addEventListener("input", (event) => {
  state.backlogQuery = event.target.value;
  renderBacklog(backlogCards());
});

const backlogPanel = document.getElementById("backlog-panel");
backlogPanel.addEventListener("dragover", (event) => {
  event.preventDefault();
  backlogPanel.classList.add("drag-over");
  event.dataTransfer.dropEffect = "move";
});
backlogPanel.addEventListener("dragleave", () => backlogPanel.classList.remove("drag-over"));
backlogPanel.addEventListener("drop", async (event) => {
  event.preventDefault();
  backlogPanel.classList.remove("drag-over");
  let payload;
  try {
    payload = JSON.parse(event.dataTransfer.getData("text/plain"));
  } catch {
    return;
  }
  if (payload.kind !== "allocation" || !isPlanning()) return;
  try {
    await api(`/api/allocations/${payload.id}`, { method: "DELETE" });
    toast("Agendamento removido. O card continua na fila.", "success");
    load();
  } catch (error) {
    toast(error.message, "error");
  }
});

requireSession().then((session) => {
  if (session) load();
});
