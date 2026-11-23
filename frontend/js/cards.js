import { api } from "./api.js";
import { escapeHtml, openModal, requireSession, toast } from "./ui.js";

let subjects = [];
let cards = [];
let areas = [];
let selectedSubjectId = null;
let subjectArea = "all";
let cardArea = "all";

const colorPalette = [
  "#3B82F6", "#6366F1", "#8B5CF6", "#A855F7", "#EC4899", "#EF4444",
  "#F97316", "#EAB308", "#22C55E", "#14B8A6", "#0EA5E9", "#64748B",
];

const statusLabels = {
  backlog: "Na fila",
  studying: "Em andamento",
  mastered: "Dominado",
};

function areaKey(value) {
  return String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function subjectById(id) {
  return subjects.find((subject) => subject.id === id);
}

function groupedSubjects() {
  const groups = new Map();
  subjects.forEach((subject) => {
    const area = subject.area || "Sem área";
    if (!groups.has(area)) groups.set(area, []);
    groups.get(area).push(subject);
  });
  return Array.from(groups.entries());
}

function paletteHtml(selectedId, withActions = false) {
  return groupedSubjects()
    .map(
      ([area, items]) => `
      <div class="area-group">
        <div class="area-title">
          <span class="area-dot" style="background:${escapeHtml(items[0].color_hex || "#94a3b8")}"></span>
          ${escapeHtml(area)}
        </div>
        ${items
          .map(
            (subject) => `
          <div class="palette-card ${subject.id === selectedId ? "selected" : ""}"
               style="--tile-color:${escapeHtml(subject.color_hex)}"
               data-subject-pick="${subject.id}" draggable="false" tabindex="0">
            <span class="dot" style="background:${escapeHtml(subject.color_hex)}"></span>
            <div>
              <strong>${escapeHtml(subject.name)}</strong>
              <small>dificuldade ${subject.difficulty}</small>
              ${withActions ? `
              <div class="row-actions">
                <button class="btn btn-small" data-subject-action="edit" data-id="${subject.id}" type="button">Editar</button>
                <button class="btn btn-small btn-danger" data-subject-action="delete" data-id="${subject.id}" type="button">Excluir</button>
              </div>` : ""}
            </div>
          </div>`
          )
          .join("")}
      </div>`
    )
    .join("");
}

function renderSelectedSubject() {
  const root = document.getElementById("selected-subject");
  const subject = subjectById(selectedSubjectId);
  root.innerHTML = subject
    ? `<span class="dot" style="background:${escapeHtml(subject.color_hex)}"></span>
       <div><strong>${escapeHtml(subject.name)}</strong><small>${escapeHtml(subject.area)}</small></div>`
    : '<span class="placeholder">Selecione uma matéria na lateral.</span>';
}

function areaOptions(items) {
  const areas = Array.from(new Set(items.map((item) => item.subject?.area || item.area || "Sem área"))).sort();
  return [
    { key: "all", label: `Todas (${items.length})` },
    ...areas.map((area) => ({
      key: area,
      label: `${area} (${items.filter((item) => (item.subject?.area || item.area || "Sem área") === area).length})`,
    })),
  ];
}

function renderFilters(root, options, activeKey, attribute) {
  root.innerHTML = options
    .map(
      (option) => `
      <button type="button" class="filter-chip ${activeKey === option.key ? "is-active" : ""}"
              ${attribute}="${escapeHtml(option.key)}" aria-pressed="${activeKey === option.key}">
        ${escapeHtml(option.label)}
      </button>`
    )
    .join("");
}

function renderSubjects() {
  const root = document.getElementById("subject-palette");
  const filterRoot = document.getElementById("subject-filters");
  const options = areaOptions(subjects);
  if (subjectArea !== "all" && !options.some((option) => option.key === subjectArea)) {
    subjectArea = "all";
  }
  renderFilters(filterRoot, options, subjectArea, "data-subject-area");
  filterRoot.querySelectorAll("[data-subject-area]").forEach((button) => {
    button.addEventListener("click", () => {
      subjectArea = button.dataset.subjectArea;
      renderSubjects();
    });
  });

  const visible = subjects.filter(
    (subject) => subjectArea === "all" || (subject.area || "Sem área") === subjectArea
  );

  root.innerHTML = visible.length
    ? visible
        .map(
          (subject) => `
        <div class="subject-chip ${subject.id === selectedSubjectId ? "is-selected" : ""}"
             style="--tile-color:${escapeHtml(subject.color_hex)}"
             data-subject-pick="${subject.id}" tabindex="0">
          <span class="dot" style="background:${escapeHtml(subject.color_hex)}"></span>
          <span class="chip-body">
            <strong>${escapeHtml(subject.name)}</strong>
            <small>dificuldade ${subject.difficulty} · ${escapeHtml(subject.area || "Sem área")}</small>
          </span>
          <span class="chip-actions">
            <button class="btn btn-small" data-subject-action="edit" data-id="${subject.id}" type="button">Editar</button>
            <button class="btn btn-small btn-danger" data-subject-action="delete" data-id="${subject.id}" type="button">Excluir</button>
          </span>
        </div>`
        )
        .join("")
    : '<p class="empty-hint">Nenhuma matéria nesta área.</p>';

  root.querySelectorAll("[data-subject-pick]").forEach((element) => {
    element.addEventListener("click", (event) => {
      if (event.target.closest("[data-subject-action]")) return;
      selectedSubjectId = Number(element.dataset.subjectPick);
      renderSubjects();
    });
    element.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.target.closest("[data-subject-action]")) element.click();
    });
  });
  root.querySelectorAll("[data-subject-action]").forEach((button) => {
    button.addEventListener("click", () => {
      const subject = subjectById(Number(button.dataset.id));
      openSubjectModal(subject);
    });
  });
  renderSelectedSubject();
}

