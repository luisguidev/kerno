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

const state = {
  currentWeek: mondayIso(),
  focusWeek: null,
  focus: null,
  cards: [],
  selectedBacklogId: null,
  backlogArea: "all",
  backlogQuery: "",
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
    "Esta é a única semana que você pode alterar. Clique em um card para editar o conteúdo, marcar o estudo como feito ou abrir a Regra de Feynman. Se o plano mudar, arraste o card para outro dia ou devolva-o à fila.",
  next:
    "Você está olhando a próxima semana. Ela ainda não pode ser editada: use o botão “Hoje” para voltar ao presente e ajustar o plano. As revisões de três semanas atrás já aparecem aqui no mesmo dia da alocação original.",
  past:
    "Esta semana está congelada: o que foi estudado não muda mais. Ela serve como histórico e você ainda pode clicar em um card para consultar as explicações salvas na Regra de Feynman.",
  future:
    "Semana futura: por enquanto só aparecem lembretes de revisão, gerados automaticamente três semanas depois do estudo. O planejamento completo fica disponível quando a semana chegar.",
};

const stateLabels = {
  current: "Atual · editável",
  next: "Próxima · leitura",
  past: "Histórico · leitura",
  future: "Futura · revisões",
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
  if (item.is_review) tags.push('<span class="tag review">Revisão</span>');
  if (item.completed) tags.push('<span class="tag mastered">Concluído</span>');
  else if (item.status === "mastered") tags.push('<span class="tag mastered">Dominado</span>');
  else if (item.status === "studying") tags.push('<span class="tag studying">Em andamento</span>');
  const draggable = isPlanning() && !item.is_review;
  return `
    <div class="study-card ${item.is_review ? "review" : ""} ${item.completed ? "done" : ""}"
         data-id="${item.id}" data-kind="${item.kind}"
         data-allocation-id="${item.allocation_id || ""}"
         draggable="${draggable}" tabindex="0">
      <strong>${escapeHtml(item.title)}</strong>
      <div class="card-subject">
        <span class="dot" style="background:${escapeHtml(subject.color_hex || "#94a3b8")}"></span>
        ${escapeHtml(subject.name || "")}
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
    toast("Card alocado. O plano da semana foi atualizado.", "success");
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
    <div class="stat"><strong>${data.stats.total}</strong><span>cards na semana</span></div>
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
  return state.cards.filter((card) => !card.allocatedThisWeek);
}

function renderBacklogFilters(cards) {
  const root = document.getElementById("backlog-filters");
  const areas = Array.from(new Set(cards.map((card) => card.subject?.area || "Sem área"))).sort();
  const options = [
    { key: "all", label: `Todas (${cards.length})` },
    ...areas.map((area) => ({
      key: area,
      label: `${area} (${cards.filter((card) => (card.subject?.area || "Sem área") === area).length})`,
    })),
  ];
  root.innerHTML = options
    .map(
      (option) => `
      <button type="button" class="filter-chip ${state.backlogArea === option.key ? "is-active" : ""}"
              data-backlog-area="${escapeHtml(option.key)}" aria-pressed="${state.backlogArea === option.key}">
        ${escapeHtml(option.label)}
      </button>`
    )
    .join("");
  root.querySelectorAll("[data-backlog-area]").forEach((button) => {
    button.addEventListener("click", () => {
      state.backlogArea = button.dataset.backlogArea;
      renderBacklog(backlogCards());
    });
  });
}

function renderBacklog(cards) {
  const notice = document.getElementById("backlog-notice");
  const planning = isPlanning();
  notice.className = planning ? "muted" : "callout callout--warn";
  notice.innerHTML = planning
    ? "Selecione um card e clique em um dia da grade, ou arraste-o até lá."
    : "O planejamento só acontece na semana atual. Use o botão “Hoje” no cabeçalho para liberar a edição.";

  renderBacklogFilters(cards);

  const query = state.backlogQuery.trim().toLocaleLowerCase("pt-BR");
  const visible = cards.filter((card) => {
    const area = card.subject?.area || "Sem área";
    const matchesArea = state.backlogArea === "all" || area === state.backlogArea;
    const haystack = `${card.title} ${card.subject?.name || ""} ${area}`.toLocaleLowerCase("pt-BR");
    return matchesArea && (!query || haystack.includes(query));
  });

  const root = document.getElementById("backlog-groups");
  if (!visible.length) {
    root.innerHTML = cards.length
      ? '<p class="empty-hint">Nenhum card corresponde à busca ou ao filtro atual.</p>'
      : '<p class="empty-hint">Tudo já está na semana. Solte um card aqui para devolvê-lo à fila.</p>';
    return;
  }

  const groups = new Map();
  visible.forEach((card) => {
    const area = card.subject?.area || "Sem área";
    if (!groups.has(area)) groups.set(area, []);
    groups.get(area).push(card);
  });
  root.innerHTML = Array.from(groups.entries())
    .map(
      ([area, items]) => `
      <div class="area-group">
        <div class="area-title">
          <span class="area-dot" style="background:${escapeHtml(items[0].subject?.color_hex || "#94a3b8")}"></span>
          ${escapeHtml(area)} <span class="area-count">${items.length}</span>
        </div>
        ${items
          .map(
            (card) => `
          <div class="palette-card ${state.selectedBacklogId === card.id ? "selected" : ""}"
               data-card-id="${card.id}" draggable="${planning}" tabindex="0">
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
    .join("");

  if (!planning) return;
  root.querySelectorAll(".palette-card").forEach((element) => {
    const id = Number(element.dataset.cardId);
    element.addEventListener("click", () => {
      state.selectedBacklogId = state.selectedBacklogId === id ? null : id;
      renderBacklog(cards);
    });
    element.addEventListener("keydown", (event) => {
      if (event.key === "Enter") element.click();
    });
    element.addEventListener("dragstart", (event) => {
      event.dataTransfer.setData("text/plain", JSON.stringify({ kind: "backlog", id }));
      event.dataTransfer.effectAllowed = "move";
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
  const subjectOptions = subjects
    .map(
      (subject) =>
        `<option value="${subject.id}" ${subject.id === item.subject?.id ? "selected" : ""}>${escapeHtml(subject.name)}</option>`
    )
    .join("");

  const body = `
    <div class="field">
      <label for="m-title">Título</label>
      <input id="m-title" value="${escapeHtml(item.title)}" ${editable ? "" : "disabled"}>
    </div>
    <div class="field">
      <label for="m-subject">Matéria</label>
      <select id="m-subject" ${editable ? "" : "disabled"}>${subjectOptions}</select>
    </div>
    <div class="field">
      <label for="m-description">Descrição</label>
      <textarea id="m-description" style="min-height:90px" ${editable ? "" : "disabled"}>${escapeHtml(item.description || "")}</textarea>
    </div>
    <div class="field">
      <label for="m-status">Status</label>
      <select id="m-status" ${editable ? "" : "disabled"}>
        <option value="backlog" ${item.status === "backlog" ? "selected" : ""}>Na fila</option>
        <option value="studying" ${item.status === "studying" ? "selected" : ""}>Em andamento</option>
        <option value="mastered" ${item.status === "mastered" ? "selected" : ""}>Dominado</option>
      </select>
    </div>
    <div class="form-actions">
      ${editable ? '<button class="btn btn-primary" id="m-save" type="button">Salvar</button>' : ""}
      <button class="btn" id="m-feynman" type="button">Regra de Feynman</button>
      ${editable ? `<button class="btn btn-success" id="m-studied" type="button">${item.completed ? "Desmarcar estudo" : "Marcar como estudado"}</button>` : ""}
      ${editable ? '<button class="btn btn-danger" id="m-delete" type="button">Devolver à fila</button>' : ""}
    </div>
    ${editable ? `
      <div class="modal-divider"></div>
      <div class="field">
        <label for="m-day">Mover para outro dia</label>
        <div class="form-actions">
          <select id="m-day">${dayOptions}</select>
          <button class="btn" id="m-move" type="button">Mover</button>
        </div>
      </div>` : ""}
    ${isReview ? `
      <div class="modal-divider"></div>
      <div class="form-actions">
        <button class="btn ${item.completed ? "" : "btn-success"}" id="m-review" type="button">
          ${item.completed ? "Desfazer revisão" : "Marcar revisão como feita"}
        </button>
      </div>` : ""}`;

  openModal(item.title, body, (root, close) => {
    const daySelect = root.querySelector("#m-day");
    if (daySelect) daySelect.value = String(findDay(item));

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

    root.querySelector("#m-save")?.addEventListener("click", () =>
      run(
        () => api(`/api/cards/${item.card_id}`, {
          method: "PATCH",
          body: {
            title: root.querySelector("#m-title").value,
            subject_id: Number(root.querySelector("#m-subject").value),
            description: root.querySelector("#m-description").value,
            status: root.querySelector("#m-status").value,
          },
        }),
        "Card atualizado"
      )
    );

    root.querySelector("#m-studied")?.addEventListener("click", () =>
      run(
        () => api(`/api/allocations/${item.allocation_id}/studied`, { method: "POST" }),
        "Status de estudo atualizado"
      )
    );

    root.querySelector("#m-delete")?.addEventListener("click", () =>
      run(
        () => api(`/api/allocations/${item.allocation_id}`, { method: "DELETE" }),
        "Card devolvido à fila"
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
    const used = new Set(
      focus.days
        .flatMap((day) => day.items.filter((item) => !item.is_review).map((item) => item.card_id))
    );
    state.cards.forEach((card) => {
      card.allocatedThisWeek = used.has(card.id);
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
    toast("Card devolvido à fila", "success");
    load();
  } catch (error) {
    toast(error.message, "error");
  }
});

requireSession().then((session) => {
  if (session) load();
});
