import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ApiError, get } from './api'
import type { Choices, Dataset, FilterSpec, Health, Version, VersionDetail } from './types'

export const NO_FILTERS: FilterSpec = { match: 'all', conditions: [] }
export const message = (e: unknown) => (e instanceof ApiError ? e.message : 'Something went wrong. Try again.')

interface State {
  page: string; go: (page: string) => void
  dark: boolean; toggleDark: () => void
  health: Health | null
  datasets: Dataset[] | null; loadError: string | null; refresh: () => Promise<void>
  dataset: Dataset | null; version: Version | null; detail: VersionDetail | null; detailError: string | null
  select: (versionId: string) => void
  filters: FilterSpec; setFilters: (f: FilterSpec) => void
  saved: Partial<Choices> | null; openAnalysis: (versionId: string, choices: Partial<Choices>, filters: FilterSpec | null) => void; clearSaved: () => void
  conversation: string | null; setConversation: (id: string | null) => void
  notice: { text: string; bad: boolean } | null; notify: (text: string, bad?: boolean) => void
}
const Context = createContext<State | null>(null)
export function useApp(): State {
  const value = useContext(Context)
  if (!value) throw new Error('useApp needs AppProvider')
  return value
}

// Theme is a small convenience, so a browser that blocks storage just starts in the system theme.
const storedTheme = () => { try { return localStorage.getItem('theme') } catch { return null } }
const pageFromHash = () => window.location.hash.replace(/^#\/?/, '') || 'dashboard'

export function AppProvider({ children }: { children: ReactNode }) {
  const [page, setPage] = useState(pageFromHash)
  const [dark, setDark] = useState(() => (storedTheme() ?? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')) === 'dark')
  const [health, setHealth] = useState<Health | null>(null)
  const [datasets, setDatasets] = useState<Dataset[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [versionId, setVersionId] = useState<string | null>(null)
  const [detail, setDetail] = useState<VersionDetail | null>(null)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [filters, setFilters] = useState<FilterSpec>(NO_FILTERS)
  const [saved, setSaved] = useState<Partial<Choices> | null>(null)
  const [conversation, setConversation] = useState<string | null>(null)
  const [notice, setNotice] = useState<State['notice']>(null)

  useEffect(() => {
    const change = () => { setPage(pageFromHash()); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    try { localStorage.setItem('theme', dark ? 'dark' : 'light') } catch { /* storage blocked */ }
  }, [dark])
  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(null), notice.bad ? 8000 : 4500)
    return () => clearTimeout(timer)
  }, [notice])

  const refresh = useCallback(async () => {
    try {
      const [list, status] = await Promise.all([get<Dataset[]>('/datasets'), get<Health>('/health')])
      setDatasets(list); setHealth(status); setLoadError(null)
      setVersionId((current) => (list.some((d) => d.versions.some((v) => v.id === current)) ? current : (list[0]?.versions.at(-1)?.id ?? null)))
    } catch (e) { setLoadError(message(e)) }
  }, [])
  useEffect(() => { void refresh() }, [refresh])

  useEffect(() => {
    setDetail(null); setDetailError(null)
    if (!versionId) return
    let live = true
    get<VersionDetail>(`/versions/${versionId}`).then((d) => live && setDetail(d)).catch((e) => live && setDetailError(message(e)))
    return () => { live = false }
  }, [versionId])

  const dataset = datasets?.find((d) => d.versions.some((v) => v.id === versionId)) ?? null
  const version = dataset?.versions.find((v) => v.id === versionId) ?? null
  const select = useCallback((id: string) => {
    const owner = (v: string | null) => datasets?.find((d) => d.versions.some((x) => x.id === v))?.id
    if (owner(id) !== owner(versionId)) setFilters(NO_FILTERS) // filters name columns, so they stay within one dataset
    if (id !== versionId) { setConversation(null); setSaved(null) }
    setVersionId(id)
  }, [datasets, versionId])
  const go = useCallback((p: string) => { window.location.hash = `/${p}` }, [])

  const value = useMemo<State>(() => ({
    page, go, dark, toggleDark: () => setDark((d) => !d), health, datasets, loadError, refresh, dataset, version, detail, detailError, select,
    filters, setFilters, saved, clearSaved: () => setSaved(null), conversation, setConversation, notice, notify: (text, bad = false) => setNotice({ text, bad }),
    openAnalysis: (id, choices, f) => { setVersionId(id); setConversation(null); setFilters(f ?? NO_FILTERS); setSaved(choices); go('analytics') },
  }), [page, go, dark, health, datasets, loadError, refresh, dataset, version, detail, detailError, select, filters, saved, conversation, notice])
  return <Context.Provider value={value}>{children}</Context.Provider>
}
