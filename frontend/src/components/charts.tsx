import { useState, type ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, LabelList, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { LuChartColumn, LuTable } from 'react-icons/lu'
import { compact, num } from '../format'
import type { Breakdown, Distribution, Trend } from '../types'
import { Button, Card, CardHead, Empty } from './ui'

const SERIES = [1, 2, 3, 4, 5].map((i) => `var(--series-${i})`)
const tick = { fill: 'var(--ink-3)', fontSize: 12 }
const clip = (s: string, n = 16) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)

type Entry = { name?: unknown; value?: unknown; color?: string }
function Tip(props: object) {
  const { active, payload, label } = props as { active?: boolean; payload?: Entry[]; label?: unknown }
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-line bg-surface px-3 py-2 text-[13px] shadow-lg">
      <p className="mb-1 font-medium">{String(label ?? '')}</p>
      {payload.map((p, i) => <p key={i} className="flex items-center gap-2 text-ink-2"><span className="size-2 rounded-full" style={{ background: p.color }} />{String(p.name)}<span className="ml-auto pl-3 font-medium text-ink tabular-nums">{num(p.value as number)}</span></p>)}
    </div>
  )
}

export function SimpleTable({ head, rows }: { head: string[]; rows: (string | number | null)[][] }) {
  return (
    <div className="max-h-80 overflow-auto px-5 pb-4">
      <table className="w-full text-sm"><thead className="sticky top-0 bg-surface"><tr>{head.map((h, i) => <th key={h} scope="col" className={`border-b border-line py-2 pr-4 font-medium text-ink-2 ${i ? 'text-right' : 'text-left'}`}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i} className="border-b border-line last:border-0">{r.map((c, j) => <td key={j} className={`py-1.5 pr-4 ${j ? 'text-right tabular-nums' : ''}`}>{typeof c === 'string' ? c : num(c)}</td>)}</tr>)}</tbody></table>
    </div>
  )
}

/** A chart card with a table view of the same numbers. */
function ChartCard({ title, note, table, children, footer }: { title: string; note?: ReactNode; table: { head: string[]; rows: (string | number | null)[][] }; children: ReactNode; footer?: ReactNode }) {
  const [asTable, setAsTable] = useState(false)
  return (
    <Card>
      <CardHead title={title} note={note}>{table.rows.length > 0 && <Button kind="quiet" className="-mr-2 h-8 px-2.5" onClick={() => setAsTable(!asTable)}>{asTable ? <LuChartColumn aria-hidden /> : <LuTable aria-hidden />}{asTable ? 'Chart' : 'Table'}</Button>}</CardHead>
      {!table.rows.length ? <Empty title="Nothing to show for this selection" /> : asTable ? <SimpleTable {...table} /> : <div className="px-3 pb-3">{children}</div>}
      {footer && <p className="border-t border-line px-5 py-3 text-[13px] text-ink-2">{footer}</p>}
    </Card>
  )
}

const skipped = (n: number, what: string) => (n ? `${num(n)} rows left out because ${what} is missing or unreadable.` : '')

