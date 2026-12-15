import { useEffect, useState } from 'react'
import { LuArrowRight, LuShieldAlert } from 'react-icons/lu'
import { get, post } from '../api'
import { CellText, Table, td } from '../components/DataTable'
import { Badge, Button, Card, CardHead, cx, Empty, inputClass, Loading, merge, NeedsDataset, Note, PageHead, Select } from '../components/ui'
import { num, plural, when } from '../format'
import { message, useApp } from '../state'
import type { LogStep, Plan, Suggestion } from '../types'
import { useLoad } from '../useLoad'

const TITLES: Record<string, string> = { blank_placeholders: 'Clear placeholders', trim_spaces: 'Remove extra spaces', unify_spelling: 'Use one spelling', standardize_numbers: 'Use one number format', standardize_dates: 'Use one date format', blank_invalid: 'Clear invalid values', remove_exact_duplicates: 'Remove identical rows', remove_possible_duplicates: 'Remove possible duplicates', drop_missing_rows: 'Remove rows with missing values', fill_missing: 'Fill missing values' }
const SUMMARY: [string, string][] = [['score', 'Quality score'], ['rows', 'Rows'], ['missing_cells', 'Missing cells'], ['invalid_cells', 'Invalid cells'], ['inconsistent_cells', 'Inconsistent cells'], ['exact_duplicates', 'Identical rows'], ['possible_duplicates', 'Possible duplicates']]

function DuplicateGroups({ step, kept, onKeep }: { step: Suggestion; kept: number[]; onKeep: (rows: number[]) => void }) {
  const columns = Object.keys(step.groups?.[0]?.[0]?.values ?? {}).slice(0, 7)
  const last = step.params.keep === 'last'
  return (
    <div className="mt-3 space-y-3">
      {step.groups!.map((group, g) => (
        <div key={g} className="overflow-hidden rounded-xl border border-line"><Table head={['Keep', 'Row', ...columns]}>{group.map((r, i) => {
          const automatic = last ? i === group.length - 1 : i === 0
          return <tr key={r.row}><td className={td}><input type="checkbox" aria-label={`Keep row ${r.row}`} disabled={automatic} checked={automatic || kept.includes(r.row)} onChange={() => onKeep(kept.includes(r.row) ? kept.filter((x) => x !== r.row) : [...kept, r.row])} /></td><td className={cx(td, 'tabular-nums')}>{r.row}</td>{columns.map((c) => <td key={c} className={td}><CellText value={r.values[c]} /></td>)}</tr>
        })}</Table></div>
      ))}
      {step.affected > step.groups!.length && <p className="text-[13px] text-ink-2">Showing {step.groups!.length} groups. The preview lists more of the rows that would be removed.</p>}
    </div>
  )
}

function StepRow({ step, on, toggle, change, numeric, date }: { step: Suggestion; on: boolean; toggle: () => void; change: (params: Record<string, unknown>) => void; numeric: boolean; date: boolean }) {
  const p = step.params
  return (
    <li className="border-t border-line px-5 py-3.5">
      <div className="flex items-start gap-3">
        <input id={step.id} type="checkbox" className="mt-0.5" checked={on} onChange={toggle} />
        <div className="min-w-0 flex-1">
          <label htmlFor={step.id} className="flex flex-wrap items-baseline gap-x-2"><span className="font-medium">{TITLES[step.type]}</span>{step.column && <span className="text-ink-2">{step.column}</span>}<span className="ml-auto text-[13px] text-ink-2 tabular-nums">{plural(step.affected, step.unit.slice(0, -1))}</span></label>
          {(step.label || step.reason) && <p className="text-[13px] text-ink-2">{step.label && `${step.label}. `}{step.reason}</p>}
          {on && step.type === 'fill_missing' && (
            <div className="mt-2 flex flex-wrap gap-2"><Select label={`How to fill ${step.column}`} className="w-52" value={String(p.method)} onChange={(method) => change(method === 'fixed' ? { method, value: '' } : { method })} options={[...(numeric ? [['median', 'Middle value (median)'], ['mean', 'Average']] as [string, string][] : []), ['most_common', 'Most common value'], ['fixed', 'A value I choose']]} />
              {p.method === 'fixed' && <input aria-label={`Value for ${step.column}`} type={date ? 'date' : 'text'} className={merge(inputClass, 'w-44')} placeholder="Value" value={String(p.value ?? '')} onChange={(e) => change({ method: 'fixed', value: e.target.value })} />}</div>
          )}
          {on && step.groups && (<>
            <div className="mt-2 flex items-center gap-2"><span className="text-[13px] text-ink-2">In each group, keep the</span><Select label="Which row to keep" className="h-8 w-28" value={String(p.keep)} onChange={(keep) => change({ ...p, keep, keep_rows: [] })} options={[['first', 'first row'], ['last', 'last row']]} /></div>
            <DuplicateGroups step={step} kept={(p.keep_rows as number[]) ?? []} onKeep={(keep_rows) => change({ ...p, keep_rows })} /></>)}
        </div>
      </div>
    </li>
  )
}

