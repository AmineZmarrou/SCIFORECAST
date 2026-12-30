// Exécuté avant le montage de React pour éviter tout flash clair/sombre.
// Fichier externe (et non script en ligne) pour respecter Content-Security-Policy: default-src 'self'.
(function () {
  try {
    var key = "sciforecast-theme";
    var saved = localStorage.getItem(key);
    var prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    var isDark = saved === "dark" || (saved !== "light" && prefersDark);
    document.documentElement.classList.toggle("dark", isDark);
    document.documentElement.style.colorScheme = isDark ? "dark" : "light";
  } catch (e) {
    // localStorage indisponible : on garde le thème clair par défaut.
  }
})();
