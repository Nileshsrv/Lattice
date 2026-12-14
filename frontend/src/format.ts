/** Round a value to its uncertainty (2 significant figures of sigma), and show
 *  integers as integers, so the display never claims precision it does not have. */
export function formatMeasurement(value: unknown, sigma: unknown): string {
  const v = Number(value);
  if (!Number.isFinite(v)) return String(value);
  const s = sigma == null ? NaN : Number(sigma);
  if (Number.isFinite(s) && s > 0) {
    const decimals = Math.max(0, 1 - Math.floor(Math.log10(s)));
    if (decimals <= 15 && Math.abs(v) < 1e15 && Math.abs(v) >= 1e-4) {
      return `${v.toFixed(decimals)} ± ${s.toFixed(decimals)}`;
    }
    return `${v.toPrecision(Math.max(2, Math.ceil(Math.log10(Math.abs(v) / s)) + 2))} ± ${s.toPrecision(2)}`;
  }
  if (Number.isInteger(v) && Math.abs(v) < 1e15) return v.toFixed(0);
  return v.toPrecision(8);
}
