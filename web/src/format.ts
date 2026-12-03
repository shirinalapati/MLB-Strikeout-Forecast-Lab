// Number formatting used everywhere, so the same value prints the same way on every screen.
// Negative numbers use the typographic minus (U+2212), matching signed().
const minus = (s: string) => s.replace(/^-/, "\u2212");
export const k1 = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "–" : minus(x.toFixed(1)));
export const k0 = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "–" : minus(Math.round(x).toLocaleString("en-US")));
export const int = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "–" : minus(Math.round(x).toLocaleString("en-US")));
export const pct = (x: number | null | undefined, d = 1) => (x == null || !Number.isFinite(x) ? "–" : `${(100 * x).toFixed(d)}%`);
export const signed = (x: number, d = 1) => `${x > 0 ? "+" : x < 0 ? "−" : "±"}${Math.abs(x).toFixed(d)}`;
export const pval = (p: number) => (p < 0.001 ? "p < 0.001" : `p = ${p.toFixed(3)}`);

export function longDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" });
}

export const ROLE_LABEL: Record<string, string> = { starter: "Starter", reliever: "Reliever", mixed: "Mixed role", opener: "Opener" };

export function roleSourceText(src: string): string {
  if (src.startsWith("T-1")) return "from his appearances in the previous season";
  if (src.startsWith("T-2")) return "from the season before last, because he faced no MLB batters in the previous season";
  return src;
}
