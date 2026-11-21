import { api } from "./api.js";

const THEME_KEY = "kerno-theme";

function currentTheme() {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

function applyTheme(theme, persist = false) {
  document.documentElement.dataset.theme = theme;
  if (persist) {
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      // Alguns navegadores bloqueiam localStorage em modo privado; o tema ainda muda na sessão.
    }
  }
  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    const goingTo = theme === "dark" ? "claro" : "escuro";
    const icon = button.querySelector("[data-theme-icon]");
    if (icon) icon.textContent = theme === "dark" ? "☀" : "☾";
    else button.textContent = theme === "dark" ? "☀" : "☾";
    button.setAttribute("aria-label", `Ativar tema ${goingTo}`);
    button.title = `Tema ${goingTo}`;
  });
  document.dispatchEvent(new CustomEvent("kerno:themechange", { detail: { theme } }));
}

function initTheme() {
  if (document.documentElement.dataset.theme) {
    applyTheme(currentTheme());
  } else {
    // Fallback caso o script inline no <head> não tenha rodado (ex.: CSP rígida).
    let saved = null;
    try {
      saved = localStorage.getItem(THEME_KEY);
    } catch {
      // Sem acesso ao localStorage, usa a preferência do sistema.
    }
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    applyTheme(saved || (prefersDark ? "dark" : "light"));
  }

  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.addEventListener("click", () => {
      applyTheme(currentTheme() === "dark" ? "light" : "dark", true);
    });
  });

  if (window.matchMedia) {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = (event) => {
      let saved = null;
      try {
        saved = localStorage.getItem(THEME_KEY);
      } catch {
        // Sem preferência salva, acompanha o sistema.
      }
      if (!saved) applyTheme(event.matches ? "dark" : "light");
    };
    if (media.addEventListener) media.addEventListener("change", onChange);
    else if (media.addListener) media.addListener(onChange);
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initTheme, { once: true });
} else {
  initTheme();
}

export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

export function toast(message, type = "") {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const element = document.createElement("div");
  element.className = `toast ${type}`;
  element.textContent = message;
  root.appendChild(element);
  setTimeout(() => element.remove(), 3500);
}

export function openModal(title, bodyHtml, setup) {
  const backdrop = document.createElement("div");
  backdrop.className = "modal-backdrop";
  backdrop.innerHTML = `
    <div class="modal">
      <div class="modal-header">
        <h2>${escapeHtml(title)}</h2>
        <button class="modal-close" type="button" aria-label="Fechar">&times;</button>
      </div>
      <div class="modal-body">${bodyHtml}</div>
    </div>`;
  document.body.appendChild(backdrop);
  const close = () => backdrop.remove();
  backdrop.querySelector(".modal-close").addEventListener("click", close);
  backdrop.addEventListener("click", (event) => {
    if (event.target === backdrop) close();
  });
  if (setup) setup(backdrop, close);
  return { close, root: backdrop };
}

export function setupNav() {
  const current = location.pathname.split("/").pop() || "index.html";
  let activeLabel = "";
  document.querySelectorAll(".rail-nav a, .main-nav a").forEach((link) => {
    const isActive = link.getAttribute("href") === current;
    link.classList.toggle("active", isActive);
    if (isActive) {
      link.setAttribute("aria-current", "page");
      activeLabel = link.textContent.trim().replace(/^\d+\s*/, "");
    } else {
      link.removeAttribute("aria-current");
    }
  });
  document.querySelectorAll("[data-crumb-current]").forEach((crumb) => {
    crumb.textContent = activeLabel || "Página";
  });
}

export async function requireSession() {
  try {
    const user = await api("/api/auth/me");
    const features = await api("/api/auth/features");
    const label = document.getElementById("user-label");
    if (label) {
      const badge = features.ai_enabled && features.ai_allowed ? " · IA" : "";
      label.textContent = `${user.username}${badge}`;
    }
    document.querySelectorAll("[data-logout]").forEach((button) => {
      button.addEventListener("click", async () => {
        await api("/api/auth/logout", { method: "POST" });
        location.href = "login.html";
      });
    });
    setupNav();
    return { ...user, features };
  } catch {
    const next = encodeURIComponent(location.pathname + location.search);
    location.href = `login.html?next=${next}`;
    return null;
  }
}

export function mondayIso(date = new Date()) {
  const copy = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const day = (copy.getDay() + 6) % 7;
  copy.setDate(copy.getDate() - day);
  const pad = (value) => String(value).padStart(2, "0");
  return `${copy.getFullYear()}-${pad(copy.getMonth() + 1)}-${pad(copy.getDate())}`;
}

export function shiftWeek(iso, days) {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(year, month - 1, day);
  date.setDate(date.getDate() + days);
  return mondayIso(date);
}

export function weekLabel(iso) {
  const [year, month, day] = iso.split("-").map(Number);
  const start = new Date(year, month - 1, day);
  const end = new Date(start);
  end.setDate(end.getDate() + 6);
  const fmt = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "short" });
  return `${fmt.format(start)} a ${fmt.format(end)} de ${end.getFullYear()}`;
}

export function datesForWeek(iso) {
  const [year, month, day] = iso.split("-").map(Number);
  const start = new Date(year, month - 1, day);
  return Array.from({ length: 7 }, (_, index) => {
    const date = new Date(start);
    date.setDate(start.getDate() + index);
    return String(date.getDate()).padStart(2, "0");
  });
}
