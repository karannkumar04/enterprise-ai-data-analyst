import { useEffect, useState } from 'react'
import { LuBookmark } from 'react-icons/lu'
import { post } from '../api'
import { BreakdownChart, DistributionChart, TrendChart } from '../components/charts'
import FilterBar from '../components/FilterBar'
import { Button, Card, CardHead, cx, Field, Loading, NeedsDataset, Note, PageHead, Select } from '../components/ui'
import { num, signed } from '../format'
import { message, useApp } from '../state'
import type { Choices, Comparison, Overview } from '../types'
import { useLoad } from '../useLoad'

export const AGGS: [string, string][] = [['sum', 'Total'], ['mean', 'Average'], ['median', 'Median'], ['min', 'Lowest'], ['max', 'Highest'], ['count', 'Number of rows']]

function Compare({ choices }: { choices: Choices }) {
  const { detail, filters } = useApp()
  const columns = detail!.profile.columns.filter((c) => c.type === 'category' || c.type === 'boolean')
  const [column, setColumn] = useState(choices.group_by && columns.some((c) => c.name === choices.group_by) ? choices.group_by : columns[0].name)
  const values = columns.find((c) => c.name === column)?.top_values?.map((v) => v.value) ?? []
  const [pair, setPair] = useState<[string, string]>([values[0] ?? '', values[1] ?? ''])
  const pick = (name: string) => { const v = columns.find((c) => c.name === name)?.top_values ?? []; setColumn(name); setPair([v[0]?.value ?? '', v[1]?.value ?? '']) }
  const body = { version_id: detail!.id, filters, metric: choices.metric, agg: choices.agg, column, a: pair[0], b: pair[1] }
  const ready = !!pair[0] && !!pair[1] && pair[0] !== pair[1]
  const { data, error } = useLoad(ready ? () => post<Comparison>('/analytics/compare', body) : null, JSON.stringify(body))
  return (
    <Card><CardHead title="Compare two groups" />
      <div className="grid gap-3 px-5 sm:grid-cols-3"><Field label="Column"><Select value={column} onChange={pick} options={columns.map((c) => c.name)} /></Field><Field label="First"><Select value={pair[0]} onChange={(v) => setPair([v, pair[1]])} options={values} /></Field><Field label="Second"><Select value={pair[1]} onChange={(v) => setPair([pair[0], v])} options={values} /></Field></div>
      <div className="p-5">{!ready ? <p className="text-ink-2">Choose two different values to compare.</p> : error ? <Note tone="warn">{error}</Note> : data && (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">{data.sides.map((s) => <div key={s.group} className="min-w-0"><p className="truncate text-[13px] text-ink-2">{s.group}</p><p className="text-xl font-semibold tabular-nums">{num(s.value)}</p><p className="text-[13px] text-ink-3">{num(s.rows)} rows</p></div>)}
          <div><p className="text-[13px] text-ink-2">Difference</p><p className="text-xl font-semibold tabular-nums">{signed(data.percent_difference, '%')}</p><p className="text-[13px] text-ink-3 tabular-nums">{num(data.difference)}</p></div></div>)}</div>
    </Card>
  )
}

function Content() {
  const { detail, filters, saved, clearSaved, notify } = useApp()
  const [choices, setChoices] = useState<Partial<Choices>>(saved ?? {})
  const [saving, setSaving] = useState(false)
  useEffect(() => { if (saved) { setChoices(saved); clearSaved() } }, [saved, clearSaved])
  const body = { version_id: detail!.id, filters, ...choices }
  const { data, error, loading } = useLoad(() => post<Overview>('/analytics/overview', body), JSON.stringify(body))
  const columns = detail!.profile.columns
  const names = (...types: string[]) => columns.filter((c) => types.includes(c.type)).map((c) => c.name)
  const now = data?.choices
  const set = (next: Partial<Choices>) => setChoices({ ...choices, ...next })
  const save = async () => { setSaving(true); try { await post('/analytics/overview', { ...body, save: true }); notify('Analysis saved to History') } catch (e) { notify(message(e), true) } finally { setSaving(false) } }
  const numbers = names('number'), groups = names('category', 'boolean'), dates = names('date')
  const filled = now?.metric ? detail!.estimates[now.metric] : 0
  return (
    <>
      <FilterBar matching={data} />
      {error ? <div className="space-y-3"><Note tone="bad">{error}</Note><Button onClick={() => setChoices({})}>Reset choices</Button></div> : !data || !now ? <Loading label="Calculating" /> : (
        <div className={cx('space-y-4 transition-opacity', loading && 'opacity-60')}>
          <div className="grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-3">{data.kpis.map((k) => <Card key={k.label} className="p-4"><p className="truncate text-[13px] text-ink-2" title={k.label}>{k.label}</p><p className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">{num(k.value, k.unit)}</p>{!!k.rows_without_value && <p className="text-xs text-ink-3">{num(k.rows_without_value)} rows without a value</p>}</Card>)}</div>
          <Card className="flex flex-wrap items-end gap-3 p-4">
            <Field label="Calculate" className="w-40"><Select value={now.agg} onChange={(agg) => set({ agg, metric: agg === 'count' ? null : (now.metric ?? numbers[0]) })} options={numbers.length ? AGGS : [['count', 'Number of rows']]} /></Field>
            {now.agg !== 'count' && <Field label="Of" className="w-44"><Select value={now.metric ?? ''} onChange={(metric) => set({ metric, agg: now.agg })} options={numbers} /></Field>}
            {groups.length > 0 && <Field label="Grouped by" className="w-44"><Select value={now.group_by ?? ''} onChange={(group_by) => set({ group_by, split_by: choices.split_by === group_by ? null : choices.split_by })} options={[...(now.group_by && !groups.includes(now.group_by) ? [now.group_by] : []), ...groups]} /></Field>}
            {groups.length > 1 && <Field label="Split by" className="w-44"><Select value={now.split_by ?? ''} onChange={(v) => set({ split_by: v || null })} options={[['', 'No split'], ...groups.filter((g) => g !== now.group_by).map((g): [string, string] => [g, g])]} /></Field>}
            {dates.length > 1 && <Field label="Date" className="w-44"><Select value={now.date_column ?? ''} onChange={(date_column) => set({ date_column })} options={dates} /></Field>}
            {dates.length > 0 && <Field label="Period" className="w-36"><Select value={choices.grain ?? ''} onChange={(v) => set({ grain: v || null })} options={[['', 'Automatic'], ['day', 'Day'], ['week', 'Week'], ['month', 'Month'], ['quarter', 'Quarter'], ['year', 'Year']]} /></Field>}
            <Button className="ml-auto" busy={saving} onClick={() => void save()}><LuBookmark aria-hidden />Save analysis</Button>
          </Card>
          {!!filled && <Note tone="warn">{num(filled)} {now.metric} values in this version were filled with estimates during cleaning. They are included in these figures.</Note>}
          <div className="grid gap-4 xl:grid-cols-2">{data.trend && <TrendChart data={data.trend} />}{data.breakdown && <BreakdownChart data={data.breakdown} />}{data.distribution && <DistributionChart data={data.distribution} />}{groups.length > 0 && <Compare key={detail!.id} choices={now} />}</div>
        </div>
      )}
    </>
  )
}
export default function Analytics() {
  const { version } = useApp()
  return <><PageHead title="Analytics" /><NeedsDataset><Content key={version?.id} /></NeedsDataset></>
}
