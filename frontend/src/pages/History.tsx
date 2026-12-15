import { useState } from 'react'
import { get } from '../api'
import { Table, td } from '../components/DataTable'
import { Button, Card, cx, Empty, Loading, Note, PageHead, Select, Tabs } from '../components/ui'
import { when } from '../format'
import { useApp } from '../state'
import type { History as Data } from '../types'
import { useLoad } from '../useLoad'

export default function History() {
  const { datasets, go, select, setConversation, openAnalysis } = useApp()
  const [tab, setTab] = useState('activity')
  const [only, setOnly] = useState('')
  const { data, error } = useLoad(() => get<Data>(`/history${only ? `?dataset_id=${only}` : ''}`), `h${only}`)
  const open = (versionId: string, id: string) => { select(versionId); setConversation(id); go('assistant') }
  return (
    <>
      <PageHead title="History"><Select label="Filter by dataset" className="w-56" value={only} onChange={setOnly} options={[['', 'All datasets'], ...(datasets ?? []).map((d): [string, string] => [d.id, d.name])]} /></PageHead>
      <div className="mb-4"><Tabs value={tab} onChange={setTab} items={[['activity', 'Activity'], ['analyses', 'Saved analyses'], ['conversations', 'Conversations']]} /></div>
      {error ? <Note tone="bad">{error}</Note> : !data ? <Loading /> : (
        <Card className="overflow-hidden">
          {tab === 'activity' && (data.activity.length ? <Table head={['What happened', 'Dataset', 'Time']}>{data.activity.map((a) => <tr key={a.id}><td className={cx(td, 'min-w-64')}>{a.message}</td><td className={cx(td, 'text-ink-2')}>{a.dataset_name ?? '–'}</td><td className={cx(td, 'whitespace-nowrap text-ink-2')}>{when(a.created_at)}</td></tr>)}</Table> : <Empty title="Nothing has happened yet" />)}
          {tab === 'analyses' && (data.analyses.length ? <Table head={['Analysis', 'Dataset', 'Saved', '']}>{data.analyses.map((a) => <tr key={a.id}><td className={cx(td, 'min-w-64 font-medium')}>{a.title}</td><td className={cx(td, 'text-ink-2')}>{a.dataset_name}</td><td className={cx(td, 'whitespace-nowrap text-ink-2')}>{when(a.created_at)}</td><td className={cx(td, 'py-1 text-right')}><Button kind="quiet" className="h-8" onClick={() => { const { metric, agg, date_column, group_by, split_by, grain } = a.params; openAnalysis(a.version_id, { metric, agg, date_column, group_by, split_by, grain }, a.params.filters) }}>Open</Button></td></tr>)}</Table> : <Empty title="No saved analyses">Use Save analysis on the Analytics page.</Empty>)}
          {tab === 'conversations' && (data.conversations.length ? <Table head={['First question', 'Dataset', 'Started', '']}>{data.conversations.map((c) => <tr key={c.id}><td className={cx(td, 'min-w-64 font-medium')}>{c.title}</td><td className={cx(td, 'text-ink-2')}>{c.dataset_name}</td><td className={cx(td, 'whitespace-nowrap text-ink-2')}>{when(c.created_at)}</td><td className={cx(td, 'py-1 text-right')}><Button kind="quiet" className="h-8" onClick={() => open(c.version_id, c.id)}>Open</Button></td></tr>)}</Table> : <Empty title="No conversations yet" />)}
        </Card>
      )}
    </>
  )
}
