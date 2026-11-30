// Fila de cards compartilhada entre Painel e Feynman: filtros por área e árvore área > matéria > assunto > card.
import { escapeHtml } from "./ui.js";

const FALLBACK_COLOR = "#94a3b8";

export function readTreeState(key) {
  try {
    return new Set(JSON.parse(localStorage.getItem(key) || "[]"));
  } catch {
    return new Set();
  }
}

export function saveTreeState(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(Array.from(value)));
  } catch {
    return;
  }
}

function areaNameOf(card) {
  return card.subject?.area || "Sem área";
}

function areaColorOf(card) {
  return card.subject?.area_color_hex || card.subject?.color_hex || FALLBACK_COLOR;
}

function subjectColorOf(card) {
  return card.subject?.color_hex || FALLBACK_COLOR;
}

export function createCardTree({
  filtersRoot,
  groupsRoot,
  getCards,
  getFilter,
  setFilter,
  getQuery = () => "",
  collapsedAreas,
  collapsedSubjects,
  collapsedAssuntos,
  storageKeys,
  getSelectedId = () => null,
  cardExtraHtml = () => "",
  draggable = () => false,
  allocationId = false,
  showAreaDot = true,
  showSubjectDot = true,
}) {
  const areasCollapsed = collapsedAreas || new Set();
  const subjectsCollapsed = collapsedSubjects || new Set();
  const assuntosCollapsed = collapsedAssuntos || new Set();

  function renderFilters() {
    const cards = getCards();
    const areas = new Map();
    cards.forEach((card) => {
      const key = areaNameOf(card);
      if (!areas.has(key)) {
        areas.set(key, { key, label: key, color: areaColorOf(card), count: 0 });
      }
      const entry = areas.get(key);
      entry.count += 1;
      if (card.subject?.area_color_hex) entry.color = card.subject.area_color_hex;
    });

    const options = [
      { key: "all", label: `Todas (${cards.length})`, color: null },
      ...Array.from(areas.values())
        .sort((a, b) => a.label.localeCompare(b.label, "pt-BR"))
        .map((area) => ({
          key: area.key,
          label: `${area.label} (${area.count})`,
          color: area.color,
        })),
    ];

    filtersRoot.innerHTML = options
      .map((option) => {
        const active = String(getFilter()) === option.key;
        const attrs = option.color
          ? `data-area-filter="${escapeHtml(option.key)}" style="--filter-color:${escapeHtml(option.color)}"`
          : 'data-filter="all"';
        return `
        <button type="button" class="btn btn-secondary filter-chip ${active ? "is-active" : ""}"
                ${attrs} aria-pressed="${active}">
          ${escapeHtml(option.label)}
        </button>`;
      })
      .join("");

    filtersRoot.querySelectorAll("button").forEach((button) => {
      button.addEventListener("click", () => {
        setFilter(button.dataset.areaFilter ?? button.dataset.filter ?? "all");
      });
    });
  }

  function renderTree() {
    const cards = getCards();
    const query = getQuery().trim().toLocaleLowerCase("pt-BR");
    const activeFilter = String(getFilter());
    const visible = cards.filter((card) => {
      const matchesFilter = activeFilter === "all" || areaNameOf(card) === activeFilter;
      const haystack = `${card.topico} ${card.subject?.name || ""} ${card.assunto?.name || ""} ${areaNameOf(card)}`
        .toLocaleLowerCase("pt-BR");
      return matchesFilter && (!query || haystack.includes(query));
    });

    if (!visible.length) {
      groupsRoot.innerHTML = cards.length
        ? '<p class="empty-hint">Nenhum card corresponde à busca ou ao filtro atual.</p>'
        : '<p class="empty-hint">A fila está vazia. Crie cards na página Cards para começar a planejar.</p>';
      return;
    }

    const areaTree = new Map();
    visible.forEach((card) => {
      const areaName = areaNameOf(card);
      const subjectId = card.subject_id || 0;
      const assuntoId = card.assunto?.id || 0;
      if (!areaTree.has(areaName)) {
        areaTree.set(areaName, {
          name: areaName,
          color: areaColorOf(card),
          subjects: new Map(),
        });
      }
      const area = areaTree.get(areaName);
      if (card.subject?.area_color_hex) area.color = card.subject.area_color_hex;

      if (!area.subjects.has(subjectId)) {
        area.subjects.set(subjectId, {
          id: subjectId,
          name: card.subject?.name || "Sem matéria",
          color: subjectColorOf(card),
          assuntos: new Map(),
        });
      }
      const subject = area.subjects.get(subjectId);
      if (!subject.assuntos.has(assuntoId)) {
        subject.assuntos.set(assuntoId, {
          id: assuntoId,
          name: card.assunto?.name || "Sem assunto",
          cards: [],
        });
      }
      subject.assuntos.get(assuntoId).cards.push(card);
    });

    const cardHtml = (card) => `
      <div class="palette-card ${getSelectedId() === card.id ? "selected" : ""}"
           style="--tile-color:${escapeHtml(subjectColorOf(card))}"
           data-card-id="${card.id}" ${allocationId ? `data-allocation-id="${card.id}"` : ""}
           draggable="${draggable()}" tabindex="0">
        <div>
          <strong>${escapeHtml(card.topico)}</strong>
          <small>${escapeHtml(card.subject?.name || "")}${card.assunto?.name ? ` · ${escapeHtml(card.assunto.name)}` : ""}</small>
          ${cardExtraHtml(card)}
        </div>
      </div>`;

    groupsRoot.innerHTML = Array.from(areaTree.values())
      .sort((a, b) => a.name.localeCompare(b.name, "pt-BR"))
      .map((area) => {
        const areaOpen = !areasCollapsed.has(area.name);
        const areaCount = Array.from(area.subjects.values()).reduce(
          (sum, subject) =>
            sum +
            Array.from(subject.assuntos.values()).reduce((s, assunto) => s + assunto.cards.length, 0),
          0
        );
        return `
        <div class="area-group tree-group">
          <button class="area-title tree-toggle tree-node--area" type="button"
                  data-tree-toggle="area" data-tree-id="${escapeHtml(area.name)}"
                  aria-expanded="${areaOpen}"
                  style="--tile-color:${escapeHtml(area.color)}">
            <span class="tree-chevron">${areaOpen ? "▾" : "▸"}</span>
            ${showAreaDot ? `<span class="area-dot" style="background:${escapeHtml(area.color)}"></span>` : ""}
            ${escapeHtml(area.name)} <span class="area-count">${areaCount}</span>
          </button>
          ${areaOpen
            ? `<div class="tree-children">
                ${Array.from(area.subjects.values())
                  .map((subject) => {
                    const subjectOpen = !subjectsCollapsed.has(subject.id);
                    const subjectCount = Array.from(subject.assuntos.values()).reduce(
                      (sum, assunto) => sum + assunto.cards.length,
                      0
                    );
                    return `
                    <div class="tree-node tree-node--subject">
                      <button class="area-title tree-toggle tree-node--subject-title" type="button"
                              data-tree-toggle="subject" data-tree-id="${subject.id}"
                              aria-expanded="${subjectOpen}">
                        <span class="tree-chevron">${subjectOpen ? "▾" : "▸"}</span>
                        ${showSubjectDot ? `<span class="dot" style="background:${escapeHtml(subject.color)}"></span>` : ""}
                        ${escapeHtml(subject.name)} <span class="area-count">${subjectCount}</span>
                      </button>
                      ${subjectOpen
                        ? `<div class="tree-children">
                            ${Array.from(subject.assuntos.values())
                              .map((assunto) => {
                                const assuntoOpen = !assuntosCollapsed.has(assunto.id);
                                return `
                                <div class="tree-node tree-node--assunto">
                                  <button class="area-title tree-toggle tree-node--assunto-title" type="button"
                                          data-tree-toggle="assunto" data-tree-id="${assunto.id}"
                                          aria-expanded="${assuntoOpen}">
                                    <span class="tree-chevron">${assuntoOpen ? "▾" : "▸"}</span>
                                    ${escapeHtml(assunto.name)} <span class="area-count">${assunto.cards.length}</span>
                                  </button>
                                  ${assuntoOpen ? `<div class="tree-children tree-children--cards">${assunto.cards.map(cardHtml).join("")}</div>` : ""}
                                </div>`;
                              })
                              .join("")}
                          </div>`
                        : ""}
                    </div>`;
                  })
                  .join("")}
              </div>`
            : ""}
        </div>`;
      })
      .join("");

    groupsRoot.querySelectorAll("[data-tree-toggle]").forEach((button) => {
      button.addEventListener("click", () => {
        const kind = button.dataset.treeToggle;
        const rawId = button.dataset.treeId;
        let collapsed;
        let key;
        let id;
        if (kind === "area") {
          collapsed = areasCollapsed;
          key = storageKeys.area;
          id = rawId;
        } else if (kind === "subject") {
          collapsed = subjectsCollapsed;
          key = storageKeys.subject;
          id = Number(rawId);
        } else {
          collapsed = assuntosCollapsed;
          key = storageKeys.assunto;
          id = Number(rawId);
        }
        if (collapsed.has(id)) collapsed.delete(id);
        else collapsed.add(id);
        if (key) saveTreeState(key, collapsed);
        renderTree();
      });
    });
  }

  function render() {
    renderFilters();
    renderTree();
  }

  render();
  return { render };
}
