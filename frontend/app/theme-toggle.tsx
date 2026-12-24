"use client";

import { Moon, Sun } from "lucide-react";
import { currentTheme, saveTheme } from "@/lib/theme";

/** One round button that flips light and dark. The stylesheet shows the sun in dark mode and the moon in light mode. */
export function ThemeToggle() {
  return <button className="icon-button theme-toggle" type="button" onClick={() => saveTheme(currentTheme() === "dark" ? "light" : "dark")} aria-label="Switch light or dark mode" title="Switch light or dark mode">
    <Sun className="theme-sun" size={18} />
    <Moon className="theme-moon" size={18} />
  </button>;
}
