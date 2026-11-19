import { api } from "./api.js";
import { toast } from "./ui.js";

const params = new URLSearchParams(location.search);
const next = params.get("next") || "index.html";
const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const tabs = document.querySelectorAll(".auth-tabs button");

function activate(mode) {
  tabs.forEach((tab) => tab.classList.toggle("active", tab.dataset.mode === mode));
  loginForm.classList.toggle("hidden", mode !== "login");
  registerForm.classList.toggle("hidden", mode !== "register");
}

tabs.forEach((tab) => tab.addEventListener("click", () => activate(tab.dataset.mode)));

async function submit(form, path) {
  const data = Object.fromEntries(new FormData(form));
  try {
    await api(path, { method: "POST", body: data });
    location.href = /^https?:\/\//i.test(next) ? "index.html" : next;
  } catch (error) {
    toast(error.message, "error");
  }
}

loginForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submit(loginForm, "/api/auth/login");
});

registerForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submit(registerForm, "/api/auth/register");
});

api("/api/auth/me")
  .then(() => {
    location.href = next;
  })
  .catch(() => {});
