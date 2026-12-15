import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { LuCheck, LuCircleAlert, LuInfo, LuLoaderCircle, LuTriangleAlert } from 'react-icons/lu'
import { useApp } from '../state'

export const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(' ')
/** Add classes to a base, letting the added size and wrapping classes replace the base ones. */
export function merge(base: string, extra = ''): string {
  const added = extra.split(/\s+/)
  return [...base.split(' ').filter((c) => !['h-', 'w-', 'px-', 'whitespace-'].some((k) => c.startsWith(k) && added.some((e) => e.startsWith(k)))), extra].join(' ')
}
export const inputClass = 'h-9 w-full min-w-0 rounded-lg border border-line-strong bg-surface px-3 text-sm text-ink placeholder:text-ink-3'

export function Button({ kind = 'plain', busy, className, children, disabled, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: 'primary' | 'plain' | 'quiet'; busy?: boolean }) {
  const style = {
    primary: 'bg-brand text-white hover:brightness-110',
    plain: 'border border-line-strong bg-surface text-ink hover:bg-sunken',
    quiet: 'text-ink-2 hover:bg-sunken hover:text-ink',
  }[kind]
  return (
    <button type="button" disabled={disabled || busy} className={merge(`inline-flex h-9 items-center justify-center gap-2 rounded-lg px-3.5 text-sm font-medium whitespace-nowrap transition disabled:cursor-not-allowed disabled:opacity-50 ${style}`, className)} {...rest}>
      {busy && <LuLoaderCircle className="animate-spin" aria-hidden />}{children}
    </button>
  )
}

export const Card = ({ className, children }: { className?: string; children: ReactNode }) => <section className={cx('min-w-0 rounded-2xl border border-line bg-surface', className)}>{children}</section>

export function CardHead({ title, note, children }: { title: string; note?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-5 pt-4 pb-3">
      <div className="min-w-0 flex-1"><h2 className="font-semibold">{title}</h2>{note && <p className="mt-0.5 text-[13px] text-ink-2">{note}</p>}</div>
      {children}
    </div>
  )
}

export function PageHead({ title, note, children }: { title: string; note?: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0"><h1 className="text-2xl font-semibold tracking-tight">{title}</h1>{note && <p className="mt-1 max-w-2xl text-ink-2">{note}</p>}</div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </div>
  )
}

const TONES = { good: 'bg-good-soft text-good', warn: 'bg-warn-soft text-warn', bad: 'bg-bad-soft text-bad', brand: 'bg-brand-soft text-brand-strong', violet: 'bg-violet-soft text-violet', plain: 'bg-sunken text-ink-2' }
export type Tone = keyof typeof TONES
export const Badge = ({ tone = 'plain', children }: { tone?: Tone; children: ReactNode }) => <span className={cx('inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium whitespace-nowrap', TONES[tone])}>{children}</span>
export const scoreTone = (score: number): Tone => (score >= 95 ? 'good' : score >= 80 ? 'warn' : 'bad')
export const Score = ({ value }: { value: number }) => <Badge tone={scoreTone(value)}>{value.toFixed(1)}</Badge>

export function Note({ tone = 'brand', children }: { tone?: 'brand' | 'warn' | 'bad' | 'good'; children: ReactNode }) {
  const Icon = { brand: LuInfo, warn: LuTriangleAlert, bad: LuCircleAlert, good: LuCheck }[tone]
  return <div role={tone === 'bad' ? 'alert' : undefined} className={cx('flex items-start gap-2.5 rounded-xl px-4 py-3 text-sm', TONES[tone])}><Icon className="mt-0.5 size-4 shrink-0" aria-hidden /><div className="min-w-0 text-ink">{children}</div></div>
}

export function Loading({ label = 'Loading', className }: { label?: string; className?: string }) {
  return <div role="status" className={cx('flex items-center justify-center gap-2 py-14 text-ink-2', className)}><LuLoaderCircle className="size-5 animate-spin" aria-hidden />{label}</div>
}

export const Empty = ({ title, children }: { title: string; children?: ReactNode }) => <div className="px-6 py-12 text-center"><p className="font-medium">{title}</p>{children && <div className="mx-auto mt-1 max-w-md text-ink-2">{children}</div>}</div>

export const Field = ({ label, children, className }: { label: string; children: ReactNode; className?: string }) => <label className={cx('block min-w-0', className)}><span className="mb-1 block text-[13px] font-medium text-ink-2">{label}</span>{children}</label>

export function Select({ value, onChange, options, label, className }: { value: string; onChange: (v: string) => void; options: (string | [string, string])[]; label?: string; className?: string }) {
  return <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} className={merge(inputClass, className)}>{options.map((o) => { const [v, text] = Array.isArray(o) ? o : [o, o]; return <option key={v} value={v}>{text}</option> })}</select>
}

export function Tabs({ value, onChange, items }: { value: string; onChange: (v: string) => void; items: [string, string][] }) {
  return <div className="flex w-fit max-w-full flex-wrap gap-1 rounded-xl bg-sunken p-1">{items.map(([id, text]) => <button key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id)} className={cx('rounded-lg px-3 py-1.5 text-sm font-medium transition', value === id ? 'bg-surface text-ink shadow-sm' : 'text-ink-2 hover:text-ink')}>{text}</button>)}</div>
}

/** Shown on every page that works on a dataset, until one is ready. */
export function NeedsDataset({ children }: { children: ReactNode }) {
  const { datasets, loadError, detail, detailError, go, refresh } = useApp()
  if (loadError) return <Card className="p-5"><Note tone="bad"><p>{loadError}</p><Button className="mt-3" onClick={() => void refresh()}>Try again</Button></Note></Card>
  if (!datasets) return <Loading />
  if (!datasets.length) return <Card><Empty title="No datasets yet">Upload a CSV or Excel file to start.<div className="mt-4"><Button kind="primary" onClick={() => go('datasets')}>Upload a dataset</Button></div></Empty></Card>
  if (detailError) return <Note tone="bad">{detailError}</Note>
  return detail ? <>{children}</> : <Loading label="Opening dataset" />
}
