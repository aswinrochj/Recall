import type { Chance, ExamRef, Season } from "./types";

export const SEASON_LABEL: Record<Season, string> = { apr_may: "Apr/May", nov_dec: "Nov/Dec" };
export const SEASON_SHORT: Record<Season, string> = { apr_may: "A/M", nov_dec: "N/D" };

export function examLabel(e: ExamRef): string {
  return `${SEASON_LABEL[e.season]} ${e.year}`;
}

/** Two-digit year + season letter, for tight timelines: "23N". */
export function examTick(e: ExamRef): string {
  return `${String(e.year).slice(2)}${e.season === "apr_may" ? "A" : "N"}`;
}

export function pct(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export const CHANCE_LABEL: Record<Chance, string> = {
  high: "High chance",
  medium: "Medium chance",
  low: "Low chance",
};

const ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"];
export function roman(n: number | null | undefined): string {
  return n ? (ROMAN[n] ?? String(n)) : "?";
}

/** Same cut-offs as the API (api/app/ml/predict.py): High >= 65%, Medium 40–64%, Low < 40%. */
export function chanceOf(p: number): Chance {
  return p >= 0.65 ? "high" : p >= 0.4 ? "medium" : "low";
}
