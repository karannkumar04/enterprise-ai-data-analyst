import { useEffect, useState } from 'react'
import { post } from '../api'
import DataTable, { Table, td } from '../components/DataTable'
import FilterBar from '../components/FilterBar'
import { Badge, Button, Card, cx, Empty, Loading, NeedsDataset, Note, PageHead, Tabs } from '../components/ui'
import { num } from '../format'
import { useApp } from '../state'
import type { Cell, Column, Scope } from '../types'
import { useLoad } from '../useLoad'

interface Rows extends Scope { rows: { row: number; values: Record<string, Cell> }[]; total: number; page_size: number }
const range = (c: Column) => (c.type === 'number' ? `${num(c.min as number)} to ${num(c.max as number)}, average ${num(c.mean)}` : c.type === 'date' ? `${String(c.min ?? '–').slice(0, 10)} to ${String(c.max ?? '–').slice(0, 10)}` : (c.top_values ?? []).slice(0, 4).map((t) => t.value).join(', '))

function Content() {
  const { detail, filters } = useApp()
  const [tab, setTab] = useState('rows')
  const [page, setPage] = useState(1)
  const [sort, setSort] = useState<{ by: string; desc: boolean } | null>(null)
  const key = JSON.stringify([detail!.id, filters])
  useEffect(() => setPage(1), [key])
  useEffect(() => setSort(null), [detail!.dataset_id])
  const { data, error, loading } = useLoad(() => post<Rows>('/rows', { version_id: detail!.id, filters, page, page_size: 25, sort_by: sort?.by ?? null, sort_desc: sort?.desc ?? false }), key + page + JSON.stringify(sort))
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / 25))
  return (
    <>
      <div className="mb-4"><Tabs value={tab} onChange={setTab} items={[['rows', 'Rows'], ['columns', `Columns (${detail!.column_count})`]]} /></div>
      {tab === 'columns' ? (
        <Card className="overflow-hidden"><Table head={['Column', 'Type', 'Filled', 'Missing', 'Different values', 'Range or common values']}>{detail!.profile.columns.map((c) => (
          <tr key={c.name}><td className={cx(td, 'font-medium')}>{c.name}</td><td className={td}><Badge tone={c.type === 'number' ? 'brand' : c.type === 'date' ? 'violet' : 'plain'}>{c.type}</Badge></td><td className={cx(td, 'tabular-nums')}>{num(c.filled)}</td><td className={cx(td, 'tabular-nums')}>{num(c.missing)}</td><td className={cx(td, 'tabular-nums')}>{num(c.unique)}</td>
            <td className={cx(td, 'min-w-64 text-ink-2')}>{range(c)}{c.unreadable ? <span className="block text-[13px] text-warn">{num(c.unreadable)} values can't be read as a {c.type}</span> : null}</td></tr>))}</Table></Card>
      ) : (
        <>
          <FilterBar matching={data} />
          {error ? <Note tone="bad">{error}</Note> : !data ? <Loading /> : (
            <Card className={cx('overflow-hidden transition-opacity', loading && 'opacity-60')}>
              {data.rows.length ? <DataTable columns={detail!.profile.columns} rows={data.rows} sort={sort} onSort={(by) => { setSort(sort?.by === by ? (sort.desc ? null : { by, desc: true }) : { by, desc: false }); setPage(1) }} /> : <Empty title="No rows match these filters">Change or clear a filter to see rows.</Empty>}
              <div className="flex items-center justify-between gap-3 border-t border-line px-4 py-3 text-[13px] text-ink-2"><span>Page {num(page)} of {num(pages)}</span><span className="flex gap-2"><Button className="h-8" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button><Button className="h-8" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button></span></div>
            </Card>
          )}
        </>
      )}
    </>
  )
}
export default function Explore() {
  return <><PageHead title="Explore" note="Values appear exactly as stored. Row numbers match the original file. Filters carry over to Analytics and Reports." /><NeedsDataset><Content /></NeedsDataset></>
}