function PlanReview({ plan, onBack, onApplied }: { plan: Plan; onBack: () => void; onApplied: (id: string, no: number) => Promise<void> }) {
  const { notify } = useApp()
  const review = plan.steps.filter((s) => s.risk === 'review' && s.affected)
  const [ticked, setTicked] = useState<string[]>([])
  const [busy, setBusy] = useState<'apply' | 'discard' | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { window.scrollTo(0, 0) }, [])
  // Steps that turned out to change nothing need no decision, so they are passed through.
  const idle = plan.steps.filter((s) => s.risk === 'review' && !s.affected).map((s) => s.id)
  const act = async (kind: 'apply' | 'discard') => {
    setBusy(kind); setError(null)
    try {
      if (kind === 'discard') { await post(`/cleaning/plans/${plan.plan_id}/reject`); notify('Plan discarded. No data was changed.'); onBack() }
      else { const r = await post<{ version_id: string; version_no: number }>(`/cleaning/plans/${plan.plan_id}/approve`, { approved: true, approved_review_steps: [...ticked, ...idle] }); await onApplied(r.version_id, r.version_no) }
    } catch (e) { setError(message(e)); setBusy(null) }
  }
  return (
    <div className="space-y-4">
      <Note>This is a preview. Nothing has been saved yet.</Note>
      <Card className="overflow-hidden"><CardHead title="Before and after" /><Table head={['Measure', 'Before', 'After']}>{SUMMARY.map(([k, t]) => <tr key={k}><td className={td}>{t}</td><td className={cx(td, 'tabular-nums')}>{k === 'score' ? plan.before[k].toFixed(1) : num(plan.before[k])}</td><td className={cx(td, 'font-medium tabular-nums')}>{k === 'score' ? plan.after[k].toFixed(1) : num(plan.after[k])}</td></tr>)}</Table></Card>
      <Card className="overflow-hidden"><CardHead title="Changed values" note={plan.changes.length ? 'Up to 15 examples from each step' : undefined} />{plan.changes.length ? <div className="max-h-96 overflow-auto"><Table head={['Row', 'Column', 'Before', 'After']}>{plan.changes.map((c, i) => <tr key={i}><td className={cx(td, 'text-ink-3 tabular-nums')}>{c.row}</td><td className={td}>{c.column}</td><td className={cx(td, 'font-mono text-[13px]')}><CellText value={c.before} /></td><td className={cx(td, 'font-mono text-[13px]')}><span className="inline-flex items-center gap-2"><LuArrowRight className="text-ink-3" aria-hidden /><CellText value={c.after} /></span></td></tr>)}</Table></div> : <Empty title="No individual values change" />}</Card>
      {plan.removed_rows.length > 0 && <Card className="overflow-hidden"><CardHead title="Rows that would be removed" note={`${plural(plan.before.rows - plan.after.rows, 'row')} in total`} /><div className="max-h-80 overflow-auto"><Table head={['Row', 'Why', ...Object.keys(plan.removed_rows[0].values).slice(0, 7)]}>{plan.removed_rows.map((r, i) => <tr key={i}><td className={cx(td, 'tabular-nums')}>{r.row}</td><td className={cx(td, 'whitespace-nowrap')}>{TITLES[r.step.split(':')[0]]}</td>{Object.values(r.values).slice(0, 7).map((v, j) => <td key={j} className={td}><CellText value={v} /></td>)}</tr>)}</Table></div></Card>}
      {review.length > 0 && (
        <Card><CardHead title="Steps that need your approval" note="Tick each step you agree with. To leave one out, go back and turn it off." />
          <ul>{review.map((s) => <li key={s.id} className="border-t border-line"><label className="flex items-start gap-3 px-5 py-3 hover:bg-sunken"><input type="checkbox" className="mt-0.5" checked={ticked.includes(s.id)} onChange={() => setTicked(ticked.includes(s.id) ? ticked.filter((x) => x !== s.id) : [...ticked, s.id])} /><span><span className="font-medium">{s.description}</span> <span className="text-ink-2">({num(s.affected)})</span><span className="block text-[13px] text-ink-2">{s.reason}</span></span></label></li>)}</ul></Card>
      )}
      {error && <Note tone="bad">{error}</Note>}
      <div className="flex flex-wrap items-center gap-2"><Button kind="primary" busy={busy === 'apply'} disabled={ticked.length < review.length || !!busy} onClick={() => void act('apply')}>Approve and create cleaned version</Button><Button disabled={!!busy} onClick={onBack}>Change steps</Button><Button kind="quiet" busy={busy === 'discard'} disabled={!!busy} onClick={() => void act('discard')}>Discard</Button>{ticked.length < review.length && <span className="text-[13px] text-ink-2">{review.length - ticked.length} still to approve</span>}</div>
    </div>
  )
}

