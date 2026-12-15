import { useState } from 'react'
import { LuCircleAlert, LuCircleCheck, LuInfo, LuTriangleAlert } from 'react-icons/lu'
import { Badge, Button, Card, cx, Empty, NeedsDataset, PageHead, scoreTone, Tabs, type Tone } from '../components/ui'
import { num } from '../format'
import { useApp } from '../state'

const DIMENSIONS: [string, string, string][] = [['completeness', 'Completeness', 'Cells that are filled in'], ['uniqueness', 'Uniqueness', 'Rows that are not exact repeats'], ['validity', 'Validity', 'Values that can be right for their column'], ['consistency', 'Consistency', 'Values written the same way']]
const SEVERITY: Record<string, [Tone, string, typeof LuInfo]> = { high: ['bad', 'High', LuCircleAlert], medium: ['warn', 'Medium', LuTriangleAlert], low: ['plain', 'Low', LuInfo], info: ['plain', 'For information', LuInfo] }
const KINDS: [string, string][] = [['missing', 'Missing'], ['duplicate', 'Duplicates'], ['invalid', 'Invalid'], ['inconsistent', 'Inconsistent'], ['unusual', 'Unusual']]

function Content() {
  const { detail, go } = useApp()
  const [kind, setKind] = useState('all')
  const q = detail!.quality
  const shown = q.issues.filter((i) => kind === 'all' || i.category === kind)
  const tabs: [string, string][] = [['all', `All (${q.issues.length})`], ...KINDS.map(([k, t]): [string, string, number] => [k, t, q.issues.filter((i) => i.category === k).length]).filter((x) => x[2]).map(([k, t, n]): [string, string] => [k, `${t} (${n})`])]
  return (
    <>
      <Card className="mb-5 grid gap-6 p-5 md:grid-cols-[220px_1fr]">
        <div><p className="text-[13px] font-medium text-ink-2">Quality score</p><p className={cx('text-5xl font-semibold tracking-tight tabular-nums', { good: 'text-good', warn: 'text-warn', bad: 'text-bad' }[scoreTone(q.score) as 'good'])}>{q.score.toFixed(1)}</p><p className="mt-1 text-[13px] text-ink-2">out of 100, the average of the four measures</p></div>
        <dl className="grid gap-x-8 gap-y-4 sm:grid-cols-2">{DIMENSIONS.map(([key, name, about]) => <div key={key}><dt className="flex justify-between"><span className="font-medium">{name}</span><span className="tabular-nums">{q.dimensions[key].toFixed(1)}%</span></dt><dd><span className="my-1.5 block h-1.5 overflow-hidden rounded-full bg-sunken"><span className="block h-full rounded-full bg-brand" style={{ width: `${q.dimensions[key]}%` }} /></span><span className="text-[13px] text-ink-2">{about}</span></dd></div>)}</dl>
      </Card>
      {!q.issues.length ? <Card><div className="pt-8 text-center text-good"><LuCircleCheck className="mx-auto size-8" aria-hidden /></div><Empty title="No problems found in this version" /></Card> : (
        <>
          <div className="mb-3"><Tabs value={shown.length ? kind : 'all'} onChange={setKind} items={tabs} /></div>
          <div className="space-y-2.5">{(shown.length ? shown : q.issues).map((i, n) => {
            const [tone, text, Icon] = SEVERITY[i.severity]
            return (
              <Card key={n} className="p-4"><div className="flex flex-wrap items-center gap-x-3 gap-y-1"><h2 className="font-semibold">{i.title}{i.column && <span className="font-normal text-ink-2"> in {i.column}</span>}</h2><Badge tone={tone}><Icon aria-hidden />{text}</Badge><span className="ml-auto text-ink-2 tabular-nums">{num(i.count)} · {i.percent}% of rows</span></div>
                <p className="mt-1 text-ink-2">{i.detail}</p>
                {i.examples.length > 0 && <ul className="mt-2.5 flex flex-wrap gap-1.5">{i.examples.map((e, k) => <li key={k} className="rounded-md bg-sunken px-2 py-1 font-mono text-xs whitespace-pre-wrap">{e.row !== null && <span className="text-ink-3">row {e.row}: </span>}{e.value}</li>)}</ul>}</Card>)
          })}</div>
          <div className="mt-5"><Button kind="primary" onClick={() => go('cleaning')}>Choose cleaning steps</Button></div>
        </>
      )}
    </>
  )
}
export default function Quality() {
  return <><PageHead title="Data quality" note="Every value in the open version was checked." /><NeedsDataset><Content /></NeedsDataset></>
}
