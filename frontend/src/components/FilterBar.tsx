import { useState } from 'react'
import { LuCalendar, LuChevronDown, LuPlus, LuX } from 'react-icons/lu'
import { NO_FILTERS, useApp } from '../state'
import type { Column, Condition } from '../types'
import { Button, Card, inputClass, merge, Select } from './ui'

const WORDS: Record<string, string> = { equals: 'is', not_equals: 'is not', contains: 'contains', not_contains: "doesn't contain", starts_with: 'starts with', in: 'is one of', not_in: 'is not one of', greater_than: 'is more than', at_least: 'is at least', less_than: 'is less than', at_most: 'is at most', between: 'is between', is_empty: 'is empty', is_not_empty: 'is filled in' }
const opsFor = (c?: Column) => (c?.type === 'number' || c?.type === 'date' ? ['equals', 'not_equals', 'at_least', 'at_most', 'greater_than', 'less_than', 'is_empty', 'is_not_empty'] : ['contains', 'not_contains', 'equals', 'not_equals', 'starts_with', 'is_empty', 'is_not_empty'])
const day = (v: unknown) => (v ? String(v).slice(0, 10) : '')
const isQuick = (c: Condition, dates: string[], groups: string[]) => (dates.includes(c.column) && (c.op === 'between')) || (groups.includes(c.column) && c.op === 'in')

function DateRange({ column, condition, onChange }: { column: Column; condition?: Condition; onChange: (c: Condition | null) => void }) {
  const [low, high] = [day(column.min), day(column.max)]
  const [from, to] = Array.isArray(condition?.value) ? condition.value.map(String) : ['', '']
  const set = (a: string, b: string) => onChange(a || b ? { column: column.name, op: 'between', value: [a || low, b || high] } : null)
  const back = (days: number) => { const d = new Date(`${high}T00:00:00Z`); d.setUTCDate(d.getUTCDate() - days + 1); return d.toISOString().slice(0, 10) }
  return (
    <fieldset className="flex flex-wrap items-center gap-1.5">
      <legend className="mb-1 flex items-center gap-1.5 text-[13px] font-medium text-ink-2"><LuCalendar aria-hidden />{column.name}</legend>
      <input type="date" aria-label={`${column.name} from`} className={merge(inputClass, 'w-36')} value={from} min={low} max={to || high} onChange={(e) => set(e.target.value, to)} />
      <span className="text-ink-3">to</span>
      <input type="date" aria-label={`${column.name} to`} className={merge(inputClass, 'w-36')} value={to} min={from || low} max={high} onChange={(e) => set(from, e.target.value)} />
      <Select label="Quick range" className="w-36" value="" onChange={(v) => v && (v === 'all' ? onChange(null) : set(back(Number(v)), high))} options={[['', 'Quick range'], ['30', 'Last 30 days'], ['90', 'Last 90 days'], ['365', 'Last 365 days'], ['all', 'All dates']]} />
    </fieldset>
  )
}

function Choose({ column, condition, onChange }: { column: Column; condition?: Condition; onChange: (c: Condition | null) => void }) {
  const chosen = Array.isArray(condition?.value) ? condition.value.map(String) : []
  const toggle = (v: string) => { const next = chosen.includes(v) ? chosen.filter((x) => x !== v) : [...chosen, v]; onChange(next.length ? { column: column.name, op: 'in', value: next } : null) }
  return (
    <div className="min-w-0">
      <p className="mb-1 text-[13px] font-medium text-ink-2">{column.name}</p>
      <details className="group relative" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false }}>
        <summary className={merge(inputClass, 'flex w-44 list-none items-center justify-between gap-2')}><span className="truncate">{!chosen.length ? 'All' : chosen.length === 1 ? chosen[0] : `${chosen.length} selected`}</span><LuChevronDown className="shrink-0 transition group-open:rotate-180" aria-hidden /></summary>
        <div tabIndex={-1} className="absolute z-20 mt-1 max-h-64 w-60 overflow-auto rounded-xl border border-line bg-surface p-1.5 shadow-xl">
          {column.top_values?.map((t) => <label key={t.value} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-sunken"><input type="checkbox" checked={chosen.includes(t.value)} onChange={() => toggle(t.value)} /><span className="truncate">{t.value}</span><span className="ml-auto text-ink-3 tabular-nums">{t.count}</span></label>)}
        </div>
      </details>
    </div>
  )
}

