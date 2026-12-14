// Applies the saved theme before first paint (external file: CSP forbids inline scripts).
try {
  var saved = localStorage.getItem("lattice-theme");
  if (saved === "light" || saved === "dark") {
    document.documentElement.setAttribute("data-theme", saved);
  }
} catch (e) {}
