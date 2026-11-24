// Aplicado no <head> antes do CSS para evitar flash de tema claro.
(function () {
  function preferredTheme() {
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  try {
    var saved = localStorage.getItem("kerno-theme");
    document.documentElement.dataset.theme = saved || preferredTheme();
  } catch (error) {
    document.documentElement.dataset.theme = preferredTheme();
  }
})();