function renderSubjectPicker(container, selectedId) {
  container.innerHTML = subjects.length
    ? paletteHtml(selectedId)
    : '<p class="empty-hint">Cadastre uma matéria primeiro.</p>';
  container.querySelectorAll("[data-subject-pick]").forEach((element) => {
    element.addEventListener("click", () => {
      selectedId = Number(element.dataset.subjectPick);
      renderSubjectPicker(container, selectedId);
    });
  });
  return () => selectedId;
}

function renderCards() {
  const list = document.getElementById("card-list");
  const filterRoot = document.getElementById("card-filters");
  const options = areaOptions(cards);
  if (cardArea !== "all" && !options.some((option) => option.key === cardArea)) {
    cardArea = "all";
  }
  renderFilters(filterRoot, options, cardArea, "data-card-area");
  filterRoot.querySelectorAll("[data-card-area]").forEach((button) => {
    button.addEventListener("click", () => {
      cardArea = button.dataset.cardArea;
      renderCards();
    });
  });

  const visible = cards.filter(
    (card) => cardArea === "all" || (card.subject?.area || "Sem área") === cardArea
  );

  list.innerHTML = visible.length
    ? visible
        .map((card) => {
          const subject = subjectById(card.subject_id);
          const statusClass = card.status === "mastered" ? "mastered" : card.status === "studying" ? "studying" : "";
          return `
        <article class="library-tile" style="--tile-color:${escapeHtml(subject?.color_hex || "#94a3b8")}">
          <span class="tag tile-status ${statusClass}">${escapeHtml(statusLabels[card.status] || card.status)}</span>
          <h3>${escapeHtml(card.title)}</h3>
          <div class="tile-subject">
            <span class="dot" style="background:${escapeHtml(subject?.color_hex || "#94a3b8")}"></span>
            ${escapeHtml(subject?.name || "Sem matéria")} · ${escapeHtml(subject?.area || "Sem área")}
          </div>
          <p class="tile-description">${escapeHtml(card.description || "Sem descrição. Abra a edição para adicionar contexto.")}</p>
          <div class="tile-meta">Dificuldade ${card.difficulty} · ${card.allocation_count} alocação(ões)</div>
          <div class="tile-actions">
            <button data-card-action="edit" data-id="${card.id}" type="button">Editar</button>
            <button data-card-action="feynman" data-id="${card.id}" type="button">Feynman</button>
            <button class="is-danger" data-card-action="delete" data-id="${card.id}" type="button">Excluir</button>
          </div>
        </article>`;
        })
        .join("")
    : '<p class="muted">Nenhum card criado nesta área.</p>';
}

