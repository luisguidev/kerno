import { api } from "./api.js";
import { autosizeTextarea, escapeHtml, openModal, requireSession, setupAllocation, toast } from "./ui.js";

let subjects = [];
let cards = [];
let areas = [];
let assuntos = [];
let selectedSubjectId = null;
let selectedAssuntoId = null;
let subjectArea = "all";
let cardArea = "all";

const descriptionInput = document.getElementById("card-description");
descriptionInput?.addEventListener("input", () => autosizeTextarea(descriptionInput));
autosizeTextarea(descriptionInput);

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

function assuntoOptionsHtml(items, selectedId, emptyLabel) {
  if (!items.length) return `<option value="">${escapeHtml(emptyLabel)}</option>`;
  return [
    `<option value="">Escolha um assunto</option>`,
    ...items.map(
      (assunto) =>
        `<option value="${assunto.id}" ${assunto.id === selectedId ? "selected" : ""}>${escapeHtml(assunto.name)}</option>`
    ),
  ].join("");
}

function renderAssuntoSelect() {
  const select = document.getElementById("card-assunto");
  const button = document.getElementById("new-assunto");
  if (button) button.disabled = !selectedSubjectId;
  if (!select) return;
  if (!selectedSubjectId) {
    select.innerHTML = '<option value="">Escolha uma matéria</option>';
    select.disabled = true;
    return;
  }
  select.innerHTML = assuntoOptionsHtml(
    assuntos,
    selectedAssuntoId,
    "Nenhum assunto. Crie um"
  );
  select.disabled = assuntos.length === 0;
  if (selectedAssuntoId && !assuntos.some((item) => item.id === selectedAssuntoId)) {
    selectedAssuntoId = null;
  }
  select.value = selectedAssuntoId ? String(selectedAssuntoId) : "";
}