function Content() {
  const { detail, refresh, select, notify, go } = useApp()
  const { data, error, loading } = useLoad(() => get<Suggestion[]>(`/versions/${detail!.id}/suggestions`), detail!.id)
  const log = useLoad(() => get<LogStep[]>(`/datasets/${detail!.dataset_id}/cleaning-log`), detail!.id)
  const [steps, setSteps] = useState<Suggestion[]>([])
  const [on, setOn] = useState<string[]>([])
  const [plan, setPlan] = useState<Plan | null>(null)
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState<string | null>(null)
  useEffect(() => { setPlan(null); setSteps(data ?? []); setOn((data ?? []).filter((s) => s.risk === 'safe').map((s) => s.id)) }, [data])
  const typeOf = (column: string | null) => detail!.profile.columns.find((c) => c.name === column)?.type
  const preview = async () => {
    setBusy(true); setFailed(null)
    try { setPlan(await post<Plan>('/cleaning/plans', { version_id: detail!.id, operations: steps.filter((s) => on.includes(s.id)).map(({ type, column, params }) => ({ type, column, params })) })) } catch (e) { setFailed(message(e)) } finally { setBusy(false) }
  }
  const applied = async (id: string, no: number) => { await refresh(); select(id); notify(`Created cleaned v${no}. The raw data is unchanged.`); go('quality') }
  const group = (risk: 'safe' | 'review', title: string, note: string) => {
    const list = steps.filter((s) => s.risk === risk)
    return list.length > 0 && <Card><CardHead title={title} note={note}>{risk === 'review' && <Badge tone="warn"><LuShieldAlert aria-hidden />Needs approval</Badge>}</CardHead><ul>{list.map((s) => <StepRow key={s.id} step={s} on={on.includes(s.id)} numeric={typeOf(s.column) === 'number'} date={typeOf(s.column) === 'date'} toggle={() => setOn(on.includes(s.id) ? on.filter((x) => x !== s.id) : [...on, s.id])} change={(params) => setSteps(steps.map((x) => (x.id === s.id ? { ...x, params } : x)))} />)}</ul></Card>
  }
  return (
    <div className="space-y-4">
      {error ? <Note tone="bad">{error}</Note> : loading ? <Loading label="Looking for cleaning steps" /> : plan ? <PlanReview plan={plan} onBack={() => setPlan(null)} onApplied={applied} /> : !steps.length ? <Card><Empty title="Nothing to clean in this version" /></Card> : (
        <>
          {group('safe', 'Standard steps', 'These change how values are written, not what they mean. Identical rows are included when the data has an ID column.')}
          {group('review', 'Steps to review', 'These remove data, fill in estimates or rest on a guess. All are off until you choose them.')}
          {failed && <Note tone="bad">{failed}</Note>}
          <div className="flex items-center gap-3"><Button kind="primary" busy={busy} disabled={!on.length} onClick={() => void preview()}>Preview changes</Button><span className="text-[13px] text-ink-2">{plural(on.length, 'step')} selected</span></div>
        </>
      )}
      {log.data && log.data.length > 0 && <Card className="overflow-hidden"><CardHead title="Cleaning log" note="Every step applied to this dataset" /><Table head={['Version', 'Change', 'Affected', 'Approval', 'Time']}>{log.data.map((s) => <tr key={s.id}><td className={cx(td, 'whitespace-nowrap')}>{s.source_version_no === 0 ? 'Raw' : `v${s.source_version_no}`} to v{s.result_version_no}</td><td className={cx(td, 'min-w-64')}>{s.description}</td><td className={cx(td, 'tabular-nums')}>{num(s.affected_count)}</td><td className={td}><Badge tone={s.risk === 'review' ? 'warn' : 'plain'}>{s.risk === 'review' ? 'Reviewed' : 'Standard'}</Badge></td><td className={cx(td, 'whitespace-nowrap text-ink-2')}>{when(s.created_at)}</td></tr>)}</Table></Card>}
    </div>
  )
}
export default function Cleaning() {
  return <><PageHead title="Cleaning" note="Choose steps, preview the result, then approve it. The raw data never changes." /><NeedsDataset><Content /></NeedsDataset></>
}
