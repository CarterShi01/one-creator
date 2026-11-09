import { reveal, startLanguage } from "./i18n.js";

startLanguage();
reveal();
document.querySelector("[data-year]").textContent = new Date().getFullYear();