async function refreshAssuntoPicker(select, subjectId, selectedId) {
  if (!select) return null;
  if (!subjectId) {
    select.innerHTML = '<option value="">Escolha uma matéria</option>';
    select.disabled = true;
    return null;
  }
  const options = await api(`/api/assuntos?subject_id=${subjectId}`);
  select.innerHTML = assuntoOptionsHtml(
    options,
    selectedId,
    "Nenhum assunto. Crie um"
  );
  select.disabled = options.length === 0;
  if (!options.some((item) => item.id === selectedId)) {
    select.value = "";
    return null;
  }
  select.value = String(selectedId);
  return selectedId;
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
          <span class="area-dot" style="background:${escapeHtml(areaColor(area) || items[0]?.color_hex || "#94a3b8")}"></span>
          ${escapeHtml(area)}
        </div>
        ${items
          .map(
            (subject) => `
          <div class="palette-card ${subject.id === selectedId ? "selected" : ""}"
               style="--tile-color:${escapeHtml(subject.color_hex)}"
               data-subject-pick="${subject.id}" data-allocation-id="${subject.id}" draggable="false" tabindex="0">
            <span class="dot" style="background:${escapeHtml(subject.color_hex)}"></span>
            <div>
              <strong>${escapeHtml(subject.name)}</strong>
              <small>dificuldade ${subject.difficulty}</small>
              ${withActions ? `
              <div>
                <button class="btn btn-small btn-secondary" data-subject-action="edit" data-id="${subject.id}" type="button">Editar</button>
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
  if (subject?.color_hex) root.style.setProperty("--tile-color", subject.color_hex);
  else root.style.removeProperty("--tile-color");
  root.innerHTML = subject
    ? `<span class="dot" style="background:${escapeHtml(subject.color_hex)}"></span>
       <div><strong>${escapeHtml(subject.name)}</strong><small>${escapeHtml(subject.area)}</small></div>`
    : '<span class="placeholder">Selecione uma matéria na lateral.</span>';
}

function areaColor(name) {
  const match = areas.find((area) => areaKey(area.name) === areaKey(name));
  return match?.color_hex || null;
}

function areaOptions(items) {
  const names = Array.from(
    new Set(items.map((item) => item.subject?.area || item.area || "Sem área"))
  ).sort((a, b) => a.localeCompare(b, "pt-BR"));
  return [
    { key: "all", label: `Todas (${items.length})`, color: null },
    ...names.map((name) => ({
      key: name,
      label: `${name} (${items.filter((item) => (item.subject?.area || item.area || "Sem área") === name).length})`,
      color: areaColor(name),
    })),
  ];
}

function renderFilters(root, options, activeKey, attribute) {
  root.innerHTML = options
    .map((option) => {
      const active = activeKey === option.key;
      const colorAttr = option.color
        ? `style="--filter-color:${escapeHtml(option.color)}" data-area-color="true"`
        : "";
      return `
      <button type="button" class="btn btn-secondary filter-chip ${active ? "is-active" : ""}"
              ${attribute}="${escapeHtml(option.key)}" ${colorAttr} aria-pressed="${active}">
        ${escapeHtml(option.label)}
      </button>`;
    })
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
             data-subject-pick="${subject.id}" data-allocation-id="${subject.id}" tabindex="0">
          <span class="dot" style="background:${escapeHtml(subject.color_hex)}"></span>
          <span class="chip-body">
            <strong>${escapeHtml(subject.name)}</strong>
            <small>dificuldade ${subject.difficulty} · ${escapeHtml(subject.area || "Sem área")}</small>
          </span>
          <span class="chip-actions">
            <button class="btn btn-small btn-secondary" data-subject-action="edit" data-id="${subject.id}" type="button">Editar</button>
            <button class="btn btn-small btn-danger" data-subject-action="delete" data-id="${subject.id}" type="button">Excluir</button>
          </span>
        </div>`
        )
        .join("")
    : '<p class="empty-hint">Nenhuma matéria nesta área.</p>';

  setupAllocation({
    root,
    target: document.getElementById("selected-subject"),
    selector: "[data-subject-pick]",
    kind: "subject",
    ignoreSelector: "[data-subject-action]",
    onAllocate: async (id) => {
      selectedSubjectId = id;
      selectedAssuntoId = null;
      assuntos = await api(`/api/assuntos?subject_id=${id}`).catch(() => []);
      renderSubjects();
      renderAssuntoSelect();
    },
  });
  root.querySelectorAll("[data-subject-action]").forEach((button) => {
    button.addEventListener("click", () => {
      const subject = subjectById(Number(button.dataset.id));
      openSubjectModal(subject);
    });
  });
  renderSelectedSubject();
  renderAssuntoSelect();
}

function renderSubjectPicker(container, selectedId, onChange) {
  container.innerHTML = subjects.length
    ? paletteHtml(selectedId)
    : '<p class="empty-hint">Cadastre uma matéria primeiro.</p>';
  setupAllocation({
    root: container,
    selector: "[data-subject-pick]",
    kind: "subject",
    onAllocate: (id) => {
      selectedId = id;
      renderSubjectPicker(container, selectedId, onChange);
      if (onChange) onChange(id);
    },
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
          <h3>${escapeHtml(card.topico)}</h3>
          <div class="tile-subject">
            <span class="dot" style="background:${escapeHtml(subject?.color_hex || "#94a3b8")}"></span>
            ${escapeHtml(subject?.name || "Sem matéria")} · ${escapeHtml(card.assunto?.name || "Sem assunto")}
          </div>
          <p class="tile-description">${escapeHtml(card.description || "Sem descrição. Abra a edição para adicionar contexto.")}</p>
          <div class="tile-meta">Dificuldade ${card.difficulty} · ${card.allocation_count} alocação(ões)</div>
          <div class="tile-actions">
            <button class="btn btn-secondary" data-card-action="edit" data-id="${card.id}" type="button">Editar</button>
            <button class="btn btn-secondary" data-card-action="feynman" data-id="${card.id}" type="button">Feynman</button>
            <button class="btn btn-danger" data-card-action="delete" data-id="${card.id}" type="button">Excluir</button>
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
    if (selectedSubjectId && !subjectById(selectedSubjectId)) {
      selectedSubjectId = null;
      selectedAssuntoId = null;
    }
    assuntos = selectedSubjectId
      ? await api(`/api/assuntos?subject_id=${selectedSubjectId}`)
      : [];
    if (
      selectedAssuntoId &&
      !assuntos.some((item) => item.id === selectedAssuntoId)
    ) {
      selectedAssuntoId = null;
    }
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
      <button class="btn btn-tertiary color-swatch ${color === selected ? "selected" : ""}"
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

function openAssuntoModal() {
  if (!selectedSubjectId) {
    toast("Selecione uma matéria", "error");
    return;
  }
  const subject = subjectById(selectedSubjectId);
  const body = `
    <div class="field">
      <label>Matéria</label>
      <p class="muted">${escapeHtml(subject?.name || "")}</p>
    </div>
    <div class="field">
      <label for="a-name">Nome do assunto</label>
      <input id="a-name" placeholder="Ex.: Cinemática">
    </div>
    <div class="form-actions">
      <button class="btn btn-primary" id="save" type="button">Salvar</button>
    </div>`;

  openModal("Criar assunto", body, (root, close) => {
    root.querySelector("#save").addEventListener("click", async () => {
      const name = root.querySelector("#a-name").value.trim();
      if (!name) {
        toast("Informe o nome do assunto", "error");
        return;
      }
      try {
        const created = await api("/api/assuntos", {
          method: "POST",
          body: { subject_id: selectedSubjectId, name },
        });
        selectedAssuntoId = created.id;
        close();
        await load();
        toast("Assunto criado", "success");
      } catch (error) {
        toast(error.message, "error");
      }
    });
  });
}

document.getElementById("new-assunto").addEventListener("click", openAssuntoModal);

document.getElementById("card-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form));
  if (!selectedSubjectId) {
    toast("Selecione uma matéria", "error");
    return;
  }
  if (!selectedAssuntoId) {
    toast("Escolha um assunto", "error");
    return;
  }
  try {
    await api("/api/cards", {
      method: "POST",
      body: {
        subject_id: selectedSubjectId,
        assunto_id: selectedAssuntoId,
        topico: data.topico,
        description: data.description,
        difficulty: Number(data.difficulty),
      },
    });
    form.reset();
    autosizeTextarea(descriptionInput);
    renderAssuntoSelect();
    await load();
    toast("Card criado", "success");
  } catch (error) {
    toast(error.message, "error");
  }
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
    openModal("Excluir card", `<p>Excluir <strong>${escapeHtml(card.topico)}</strong> e todo o seu histórico?</p>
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
    `<div class="field"><label>Matéria</label><div id="c-subject-picker"></div></div>
     <div class="field"><label for="c-assunto">Assunto</label><select id="c-assunto"></select></div>
     <div class="field"><label for="c-topico">Tópico</label><input id="c-topico" value="${escapeHtml(card.topico)}"></div>
     <div class="field"><label for="c-description">Descrição</label><textarea id="c-description" class="textarea-autosize" rows="1">${escapeHtml(card.description || "")}</textarea></div>
     <div class="field"><label for="c-difficulty">Dificuldade</label><select id="c-difficulty">
       ${[1, 2, 3, 4, 5].map((value) => `<option value="${value}" ${value === card.difficulty ? "selected" : ""}>${value}</option>`).join("")}
     </select></div>
     <div class="field"><label>Status atual</label>
       <div><span class="tag ${card.status === "mastered" ? "mastered" : card.status === "studying" ? "studying" : ""}">${escapeHtml(statusLabels[card.status] || card.status)}</span></div>
       <small class="muted">Calculado automaticamente: um card só vira dominado quando todas as suas revisões são concluídas.</small>
     </div>
     <div class="form-actions"><button class="btn btn-primary" id="save" type="button">Salvar</button></div>`,
    (root, close) => {
      let assuntoId = card.assunto_id || null;
      const description = root.querySelector("#c-description");
      description.addEventListener("input", () => autosizeTextarea(description));
      requestAnimationFrame(() => autosizeTextarea(description));
      const assuntoSelect = root.querySelector("#c-assunto");
      const getSubjectId = renderSubjectPicker(
        root.querySelector("#c-subject-picker"),
        card.subject_id,
        async (subjectId) => {
          assuntoId = await refreshAssuntoPicker(assuntoSelect, subjectId, null);
        }
      );
      refreshAssuntoPicker(assuntoSelect, card.subject_id, assuntoId).then((selected) => {
        assuntoId = selected;
      });
      root.querySelector("#save").addEventListener("click", () => {
        if (!assuntoId) {
          toast("Escolha um assunto", "error");
          return;
        }
        run(async () => {
          await api(`/api/cards/${card.id}`, {
            method: "PATCH",
            body: {
              topico: root.querySelector("#c-topico").value,
              subject_id: getSubjectId(),
              assunto_id: assuntoId,
              description: root.querySelector("#c-description").value,
              difficulty: Number(root.querySelector("#c-difficulty").value),
            },
          });
          close();
        }, "Card atualizado");
      });
    }
  );
});

requireSession().then((session) => {
  if (session) load();
});
