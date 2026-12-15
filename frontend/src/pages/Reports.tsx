import { useState } from 'react'
import { LuDownload } from 'react-icons/lu'
import { get, post } from '../api'
import { Table, td } from '../components/DataTable'
import FilterBar from '../components/FilterBar'
import { Badge, Button, Card, CardHead, cx, Empty, Field, inputClass, Loading, NeedsDataset, Note, PageHead, Select, Tabs } from '../components/ui'
import { bytes, versionName, when } from '../format'
import { message, useApp } from '../state'
import type { Report } from '../types'
import { useLoad } from '../useLoad'

function Content() {
  const { detail, filters, notify } = useApp()
  const reports = useLoad(() => get<Report[]>('/reports'), 'reports')
  const columns = detail!.profile.columns
  const numbers = columns.filter((c) => c.type === 'number').map((c) => c.name), groups = columns.filter((c) => c.type === 'category' || c.type === 'boolean').map((c) => c.name)
  const [title, setTitle] = useState(`${detail!.dataset_name} report`.slice(0, 150))
  const [format, setFormat] = useState('pdf')
  const [metric, setMetric] = useState('')
  const [group, setGroup] = useState('')
  const [data, setData] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const create = async () => {
    setBusy(true); setError(null)
    try { await post('/reports', { version_id: detail!.id, title: title.trim(), format, filters, metric: metric || null, group_by: group || null, include_data: data }); notify('Report ready to download'); reports.reload() } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  return (
    <>
      <FilterBar />
      <Card className="mb-5"><CardHead title="New report" note={`Uses ${versionName(detail!)} of ${detail!.dataset_name}${filters.conditions.length ? ' with the filters above' : ''}`} />
        <form className="px-5 pb-5" onSubmit={(e) => { e.preventDefault(); void create() }}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Title" className="sm:col-span-2"><input className={inputClass} maxLength={150} required value={title} onChange={(e) => setTitle(e.target.value)} /></Field>
            {numbers.length > 0 && <Field label="Main figure"><Select value={metric} onChange={setMetric} options={[['', 'Automatic'], ...numbers.map((n): [string, string] => [n, n])]} /></Field>}
            {groups.length > 0 && <Field label="Grouped by"><Select value={group} onChange={setGroup} options={[['', 'Automatic'], ...groups.map((n): [string, string] => [n, n])]} /></Field>}
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-4"><Tabs value={format} onChange={setFormat} items={[['pdf', 'PDF'], ['xlsx', 'Excel']]} />{format === 'xlsx' && <label className="flex items-center gap-2"><input type="checkbox" checked={data} onChange={(e) => setData(e.target.checked)} />Include the filtered rows</label>}<Button kind="primary" type="submit" busy={busy} disabled={!title.trim()} className="ml-auto">{busy ? 'Creating report' : 'Create report'}</Button></div>
          {error && <div className="mt-3"><Note tone="bad">{error}</Note></div>}
        </form>
      </Card>
      <Card className="overflow-hidden"><CardHead title="Your reports" />{reports.error ? <div className="p-5 pt-0"><Note tone="bad">{reports.error}</Note></div> : !reports.data ? <Loading /> : !reports.data.length ? <Empty title="No reports yet" /> : (
        <Table head={['Title', 'Dataset', 'Format', 'Size', 'Created', '']}>{reports.data.map((r) => <tr key={r.id}><td className={cx(td, 'min-w-48 font-medium')}>{r.title}</td><td className={td}>{r.dataset_name}, {versionName(r)}</td><td className={td}><Badge tone={r.format === 'pdf' ? 'violet' : 'good'}>{r.format === 'pdf' ? 'PDF' : 'Excel'}</Badge></td><td className={cx(td, 'whitespace-nowrap tabular-nums')}>{bytes(r.size_bytes)}</td><td className={cx(td, 'whitespace-nowrap text-ink-2')}>{when(r.created_at)}</td><td className={cx(td, 'text-right')}><a className="inline-flex items-center gap-1.5 font-medium text-brand-strong hover:underline" href={`/api/reports/${r.id}/download`}><LuDownload aria-hidden />Download</a></td></tr>)}</Table>)}</Card>
    </>
  )
}
export default function Reports() {
  const { dataset } = useApp()
  return <><PageHead title="Reports" note="Key figures, charts, data quality and the cleaning log, in one file." /><NeedsDataset><Content key={dataset?.id} /></NeedsDataset></>
}
