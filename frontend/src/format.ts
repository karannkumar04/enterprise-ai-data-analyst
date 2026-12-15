export function num(value: number | null | undefined, unit?: string | null): string {
  if (value === null || value === undefined) return '–'
  const digits = Number.isInteger(value) || Math.abs(value) >= 10000 ? 0 : 2
  return (value < 0 ? '−' : '') + (unit ?? '') + Math.abs(value).toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits })
}
export function compact(value: number): string {
  return Math.abs(value) < 10000 ? value.toLocaleString('en-US', { maximumFractionDigits: 2 }) : value.toLocaleString('en-US', { notation: 'compact', maximumFractionDigits: 1 })
}
export const signed = (v: number | null, suffix = '') => (v === null ? '–' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: 1 })}${suffix}`)
export const bytes = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`)
export const when = (iso: string) => new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
export const plural = (n: number, one: string, many = `${one}s`) => `${num(n)} ${n === 1 ? one : many}`
export const versionName = (v: { kind: string; version_no: number }) => (v.kind === 'raw' ? 'Raw data' : `Cleaned v${v.version_no}`)
