import { useEffect, useRef, useState, type ReactNode } from 'react'
import { LuBot, LuCalculator, LuCircleAlert, LuCircleCheck, LuSend } from 'react-icons/lu'
import { get, post } from '../api'
import { BreakdownChart, TrendChart } from '../components/charts'
import { Badge, Button, Card, cx, Loading, NeedsDataset, Note, PageHead } from '../components/ui'
import { message, useApp } from '../state'
import type { Breakdown, Conversation, Evidence, Message, Trend, VersionDetail } from '../types'

const TOOL_NAMES: Record<string, string> = { describe_dataset: 'Looked at the columns', quality_report: 'Read the quality report', preview_rows: 'Looked at example rows', calculate: 'Calculated a figure', breakdown: 'Broke a figure down by group', trend: 'Calculated a trend', compare: 'Compared two groups', distribution: 'Checked the spread', correlation: 'Checked a correlation', arithmetic: 'Combined two figures' }

// Plain text with **bold** and "- " lists only. Nothing from Claude or the data is inserted as HTML.
const bold = (text: string): ReactNode[] => text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part))
function Answer({ text }: { text: string }) {
  return <div className="space-y-2">{text.split(/\n{2,}/).map((block, i) => {
    const lines = block.split('\n').filter((l) => l.trim())
    return <div key={i}>{lines.map((l, j) => /^\s*[-*•]\s+/.test(l) ? <p key={j} className="relative pl-4 before:absolute before:left-1 before:content-['•']">{bold(l.replace(/^\s*[-*•]\s+/, ''))}</p> : <p key={j}>{bold(l.replace(/^#+\s*/, ''))}</p>)}</div>
  })}</div>
}

function EvidenceView({ evidence }: { evidence: Evidence }) {
  const calls = (evidence.calls ?? []).filter((c) => c.ok)
  const chart = [...calls].reverse().find((c) => (c.tool === 'trend' && ((c.result.points as unknown[])?.length ?? 0) > 1) || (c.tool === 'breakdown' && ((c.result.rows as unknown[])?.length ?? 0) > 1))
  return (
    <div className="mt-3 space-y-3">
      {chart && (chart.tool === 'trend' ? <TrendChart data={chart.result as unknown as Trend} /> : <BreakdownChart data={chart.result as unknown as Breakdown} />)}
      <div className="flex flex-wrap items-center gap-2">
        {evidence.check === 'passed' && <Badge tone="good"><LuCircleCheck aria-hidden />Figures match the calculations</Badge>}
        {evidence.check === 'withheld' && <Badge tone="bad"><LuCircleAlert aria-hidden />Answer withheld</Badge>}
      </div>
      {calls.length > 0 && <details className="rounded-xl border border-line"><summary className="flex items-center gap-2 px-3 py-2 text-[13px] font-medium text-ink-2"><LuCalculator aria-hidden />Show calculations ({calls.length})</summary>
        <ol className="space-y-3 border-t border-line p-3">{calls.map((c, i) => <li key={i}><p className="text-[13px] font-medium">{TOOL_NAMES[c.tool] ?? c.tool}</p><pre className="mt-1 max-h-52 overflow-auto rounded-lg bg-sunken p-2.5 text-xs whitespace-pre-wrap">{`Request ${JSON.stringify(c.input)}\nResult  ${JSON.stringify(c.result, null, 1)}`}</pre></li>)}</ol></details>}
    </div>
  )
}

function ideas(detail: VersionDetail): string[] {
  const c = detail.profile.columns
  const metric = [...c].filter((x) => x.type === 'number').sort((a, b) => Number(/revenue|sales|amount|total/i.test(b.name)) - Number(/revenue|sales|amount|total/i.test(a.name)))[0]?.name
  const group = [...c].filter((x) => x.type === 'category').sort((a, b) => Number(b.role === 'department') - Number(a.role === 'department'))[0]?.name
  const date = c.some((x) => x.type === 'date')
  return [metric && group && `Which ${group} has the highest ${metric}?`, metric && date && `How has ${metric} changed over time?`, 'What data quality problems should I know about?', metric && `Are there unusual values in ${metric}?`].filter(Boolean) as string[]
}

function Content() {
  const { detail, health, conversation, setConversation } = useApp()
  const [messages, setMessages] = useState<Message[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const end = useRef<HTMLDivElement>(null)
  const own = useRef<string | null>(null) // the conversation already on screen
  useEffect(() => {
    if (conversation === own.current) return
    own.current = conversation; setMessages([]); setError(null)
    if (!conversation) return
    setLoading(true)
    get<Conversation>(`/conversations/${conversation}`).then((c) => own.current === c.id && setMessages(c.messages)).catch((e) => setError(message(e))).finally(() => setLoading(false))
  }, [conversation])
  useEffect(() => { if (messages.length) end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [messages.length, busy])

  const ask = async (question: string) => {
    if (question.trim().length < 2 || busy) return
    const mine: Message = { id: `q${Date.now()}`, sender: 'user', content: question.trim(), evidence: {} }
    setMessages((m) => [...m, mine]); setText(''); setBusy(true); setError(null)
    try {
      const r = await post<{ conversation_id: string; answer: string; evidence: Evidence }>('/assistant/ask', { version_id: detail!.id, question: question.trim(), conversation_id: own.current })
      own.current = r.conversation_id; setConversation(r.conversation_id)
      setMessages((m) => [...m, { id: `a${Date.now()}`, sender: 'assistant', content: r.answer, evidence: r.evidence }])
    } catch (e) { setError(message(e)); setText(question); setMessages((m) => m.filter((x) => x.id !== mine.id)) } finally { setBusy(false) }
  }
  const ready = !!health?.ai_configured
  return (
    <Card className="flex min-h-[calc(100vh-13rem)] flex-col">
      <div className="flex-1 space-y-5 p-5">
        {!ready && <Note tone="warn">The assistant needs an Anthropic API key. Add ANTHROPIC_API_KEY to the <code>.env</code> file in the project folder, then restart the backend.</Note>}
        {loading ? <Loading /> : !messages.length && !busy && (
          <div className="mx-auto max-w-xl py-8 text-center"><span className="mx-auto mb-4 grid size-12 place-items-center rounded-2xl bg-violet-soft text-violet"><LuBot className="size-6" aria-hidden /></span><h2 className="text-lg font-semibold">Ask about {detail!.dataset_name}</h2><p className="mt-1 text-ink-2">Claude chooses the calculations and this app runs them on your data. You can open the calculations behind each answer.</p>
            <div className="mt-5 flex flex-wrap justify-center gap-2">{ideas(detail!).map((q) => <Button key={q} className="h-auto max-w-full py-2 whitespace-normal" disabled={!ready} onClick={() => void ask(q)}>{q}</Button>)}</div></div>
        )}
        {messages.map((m) => m.sender === 'user' ? <div key={m.id} className="ml-auto w-fit max-w-[85%] animate-rise rounded-2xl rounded-br-md bg-brand px-4 py-2.5 whitespace-pre-wrap text-white">{m.content}</div> : <div key={m.id} className="max-w-3xl animate-rise"><Answer text={m.content} /><EvidenceView evidence={m.evidence} /></div>)}
        {busy && <Loading label="Calculating your answer" className="justify-start py-2" />}
        {error && <Note tone="bad">{error}</Note>}
        <div ref={end} />
      </div>
      <form className="sticky bottom-0 rounded-b-2xl border-t border-line bg-surface p-4" onSubmit={(e) => { e.preventDefault(); void ask(text) }}>
        <div className="flex gap-2"><textarea aria-label="Your question" rows={1} maxLength={2000} disabled={!ready} className={cx('max-h-40 min-h-10 flex-1 resize-none rounded-xl border border-line-strong bg-surface px-3.5 py-2 [field-sizing:content] placeholder:text-ink-3 disabled:opacity-60')} placeholder="Ask a question about this dataset" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(text) } }} /><Button kind="primary" type="submit" className="h-10" aria-label="Send question" disabled={!ready || busy || text.trim().length < 2}><LuSend aria-hidden /></Button></div>
        <p className="mt-2 text-xs text-ink-3">Your question, column details, calculated results and up to 20 example rows at a time are sent to Anthropic. The full file is not. Page filters don't apply here, so name any filter in your question.</p>
      </form>
    </Card>
  )
}
export default function Assistant() {
  const { conversation, setConversation } = useApp()
  return <><PageHead title="AI assistant">{conversation && <Button onClick={() => setConversation(null)}>New conversation</Button>}</PageHead><NeedsDataset><Content /></NeedsDataset></>
}
