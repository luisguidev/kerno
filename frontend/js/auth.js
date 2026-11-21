import { api } from "./api.js";
import { toast } from "./ui.js";

const params = new URLSearchParams(location.search);

// Aceita apenas caminhos relativos para não transformar o login em um redirecionador aberto.
function safeNext(value) {
  if (!value) return "index.html";
  if (value.startsWith("/") && !value.startsWith("//")) return value;
  return "index.html";
}

const next = safeNext(params.get("next"));
const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const loginSwitch = document.getElementById("login-switch");
const registerSwitch = document.getElementById("register-switch");
const title = document.getElementById("auth-title");
const subtitle = document.getElementById("auth-subtitle");
const eyebrow = document.getElementById("auth-eyebrow");

const copy = {
  login: {
    eyebrow: "Acesse sua conta",
    title: "Bem-vindo de volta",
    subtitle:
      "Entre para continuar de onde você parou. Seu plano da semana e suas explicações salvas estarão esperando por você.",
  },
  register: {
    eyebrow: "Primeiros passos",
    title: "Comece a organizar seus estudos",
    subtitle:
      "Crie uma conta para montar seu plano semanal, guardar explicações da Regra de Feynman e acompanhar seus recordes de cálculo. É rápido e não pede mais dados do que o necessário.",
  },
};

function activate(mode) {
  const registering = mode === "register";
  loginForm.classList.toggle("hidden", registering);
  registerForm.classList.toggle("hidden", !registering);
  loginSwitch.classList.toggle("hidden", registering);
  registerSwitch.classList.toggle("hidden", !registering);
  eyebrow.textContent = copy[mode].eyebrow;
  title.textContent = copy[mode].title;
  subtitle.textContent = copy[mode].subtitle;
  document.getElementById(registering ? "register-username" : "login-username").focus();
}

document.querySelectorAll("[data-auth-switch]").forEach((button) => {
  button.addEventListener("click", () => activate(button.dataset.authSwitch));
});
activate("login");

async function submit(form, path, label) {
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  button.textContent = "Enviando...";
  try {
    const data = Object.fromEntries(new FormData(form));
    await api(path, { method: "POST", body: data });
    location.href = next;
  } catch (error) {
    toast(error.message, "error");
    button.disabled = false;
    button.textContent = label;
  }
}

loginForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submit(loginForm, "/api/auth/login", "Entrar no Kerno");
});

registerForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submit(registerForm, "/api/auth/register", "Criar minha conta");
});

api("/api/auth/me")
  .then(() => {
    location.href = next;
  })
  .catch(() => {});