export default function FilterBar({ matching }: { matching?: { rows_matching: number; rows_in_dataset: number } | null }) {
  const { detail, filters, setFilters } = useApp()
  const columns = detail?.profile.columns ?? []
  const [draft, setDraft] = useState<{ column: string; op: string; value: string } | null>(null)
  const dates = columns.filter((c) => c.type === 'date').slice(0, 1)
  const groups = columns.filter((c) => c.type === 'category').sort((a, b) => Number(b.role === 'department') - Number(a.role === 'department')).slice(0, 4)
  const names: [string[], string[]] = [dates.map((c) => c.name), groups.map((c) => c.name)]
  // Quick controls always narrow the result, so they only make sense when every condition must match.
  const any = filters.match === 'any'
  const find = (column: string, op: string) => filters.conditions.find((c) => c.column === column && c.op === op)
  const replace = (column: string, op: string) => (next: Condition | null) => setFilters({ ...filters, conditions: [...filters.conditions.filter((c) => !(c.column === column && c.op === op)), ...(next ? [next] : [])] })
  const chips = filters.conditions.map((c, i) => ({ c, i })).filter(({ c }) => any || !isQuick(c, ...names))
  const draftColumn = columns.find((c) => c.name === draft?.column)
  const needsValue = draft && !draft.op.startsWith('is_')
  const add = () => {
    if (!draft || (needsValue && !draft.value.trim())) return
    setFilters({ ...filters, conditions: [...filters.conditions, { column: draft.column, op: draft.op, ...(needsValue ? { value: draft.value.trim() } : {}) }] })
    setDraft(null)
  }
  return (
    <Card className="mb-4 p-4">
      <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
        {!any && dates.map((c) => <DateRange key={c.name} column={c} condition={find(c.name, 'between')} onChange={replace(c.name, 'between')} />)}
        {!any && groups.map((c) => <Choose key={c.name} column={c} condition={find(c.name, 'in')} onChange={replace(c.name, 'in')} />)}
        <Button onClick={() => { const first = columns.find((c) => c.type === 'number') ?? columns[0]; setDraft({ column: first.name, op: opsFor(first)[0], value: '' }) }}><LuPlus aria-hidden />Condition</Button>
        {filters.conditions.length > 0 && <Button kind="quiet" onClick={() => setFilters(NO_FILTERS)}>Clear filters</Button>}
        {matching && <p className="ml-auto self-center text-[13px] text-ink-2 tabular-nums">{matching.rows_matching.toLocaleString('en-US')} of {matching.rows_in_dataset.toLocaleString('en-US')} rows</p>}
      </div>
      {(chips.length > 0 || any) && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {filters.conditions.length > 1 && <Select label="How conditions combine" className="h-8 w-auto" value={filters.match} onChange={(v) => setFilters({ ...filters, match: v as 'all' | 'any' })} options={[['all', 'Match all conditions'], ['any', 'Match any condition']]} />}
          {chips.map(({ c, i }) => <span key={i} className="inline-flex items-center gap-1 rounded-lg bg-brand-soft py-1 pr-1 pl-2.5 text-[13px]">{c.column} {WORDS[c.op]} {Array.isArray(c.value) ? c.value.join(c.op === 'between' ? ' and ' : ', ') : c.value}<button type="button" aria-label={`Remove condition on ${c.column}`} className="rounded p-1 hover:bg-surface" onClick={() => setFilters({ ...filters, match: filters.conditions.length <= 2 ? 'all' : filters.match, conditions: filters.conditions.filter((_, j) => j !== i) })}><LuX aria-hidden /></button></span>)}
        </div>
      )}
      {draft && (
        <form className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3" onSubmit={(e) => { e.preventDefault(); add() }}>
          <Select label="Column" className="w-48" value={draft.column} onChange={(v) => setDraft({ column: v, op: opsFor(columns.find((c) => c.name === v))[0], value: '' })} options={columns.map((c) => c.name)} />
          <Select label="Condition" className="w-44" value={draft.op} onChange={(v) => setDraft({ ...draft, op: v })} options={opsFor(draftColumn).map((o) => [o, WORDS[o]] as [string, string])} />
          {needsValue && <input autoFocus aria-label="Value" className={merge(inputClass, 'w-44')} type={draftColumn?.type === 'date' ? 'date' : 'text'} inputMode={draftColumn?.type === 'number' ? 'decimal' : undefined} value={draft.value} onChange={(e) => setDraft({ ...draft, value: e.target.value })} placeholder="Value" />}
          <Button kind="primary" type="submit" disabled={!!needsValue && !draft.value.trim()}>Add condition</Button><Button kind="quiet" onClick={() => setDraft(null)}>Cancel</Button>
        </form>
      )}
    </Card>
  )
}
