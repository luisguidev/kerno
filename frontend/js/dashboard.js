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
  weeks: { current: null, next: null, extra: null },
  cards: [],
  extraWeek: null,
  selectedBacklogId: null,
};

const params = new URLSearchParams(location.search);
if (params.get("week")) state.extraWeek = params.get("week");

const dayOptions = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
  .map((label, index) => `<option value="${index}">${label}</option>`)
  .join("");

function setExtraWeek(week) {
  state.extraWeek = week;
  history.replaceState(null, "", week ? `?week=${week}` : location.pathname);
  load();
}

function itemHtml(item) {
  const subject = item.subject || {};
  const tags = [];
  if (item.is_review) tags.push('<span class="tag review">Revisão</span>');
  if (item.completed) tags.push('<span class="tag mastered">Concluído</span>');
  else if (item.status === "mastered") tags.push('<span class="tag mastered">Dominado</span>');
  else if (item.status === "studying") tags.push('<span class="tag studying">Em andamento</span>');
  const draggable = state.weeks.current?.state === "current" && !item.is_review;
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

async function allocateCard(cardId, day, weekStart) {
  try {
    await api("/api/allocations", {
      method: "POST",
      body: { card_id: cardId, week_start: weekStart, assigned_day: day },
    });
    state.selectedBacklogId = null;
    toast("Card alocado. O plano da semana foi atualizado.", "success");
    load();
  } catch (error) {
    toast(error.message, "error");
  }
}

async function handleDrop(event, day, weekKey) {
  event.preventDefault();
  event.currentTarget.classList.remove("drag-over");
  const weekStart = state.weeks[weekKey]?.week_start;
  if (!weekStart) return;
  let payload;
  try {
    payload = JSON.parse(event.dataTransfer.getData("text/plain"));
  } catch {
    return;
  }
  try {
    if (payload.kind === "backlog") {
      await allocateCard(payload.id, day, weekStart);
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

function renderBacklog(cards) {
  const root = document.getElementById("backlog-groups");
  if (!cards.length) {
    root.innerHTML = '<p class="empty-hint">Tudo já está na semana. Solte um card aqui para devolvê-lo ao backlog.</p>';
    return;
  }
  const groups = new Map();
  cards.forEach((card) => {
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
          ${escapeHtml(area)}
        </div>
        ${items
          .map(
            (card) => `
          <div class="palette-card ${state.selectedBacklogId === card.id ? "selected" : ""}"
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
    .join("");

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

function renderWeekPanel(key, data) {
  document.getElementById(`label-${key}`).textContent = weekLabel(data.week_start);
  const stateTag = document.getElementById("week-state");
  stateTag.textContent = state.extraWeek ? "Explorando outra semana" : "Visão padrão";
  stateTag.className = "tag";

  const dates = datesForWeek(data.week_start);
  const grid = document.getElementById(`grid-${key}`);
  grid.innerHTML = data.days
    .map(
      (day, index) => `
      <section class="day-column ${data.week_start === state.currentWeek && index === new Date().getDay() - 1 ? "today" : ""}"
               data-day="${index}">
        <div class="day-header"><span>${day.label}</span><small>${dates[index]}</small></div>
        ${day.items.length ? day.items.map(itemHtml).join("") : '<p class="empty-day">Dia livre</p>'}
      </section>`
    )
    .join("");

  const reviews = data.days.reduce((sum, day) => sum + day.items.filter((item) => item.is_review).length, 0);
  const done = data.days.reduce((sum, day) => sum + day.items.filter((item) => item.completed).length, 0);
  document.getElementById(`stats-${key}`).innerHTML = `
    <div class="stat"><strong>${data.stats.total}</strong><span>cards na semana</span></div>
    <div class="stat"><strong>${reviews}</strong><span>revisões</span></div>
    <div class="stat"><strong>${done}</strong><span>concluídos</span></div>`;

  const notices = {
    current:
      "Clique em um card para editar, marcar o estudo ou abrir a Regra de Feynman. Se o plano mudar, arraste o card de volta ao backlog.",
    next:
      "A semana seguinte já entra no radar. As revisões de três semanas atrás aparecem aqui automaticamente, no mesmo dia da alocação original.",
    past: "Semana passada: o plano está congelado, mas as explicações da Regra de Feynman continuam disponíveis.",
    future: "Semana futura: apenas lembretes de revisão, gerados três semanas após o estudo.",
  };
  document.getElementById(`notice-${key}`).textContent = notices[data.state] || notices.future;

  grid.querySelectorAll(".study-card").forEach((element) => {
    element.addEventListener("click", () => openItem(element.dataset.id, element.dataset.kind, key));
    element.addEventListener("keydown", (event) => {
      if (event.key === "Enter") openItem(element.dataset.id, element.dataset.kind, key);
    });
    element.addEventListener("dragstart", (event) => {
      if (data.state !== "current" || element.dataset.kind === "review") {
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
      if (data.state !== "current") return;
      event.preventDefault();
      column.classList.add("drag-over");
      event.dataTransfer.dropEffect = "move";
    });
    column.addEventListener("dragleave", () => column.classList.remove("drag-over"));
    column.addEventListener("drop", (event) => handleDrop(event, day, key));
    column.addEventListener("click", (event) => {
      if (event.target.closest(".study-card")) return;
      if (!state.selectedBacklogId || data.state !== "current") return;
      allocateCard(state.selectedBacklogId, day, data.week_start);
    });
  });
}

function findItem(id, kind, weekKey) {
  return state.weeks[weekKey].days
    .flatMap((day) => day.items)
    .find((item) => item.id === id && item.kind === kind);
}

function findDay(item, weekKey) {
  for (const day of state.weeks[weekKey].days) {
    if (day.items.some((candidate) => candidate.id === item.id)) return day.day;
  }
  return 0;
}

async function openItem(id, kind, weekKey) {
  const item = findItem(id, kind, weekKey);
  if (!item) return;
  const isReview = kind === "review";
  const editable = state.weeks[weekKey].state === "current" && !isReview;
  const subjects = await api("/api/subjects").catch(() => []);
  const subjectOptions = subjects
    .map(
      (subject) =>
        `<option value="${subject.id}" ${subject.id === item.subject?.id ? "selected" : ""}>${escapeHtml(subject.name)}</option>`
    )
    .join("");

  const body = `
    <label>Título</label>
    <input id="m-title" value="${escapeHtml(item.title)}" ${editable ? "" : "disabled"}>
    <div style="height:10px"></div>
    <label>Matéria</label>
    <select id="m-subject" ${editable ? "" : "disabled"}>${subjectOptions}</select>
    <div style="height:10px"></div>
    <label>Descrição</label>
    <textarea id="m-description" style="min-height:90px" ${editable ? "" : "disabled"}>${escapeHtml(item.description || "")}</textarea>
    <div style="height:10px"></div>
    <label>Status</label>
    <select id="m-status" ${editable ? "" : "disabled"}>
      <option value="backlog" ${item.status === "backlog" ? "selected" : ""}>Backlog</option>
      <option value="studying" ${item.status === "studying" ? "selected" : ""}>Em andamento</option>
      <option value="mastered" ${item.status === "mastered" ? "selected" : ""}>Dominado</option>
    </select>
    <div class="form-actions">
      ${editable ? '<button class="btn btn-primary" id="m-save" type="button">Salvar</button>' : ""}
      <button class="btn" id="m-feynman" type="button">Regra de Feynman</button>
      ${editable ? `<button class="btn btn-success" id="m-studied" type="button">${item.completed ? "Desmarcar estudo" : "Marcar como estudado"}</button>` : ""}
      ${editable ? '<button class="btn btn-danger" id="m-delete" type="button">Devolver ao backlog</button>' : ""}
    </div>
    ${editable ? `
      <hr style="border:none;border-top:1px solid var(--border);margin:18px 0">
      <label>Mover para outro dia</label>
      <div class="form-actions">
        <select id="m-day">${dayOptions}</select>
        <button class="btn" id="m-move" type="button">Mover</button>
      </div>` : ""}
    ${isReview ? `
      <div class="form-actions">
        <button class="btn ${item.completed ? "" : "btn-success"}" id="m-review" type="button">
          ${item.completed ? "Desfazer revisão" : "Marcar revisão como feita"}
        </button>
      </div>` : ""}`;

  openModal(item.title, body, (root, close) => {
    const daySelect = root.querySelector("#m-day");
    if (daySelect) daySelect.value = String(findDay(item, weekKey));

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
        "Card devolvido ao backlog"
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
  document.getElementById("week-label").textContent = state.extraWeek
    ? `Semana atual + próxima + ${weekLabel(state.extraWeek)}`
    : "Semana atual + próxima";

  renderWeekPanel("current", state.weeks.current);
  renderWeekPanel("next", state.weeks.next);

  const extraPanel = document.getElementById("extra-panel");
  if (state.weeks.extra) {
    extraPanel.classList.remove("hidden");
    renderWeekPanel("extra", state.weeks.extra);
  } else {
    extraPanel.classList.add("hidden");
  }

  renderBacklog(state.cards.filter((card) => !card.allocatedThisWeek));
}

async function load() {
  try {
    const current = await api(`/api/weeks/${mondayIso()}`);
    const currentWeek = current.stats.current_week;
    const nextWeek = shiftWeek(currentWeek, 7);
    const extra =
      state.extraWeek && ![currentWeek, nextWeek].includes(state.extraWeek) ? state.extraWeek : null;

    const requests = [api(`/api/weeks/${nextWeek}`), api("/api/cards")];
    if (extra) requests.push(api(`/api/weeks/${extra}`));
    const [next, cards, extraData] = await Promise.all(requests);

    state.currentWeek = currentWeek;
    state.weeks = { current, next, extra: extraData || null };
    state.cards = cards;
    const used = new Set(
      current.days.flatMap((day) => day.items.filter((item) => !item.is_review).map((item) => item.card_id))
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
  setExtraWeek(shiftWeek(state.extraWeek || state.currentWeek, -7))
);
document.getElementById("next-week").addEventListener("click", () =>
  setExtraWeek(shiftWeek(state.extraWeek || state.currentWeek, 7))
);
document.getElementById("this-week").addEventListener("click", () => setExtraWeek(null));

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
  if (payload.kind !== "allocation") return;
  try {
    await api(`/api/allocations/${payload.id}`, { method: "DELETE" });
    toast("Card devolvido ao backlog", "success");
    load();
  } catch (error) {
    toast(error.message, "error");
  }
});

requireSession().then((session) => {
  if (session) load();
});