async function load() {
  try {
    [subjects, cards, areas] = await Promise.all([
      api("/api/subjects"),
      api("/api/cards"),
      api("/api/areas"),
    ]);
    if (selectedSubjectId && !subjectById(selectedSubjectId)) selectedSubjectId = null;
    renderSubjects();
    renderCards();
  } catch (error) {
    toast(error.message, "error");
  }
}

async function run(fn, success) {
  try {
    await fn();
    toast(success, "success");
    await load();
  } catch (error) {
    toast(error.message, "error");
  }
}

function renderSwatches(container, selected) {
  const colors = colorPalette.includes(selected) ? colorPalette : [selected, ...colorPalette];
  container.innerHTML = colors
    .map(
      (color) => `
      <button class="color-swatch ${color === selected ? "selected" : ""}"
              style="--swatch:${escapeHtml(color)}" data-color="${escapeHtml(color)}"
              aria-label="Cor ${escapeHtml(color)}" aria-pressed="${color === selected}"
              type="button"></button>`
    )
    .join("");
  container.querySelectorAll(".color-swatch").forEach((button) => {
    button.addEventListener("click", () => renderSwatches(container, button.dataset.color));
  });
  return () => container.querySelector(".color-swatch.selected")?.dataset.color || colorPalette[0];
}

function openSubjectModal(subject = null) {
  const editing = Boolean(subject);
  const currentArea = subject?.area || areas[0]?.name || "Natureza";
  const areaNames = Array.from(new Set([...areas.map((area) => area.name), currentArea]));
  const body = `
    <div class="field">
      <label for="s-name">Nome da matéria</label>
      <input id="s-name" value="${escapeHtml(subject?.name || "")}">
    </div>
    <div class="field">
      <label for="s-area">Área</label>
      <select id="s-area">
        ${areaNames
          .map(
            (name) =>
              `<option value="${escapeHtml(name)}" ${areaKey(name) === areaKey(currentArea) ? "selected" : ""}>${escapeHtml(name)}</option>`
          )
          .join("")}
        <option value="__new__">+ Criar nova área</option>
      </select>
      <input id="s-area-new" class="hidden" placeholder="Nome da nova área">
    </div>
    <div class="field">
      <label>Cor da matéria</label>
      <div class="color-grid" id="s-color"></div>
    </div>
    <div class="field">
      <label for="s-difficulty">Dificuldade</label>
      <select id="s-difficulty">
        ${[1, 2, 3, 4, 5]
          .map(
            (value) =>
              `<option value="${value}" ${value === (subject?.difficulty || 3) ? "selected" : ""}>${value}</option>`
          )
          .join("")}
      </select>
    </div>
    <div class="form-actions">
      <button class="btn btn-primary" id="save" type="button">Salvar</button>
      ${editing ? '<button class="btn btn-danger" id="delete" type="button">Excluir</button>' : ""}
    </div>`;

  openModal(editing ? "Editar matéria" : "Nova matéria", body, (root, close) => {
    const areaSelect = root.querySelector("#s-area");
    const newAreaInput = root.querySelector("#s-area-new");
    areaSelect.addEventListener("change", () => {
      const creating = areaSelect.value === "__new__";
      newAreaInput.classList.toggle("hidden", !creating);
      if (creating) newAreaInput.focus();
    });
    const getColor = renderSwatches(
      root.querySelector("#s-color"),
      subject?.color_hex || colorPalette[0]
    );

    root.querySelector("#delete")?.addEventListener("click", () => {
      close();
      openModal(
        "Excluir matéria",
        `<p>Excluir <strong>${escapeHtml(subject.name)}</strong>? Cards vinculados impedem a exclusão.</p>
         <div class="form-actions"><button class="btn btn-danger" id="confirm" type="button">Excluir</button></div>`,
        (_confirmRoot, closeConfirm) => {
          _confirmRoot.querySelector("#confirm").addEventListener("click", () =>
            run(async () => {
              await api(`/api/subjects/${subject.id}`, { method: "DELETE" });
              closeConfirm();
            }, "Matéria excluída")
          );
        }
      );
    });

    root.querySelector("#save").addEventListener("click", async () => {
      const creatingArea = areaSelect.value === "__new__";
      const areaName = (creatingArea ? newAreaInput.value : areaSelect.value).trim();
      if (!areaName) {
        toast("Informe o nome da área", "error");
        return;
      }
      await run(async () => {
        if (creatingArea) {
          await api("/api/areas", { method: "POST", body: { name: areaName } }).catch(() => null);
        }
        const payload = {
          name: root.querySelector("#s-name").value,
          area: areaName,
          color_hex: getColor(),
          difficulty: Number(root.querySelector("#s-difficulty").value),
        };
        if (editing) await api(`/api/subjects/${subject.id}`, { method: "PATCH", body: payload });
        else await api("/api/subjects", { method: "POST", body: payload });
        close();
      }, editing ? "Matéria atualizada" : "Matéria criada");
    });
  });
}

