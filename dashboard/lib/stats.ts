/** Wilson score interval for k successes out of n (two-sided, 95% by default). */
export function wilson(k: number, n: number, z = 1.959963984540054): [number, number] {
  if (n === 0) return [0, 1];
  const p = k / n;
  const d = 1 + (z * z) / n;
  const c = (p + (z * z) / (2 * n)) / d;
  const h = (z * Math.sqrt((p * (1 - p) + (z * z) / (4 * n)) / n)) / d;
  return [Math.max(0, c - h), Math.min(1, c + h)];
}

export const pct = (x: number, digits = 0) => `${(x * 100).toFixed(digits)}%`;

/** Format a p-value the way a paper would: 0.0078, 6.1 × 10⁻⁵. */
export function pval(p: number | null | undefined): string {
  if (p == null) return "–";
  if (p >= 0.001) return p.toFixed(p >= 0.01 ? 3 : 4);
  const e = Math.floor(Math.log10(p));
  const m = p / 10 ** e;
  const sup = String(e)
    .split("")
    .map((ch) => ({ "-": "⁻", 0: "⁰", 1: "¹", 2: "²", 3: "³", 4: "⁴", 5: "⁵", 6: "⁶", 7: "⁷", 8: "⁸", 9: "⁹" })[ch as "0"] ?? ch)
    .join("");
  return `${m.toFixed(1)} × 10${sup}`;
}

export function cmpVer(a: string, b: string) {
  const x = a.split(".").map(Number);
  const y = b.split(".").map(Number);
  for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) - (y[i] || 0);
  return 0;
}

export const fmt = (n: number) => n.toLocaleString("en-US");
