import type { ComponentType } from 'react'
import { LuBot, LuDatabase, LuFileText, LuRows3, LuShieldCheck, LuSparkles } from 'react-icons/lu'
import { get, post } from '../api'
import { BreakdownChart, TrendChart } from '../components/charts'
import { Table, td } from '../components/DataTable'
import { Badge, Button, Card, CardHead, cx, Empty, Loading, Note, PageHead, Score } from '../components/ui'
import UploadBox from '../components/UploadBox'
import { compact, num, versionName, when } from '../format'
import { useApp } from '../state'
import type { Dashboard as Data, Overview } from '../types'
import { useLoad } from '../useLoad'

function Kpi({ icon: Icon, label, value, violet }: { icon: ComponentType<{ className?: string }>; label: string; value: string; violet?: boolean }) {
  return <Card className="p-4"><span className={cx('mb-3 grid size-9 place-items-center rounded-xl', violet ? 'bg-violet-soft text-violet' : 'bg-brand-soft text-brand-strong')}><Icon className="size-[18px]" /></span><p className="text-2xl font-semibold tracking-tight tabular-nums">{value}</p><p className="text-[13px] text-ink-2">{label}</p></Card>
}

export default function Dashboard() {
  const { datasets, dataset, version, loadError, go, select, refresh } = useApp()
  const { data, error } = useLoad(() => get<Data>('/dashboard'), `dash-${datasets?.length}-${version?.id}`)
  const overview = useLoad(version ? () => post<Overview>('/analytics/overview', { version_id: version.id }) : null, version?.id ?? '')
  if (error || loadError) return <><PageHead title="Dashboard" /><Note tone="bad"><p>{error ?? loadError}</p><Button className="mt-3" onClick={() => void refresh()}>Try again</Button></Note></>
  if (!data || !datasets) return <Loading />
  if (!datasets.length) return <><PageHead title="Dashboard" note="Upload a dataset to see its quality, trends and key figures here." /><UploadBox /></>
  const t = data.totals
  return (
    <>
      <PageHead title="Dashboard"><Button onClick={() => go('datasets')}>Upload dataset</Button><Button kind="primary" onClick={() => go('assistant')}><LuBot aria-hidden />Ask a question</Button></PageHead>
      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Kpi icon={LuDatabase} label="Datasets" value={num(t.datasets)} /><Kpi icon={LuRows3} label="Rows in latest versions" value={compact(t.rows)} />
        <Kpi icon={LuShieldCheck} label="Average quality score" value={t.average_quality === null ? '–' : t.average_quality.toFixed(1)} /><Kpi icon={LuSparkles} violet label="Cells and rows cleaned" value={compact(t.cells_cleaned)} />
        <Kpi icon={LuBot} violet label="Questions asked" value={num(t.questions)} /><Kpi icon={LuFileText} violet label="Reports created" value={num(t.reports)} />
      </div>
      {dataset && version && <h2 className="mb-3 text-ink-2"><span className="font-semibold text-ink">{dataset.name}</span> · {versionName(version)}</h2>}
      {overview.error ? <div className="mb-5"><Note tone="bad">{overview.error}</Note></div> : !overview.data ? <Loading label="Calculating" /> : (
        <div className="mb-5 grid gap-4 lg:grid-cols-2">
          {overview.data.trend && <TrendChart data={overview.data.trend} />}{overview.data.breakdown && <BreakdownChart data={overview.data.breakdown} />}
          {!overview.data.trend && !overview.data.breakdown && <Card className="lg:col-span-2"><Empty title="No charts for this dataset">It has no date or category column to group by. You can still explore the rows and ask questions.</Empty></Card>}
        </div>
      )}
      <div className="grid gap-4 xl:grid-cols-[1.7fr_1fr]">
        <Card className="overflow-hidden"><CardHead title="Recent datasets" />
          <Table head={['Name', 'Latest version', 'Rows', 'Quality', 'Uploaded']}>{data.recent_datasets.map((d) => (
            <tr key={d.id} className="hover:bg-sunken"><td className={td}><button type="button" className="text-left font-medium hover:text-brand-strong hover:underline" onClick={() => { select(d.version_id); go('explore') }}>{d.name}</button></td>
              <td className={td}><Badge tone={d.kind === 'cleaned' ? 'violet' : 'plain'}>{versionName(d)}</Badge></td><td className={cx(td, 'tabular-nums')}>{num(d.row_count)}</td>
              <td className={cx(td, 'whitespace-nowrap')}><Score value={d.quality_score} />{d.kind === 'cleaned' && <span className="ml-2 text-[13px] text-ink-3">was {d.raw_score.toFixed(1)}</span>}</td><td className={cx(td, 'whitespace-nowrap text-ink-2')}>{when(d.created_at)}</td></tr>))}</Table>
        </Card>
        <Card><CardHead title="Activity"><Button kind="quiet" className="-mr-2 h-8" onClick={() => go('history')}>View all</Button></CardHead>
          <ul className="px-5 pb-4">{data.activity.slice(0, 7).map((a) => <li key={a.id} className="flex gap-3 border-b border-line py-2.5 last:border-0"><span className="min-w-0 flex-1 break-words">{a.message}</span><time className="shrink-0 text-[13px] text-ink-3">{when(a.created_at)}</time></li>)}</ul>
        </Card>
      </div>
    </>
  )
}
