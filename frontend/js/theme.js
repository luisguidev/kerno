// Aplicado no <head> antes do CSS para evitar flash de tema claro.
(function () {
  try {
    var saved = localStorage.getItem("kerno-theme");
    var theme = saved || (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    document.documentElement.dataset.theme = theme;
  } catch (error) {
    document.documentElement.dataset.theme = "light";
  }
})();