document.getElementById("new-subject").addEventListener("click", () => openSubjectModal());

document.getElementById("card-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form));
  if (!selectedSubjectId) {
    toast("Selecione uma matéria", "error");
    return;
  }
  run(
    () =>
      api("/api/cards", {
        method: "POST",
        body: {
          subject_id: selectedSubjectId,
          title: data.title,
          description: data.description,
          difficulty: Number(data.difficulty),
        },
      }),
    "Card criado"
  );
  form.reset();
});

document.getElementById("card-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-card-action]");
  if (!button) return;
  const card = cards.find((item) => item.id === Number(button.dataset.id));
  if (!card) return;
  const action = button.dataset.cardAction;

  if (action === "feynman") {
    location.href = `feynman.html?card=${card.id}`;
    return;
  }

  if (action === "delete") {
    openModal("Excluir card", `<p>Excluir <strong>${escapeHtml(card.title)}</strong> e todo o seu histórico?</p>
      <div class="form-actions"><button class="btn btn-danger" id="confirm" type="button">Excluir</button></div>`, (root, close) => {
      root.querySelector("#confirm").addEventListener("click", () =>
        run(async () => {
          await api(`/api/cards/${card.id}`, { method: "DELETE" });
          close();
        }, "Card excluído")
      );
    });
    return;
  }

  openModal(
    "Editar card",
    `<div class="field"><label for="c-title">Título</label><input id="c-title" value="${escapeHtml(card.title)}"></div>
     <div class="field"><label>Matéria</label><div id="c-subject-picker"></div></div>
     <div class="field"><label for="c-description">Descrição</label><textarea id="c-description" style="min-height:100px">${escapeHtml(card.description || "")}</textarea></div>
     <div class="field"><label for="c-difficulty">Dificuldade</label><select id="c-difficulty">
       ${[1, 2, 3, 4, 5].map((value) => `<option value="${value}" ${value === card.difficulty ? "selected" : ""}>${value}</option>`).join("")}
     </select></div>
     <div class="field"><label>Status atual</label>
       <div><span class="tag ${card.status === "mastered" ? "mastered" : card.status === "studying" ? "studying" : ""}">${escapeHtml(statusLabels[card.status] || card.status)}</span></div>
       <small class="muted">Calculado automaticamente: um card só vira dominado quando todas as suas revisões são concluídas.</small>
     </div>
     <div class="form-actions"><button class="btn btn-primary" id="save" type="button">Salvar</button></div>`,
    (root, close) => {
      const getSubjectId = renderSubjectPicker(root.querySelector("#c-subject-picker"), card.subject_id);
      root.querySelector("#save").addEventListener("click", () =>
        run(async () => {
          await api(`/api/cards/${card.id}`, {
            method: "PATCH",
            body: {
              title: root.querySelector("#c-title").value,
              subject_id: getSubjectId(),
              description: root.querySelector("#c-description").value,
              difficulty: Number(root.querySelector("#c-difficulty").value),
            },
          });
          close();
        }, "Card atualizado")
      );
    }
  );
});

requireSession().then((session) => {
  if (session) load();
});
