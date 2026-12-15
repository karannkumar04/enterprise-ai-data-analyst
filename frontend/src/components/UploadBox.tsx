import { useRef, useState } from 'react'
import { LuFileSpreadsheet, LuUpload } from 'react-icons/lu'
import { ApiError, upload } from '../api'
import { message, useApp } from '../state'
import type { Dataset } from '../types'
import { Button, cx, Note, Select } from './ui'

export default function UploadBox({ onDone }: { onDone?: () => void }) {
  const { refresh, select, notify, health } = useApp()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState<{ file: File; sheets: string[]; sheet: string } | null>(null)

  const send = async (file: File, sheet?: string) => {
    const limit = health?.max_upload_mb ?? 25
    setError(null)
    if (file.size > limit * 1024 * 1024) { setError(`${file.name} is larger than the ${limit} MB limit.`); return }
    setBusy(true)
    const form = new FormData()
    form.append('file', file)
    if (sheet) form.append('sheet', sheet)
    try {
      const d = await upload<Dataset>('/datasets', form)
      setPending(null)
      await refresh()
      select(d.versions[0].id)
      notify(`Uploaded ${d.name}`)
      onDone?.()
    } catch (e) {
      const sheets = e instanceof ApiError && e.code === 'sheet_required' ? (e.extra.sheets as string[]) : null
      if (sheets?.length) setPending({ file, sheets, sheet: sheets[0] })
      else setError(message(e))
    } finally { setBusy(false) }
  }
  return (
    <div>
      <div onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files[0]; if (f && !busy) void send(f) }}
        className={cx('rounded-2xl border-2 border-dashed px-6 py-9 text-center transition', over ? 'border-brand bg-brand-soft' : 'border-line-strong bg-surface')}>
        <span className="mx-auto mb-3 grid size-11 place-items-center rounded-xl bg-brand-soft text-brand-strong"><LuUpload className="size-5" aria-hidden /></span>
        {pending ? (
          <div className="mx-auto flex max-w-md flex-col items-center gap-3">
            <p className="flex items-center gap-2 font-medium"><LuFileSpreadsheet aria-hidden />{pending.file.name}</p><p className="text-ink-2">This workbook has several sheets. Choose one to import.</p>
            <Select label="Sheet" value={pending.sheet} onChange={(sheet) => setPending({ ...pending, sheet })} options={pending.sheets} />
            <div className="flex gap-2"><Button kind="primary" busy={busy} onClick={() => void send(pending.file, pending.sheet)}>Import sheet</Button><Button kind="quiet" onClick={() => setPending(null)}>Cancel</Button></div>
          </div>
        ) : (
          <>
            <p className="font-medium">{busy ? 'Reading and checking your file' : 'Drop a CSV or Excel file here'}</p>
            <p className="mt-1 mb-4 text-[13px] text-ink-2">{busy ? 'Large files can take up to a minute.' : `.csv or .xlsx, up to ${health?.max_upload_mb ?? 25} MB. The original is stored unchanged.`}</p>
            <Button kind="primary" busy={busy} onClick={() => input.current?.click()}>{busy ? 'Uploading' : 'Choose file'}</Button>
          </>
        )}
        <input ref={input} type="file" accept=".csv,.xlsx" className="hidden" aria-label="Choose a dataset file" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void send(f) }} />
      </div>
      {error && <div className="mt-3"><Note tone="bad">{error}</Note></div>}
    </div>
  )
}
