/** The color theme. The colors are in web/themes.css. */
import { api } from "./api.js";
import { lessMotion } from "./motion.svelte.js";
import { keepPage } from "./service-worker.js";

export const THEMES = [
  { id: "", name: "Cubby" },
  { id: "ocean", name: "Ocean" },
  { id: "ember", name: "Ember" },
  { id: "berry", name: "Berry" },
  { id: "dracula", name: "Dracula" },
  { id: "tokyo", name: "Tokyo Night" },
  { id: "catppuccin", name: "Catppuccin" },
  { id: "nord", name: "Nord" },
  { id: "gruvbox", name: "Gruvbox" },
  { id: "black", name: "Black" },
  { id: "light", name: "Light" },
  { id: "sky", name: "Sky" },
];

const root = document.documentElement;
export const theme = $state({ id: root.dataset.theme ?? "" });

export async function changeTheme(id) {
  const old = theme.id;
  if (id === old) return;
  show(id);
  try {
    await api("POST", "/api/theme", { theme: id });
    keepPage(); // the colors are in the page that the browser keeps
  } catch (error) {
    show(old);
    throw error;
  }
}

/** The page fades from the old colors to the new ones. */
function show(id) {
  const change = () => {
    theme.id = id;
    if (id) root.dataset.theme = id;
    else delete root.dataset.theme;
    // For the bars of the browser itself
    const style = getComputedStyle(root);
    const setMeta = (name, value) => (document.querySelector(`meta[name="${name}"]`).content = value);
    setMeta("theme-color", style.getPropertyValue("--bg").trim());
    setMeta("color-scheme", style.colorScheme.includes("light") ? "light" : "dark");
  };
  if (document.startViewTransition && !lessMotion.matches) document.startViewTransition(change);
  else change();
}
