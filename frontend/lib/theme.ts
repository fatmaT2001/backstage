export type Theme = "light" | "dark";

const THEME_KEY = "backstage-theme";

/** A colour for each theme, for SVG fills: the page's color-scheme picks one. */
export function tone(light: string, dark: string) {
  return `light-dark(${light}, ${dark})`;
}

/** Runs in <head> before the first paint: the theme saved on this device, else the device's own setting. */
export const THEME_SCRIPT = `try{var theme=localStorage.getItem("${THEME_KEY}");if(theme!=="light"&&theme!=="dark")theme=matchMedia("(prefers-color-scheme: light)").matches?"light":"dark";document.documentElement.dataset.theme=theme}catch(error){}`;

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

/** Shows the theme now and remembers it on this device. */
export function saveTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem(THEME_KEY, theme);
}
