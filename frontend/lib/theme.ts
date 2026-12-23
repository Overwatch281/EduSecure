export const THEME_COOKIE = "edusecure_theme";
export type Theme = "auto" | "light" | "dark";

export function parseTheme(value: string | undefined): Theme {
  return value === "light" || value === "dark" ? value : "auto";
}
