import { LuDownload } from 'react-icons/lu'
import { Table, td } from '../components/DataTable'
import { Badge, Button, Card, CardHead, cx, Loading, Note, PageHead, Score } from '../components/ui'
import UploadBox from '../components/UploadBox'
import { bytes, num, versionName, when } from '../format'
import { useApp } from '../state'

export default function Datasets() {
  const { datasets, loadError, version, select, go, refresh } = useApp()
  return (
    <>
      <PageHead title="Datasets" note="Each upload is kept unchanged as raw data. Cleaning creates a new version beside it." />
      {loadError ? <Note tone="bad"><p>{loadError}</p><Button className="mt-3" onClick={() => void refresh()}>Try again</Button></Note> : (
        <>
          <div className="mb-5"><UploadBox onDone={() => go('explore')} /></div>
          {!datasets ? <Loading /> : datasets.map((d) => (
            <Card key={d.id} className="mb-4 overflow-hidden">
              <CardHead title={d.name} note={<>{d.original_filename}{d.sheet_name && `, sheet ${d.sheet_name}`} · {bytes(d.size_bytes)} · {when(d.created_at)}</>}>
                <a className="inline-flex h-9 items-center gap-2 rounded-lg px-3 text-sm font-medium text-ink-2 hover:bg-sunken hover:text-ink" href={`/api/versions/${d.versions[0].id}/download?original=true`}><LuDownload aria-hidden />Original file</a>
              </CardHead>
              <Table head={['Version', 'Rows', 'Columns', 'Quality', 'Created', '']}>{[...d.versions].reverse().map((v) => (
                <tr key={v.id}><td className={td}><span className="flex gap-2"><Badge tone={v.kind === 'cleaned' ? 'violet' : 'plain'}>{versionName(v)}</Badge>{v.id === version?.id && <Badge tone="brand">Open</Badge>}</span></td><td className={cx(td, 'tabular-nums')}>{num(v.row_count)}</td><td className={cx(td, 'tabular-nums')}>{v.column_count}</td><td className={td}><Score value={v.quality_score} /></td><td className={cx(td, 'whitespace-nowrap text-ink-2')}>{when(v.created_at)}</td>
                  <td className={cx(td, 'py-1 text-right whitespace-nowrap')}><Button kind="quiet" className="h-8" onClick={() => { select(v.id); go('explore') }}>Explore</Button><a className="inline-flex h-8 items-center gap-2 rounded-lg px-3 text-sm font-medium text-ink-2 hover:bg-sunken hover:text-ink" href={`/api/versions/${v.id}/download`}><LuDownload aria-hidden />CSV</a></td></tr>))}</Table>
            </Card>
          ))}
        </>
      )}
    </>
  )
}