export function TrendChart({ data }: { data: Trend }) {
  const c = data.change
  const footer = [...data.notes, skipped(data.rows_without_value, 'the value'), skipped(data.rows_without_date, 'the date')].filter(Boolean).join(' ')
  return (
    <ChartCard title={`${data.measure} by ${data.grain}`} note={c ? `${c.to_period}: ${num(c.to_value)}, ${c.percent === null ? 'compared with' : `${c.percent >= 0 ? 'up' : 'down'} ${Math.abs(c.percent).toFixed(1)}% from`} ${num(c.from_value)} in ${c.from_period}` : undefined}
      table={{ head: ['Period', data.measure], rows: data.points.map((p) => [p.period, p.value]) }} footer={footer}>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data.points} margin={{ top: 10, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis dataKey="period" tick={tick} tickLine={false} axisLine={{ stroke: 'var(--line-strong)' }} minTickGap={28} />
          <YAxis tick={tick} tickLine={false} axisLine={false} width={56} tickFormatter={(v: number) => compact(v)} />
          <Tooltip content={<Tip />} cursor={{ stroke: 'var(--line-strong)' }} />
          <Line type="linear" dataKey="value" name={data.measure} stroke={SERIES[0]} strokeWidth={2} dot={data.points.length <= 2 || data.points.some((p) => p.value === null) ? { r: 3, fill: SERIES[0] } : false} activeDot={{ r: 5, stroke: 'var(--surface)', strokeWidth: 2 }} animationDuration={500} />
        </LineChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

export function BreakdownChart({ data }: { data: Breakdown }) {
  const footer = [data.groups_not_shown ? `${num(data.groups_not_shown)} more groups aren't shown.` : '', skipped(data.rows_without_value, 'the value')].filter(Boolean).join(' ')
  const split = data.series?.length ? data.series : null
  const title = `${data.measure} by ${data.group_by}${split ? ` and ${data.split_by}` : ''}`
  if (split) {
    const rows = (data.split_rows ?? []).slice(0, 8)
    return (
      <ChartCard title={title} table={{ head: [data.group_by, ...split], rows: (data.split_rows ?? []).map((r) => [String(r.group), ...split.map((s) => (r[s] ?? null) as number | null)]) }}
        footer={[footer, (data.split_rows?.length ?? 0) > 8 ? 'The chart shows the first 8 groups. The table has the rest.' : ''].filter(Boolean).join(' ')}>
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={rows} margin={{ top: 10, right: 12, bottom: 0, left: 0 }} barGap={2} barCategoryGap="22%">
            <CartesianGrid vertical={false} stroke="var(--line)" />
            <XAxis dataKey="group" tick={tick} tickLine={false} axisLine={{ stroke: 'var(--line-strong)' }} tickFormatter={(v: string) => clip(String(v), 12)} />
            <YAxis tick={tick} tickLine={false} axisLine={false} width={56} tickFormatter={(v: number) => compact(v)} />
            <Tooltip content={<Tip />} cursor={{ fill: 'var(--sunken)' }} />
            <Legend iconType="circle" iconSize={8} formatter={(v: unknown) => <span className="text-[13px] text-ink-2">{String(v)}</span>} />
            {split.map((s, i) => <Bar key={s} dataKey={(r: Record<string, number | null>) => r[s] ?? null} name={s} fill={SERIES[i]} radius={[4, 4, 0, 0]} maxBarSize={22} animationDuration={500} />)}
          </BarChart>
        </ResponsiveContainer>
      </ChartCard>
    )
  }
  return (
    <ChartCard title={title} table={{ head: [data.group_by, data.measure, 'Rows', 'Share %'], rows: data.rows.map((r) => [r.group, r.value, r.rows, r.share_percent ?? null]) }} footer={footer}>
      <ResponsiveContainer width="100%" height={Math.max(160, data.rows.length * 34 + 16)}>
        <BarChart data={data.rows} layout="vertical" margin={{ top: 4, right: 64, bottom: 4, left: 8 }}>
          <XAxis type="number" hide />
          <YAxis type="category" dataKey="group" tick={{ ...tick, fill: 'var(--ink)' }} tickLine={false} axisLine={false} width={116} interval={0} tickFormatter={(v: string) => clip(String(v))} />
          <Tooltip content={<Tip />} cursor={{ fill: 'var(--sunken)' }} />
          <Bar dataKey="value" name={data.measure} fill={SERIES[0]} radius={[0, 4, 4, 0]} maxBarSize={20} animationDuration={500}>
            <LabelList dataKey="value" position="right" fill="var(--ink)" fontSize={12} formatter={(v: unknown) => (typeof v === 'number' ? compact(v) : '')} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

export function DistributionChart({ data }: { data: Distribution }) {
  const rows = data.bins.map((b) => ({ range: `${compact(b.from)} to ${compact(b.to)}`, count: b.count }))
  const s = data.stats
  return (
    <ChartCard title={`Spread of ${data.measure}`} note={s ? `Half of the values are between ${num(s.p25)} and ${num(s.p75)}. The middle value is ${num(s.median)}.` : undefined} table={{ head: ['Range', 'Rows'], rows: rows.map((r) => [r.range, r.count]) }} footer={skipped(data.rows_without_value, 'the value')}>
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={rows} margin={{ top: 10, right: 12, bottom: 0, left: 0 }} barCategoryGap={2}>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis dataKey="range" tick={tick} tickLine={false} axisLine={{ stroke: 'var(--line-strong)' }} tickFormatter={(v: string) => String(v).split(' to ')[0]} />
          <YAxis tick={tick} tickLine={false} axisLine={false} width={48} allowDecimals={false} tickFormatter={(v: number) => compact(v)} />
          <Tooltip content={<Tip />} cursor={{ fill: 'var(--sunken)' }} />
          <Bar dataKey="count" name="Rows" fill="var(--series-3)" radius={[4, 4, 0, 0]} animationDuration={500} />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}
