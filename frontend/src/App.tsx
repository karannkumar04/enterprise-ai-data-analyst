import { useState } from 'react'
import { LuBot, LuChartNoAxesCombined, LuCheck, LuCircleAlert, LuFileText, LuHistory, LuLayoutDashboard, LuMenu, LuMoon, LuShieldCheck, LuSparkles, LuSun, LuTable2, LuDatabase, LuX } from 'react-icons/lu'
import ErrorBoundary from './components/ErrorBoundary'
import { cx, Select } from './components/ui'
import { versionName } from './format'
import Analytics from './pages/Analytics'
import Assistant from './pages/Assistant'
import Cleaning from './pages/Cleaning'
import Dashboard from './pages/Dashboard'
import Datasets from './pages/Datasets'
import Explore from './pages/Explore'
import History from './pages/History'
import Quality from './pages/Quality'
import Reports from './pages/Reports'
import { useApp } from './state'

const PAGES = [
  ['dashboard', 'Dashboard', LuLayoutDashboard, Dashboard], ['datasets', 'Datasets', LuDatabase, Datasets], ['explore', 'Explore', LuTable2, Explore],
  ['quality', 'Data quality', LuShieldCheck, Quality], ['cleaning', 'Cleaning', LuSparkles, Cleaning], ['analytics', 'Analytics', LuChartNoAxesCombined, Analytics],
  ['assistant', 'AI assistant', LuBot, Assistant], ['reports', 'Reports', LuFileText, Reports], ['history', 'History', LuHistory, History],
] as const

export default function App() {
  const { page, dark, toggleDark, datasets, dataset, version, select, notice } = useApp()
  const [open, setOpen] = useState(false)
  const current = PAGES.find(([id]) => id === page) ?? PAGES[0]
  const Page = current[3]
  return (
    <div className="min-h-screen lg:pl-60">
      {open && <button type="button" aria-label="Close menu" className="fixed inset-0 z-30 bg-black/50 lg:hidden" onClick={() => setOpen(false)} />}
      <aside className={cx('fixed inset-y-0 left-0 z-40 flex w-60 flex-col bg-navy text-slate-200 transition-transform lg:visible lg:translate-x-0', open ? 'translate-x-0' : 'invisible -translate-x-full')}>
        <div className="flex h-16 items-center gap-3 px-5">
          <span className="grid size-8 place-items-center rounded-lg bg-gradient-to-br from-blue-500 to-violet-600 text-white"><LuChartNoAxesCombined aria-hidden /></span>
          <span className="font-semibold text-white">AI Data Analyst</span>
          <button type="button" aria-label="Close menu" className="ml-auto p-1 lg:hidden" onClick={() => setOpen(false)}><LuX /></button>
        </div>
        <nav aria-label="Main" className="flex-1 space-y-0.5 overflow-y-auto px-3 py-3">
          {PAGES.map(([id, label, Icon]) => <a key={id} href={`#/${id}`} onClick={() => setOpen(false)} aria-current={id === current[0] ? 'page' : undefined} className={cx('flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition', id === current[0] ? 'bg-blue-600 text-white' : 'text-slate-300 hover:bg-navy-2 hover:text-white')}><Icon className="size-[18px]" aria-hidden />{label}</a>)}
        </nav>
        <p className="border-t border-white/10 px-5 py-4 text-xs leading-relaxed text-slate-400">Runs on this computer only. User accounts aren't available yet.</p>
      </aside>

      <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line bg-surface px-4 lg:px-7">
        <button type="button" aria-label="Open menu" className="rounded-lg p-2 hover:bg-sunken lg:hidden" onClick={() => setOpen(true)}><LuMenu className="size-5" /></button>
        {dataset && version && datasets && (
          <div className="flex min-w-0 flex-1 items-center gap-2">
            <Select label="Dataset" className="max-w-64" value={dataset.id} onChange={(id) => { const d = datasets.find((x) => x.id === id); if (d) select(d.versions.at(-1)!.id) }} options={datasets.map((d) => [d.id, d.name] as [string, string])} />
            <Select label="Version" className="max-w-36" value={version.id} onChange={select} options={dataset.versions.map((v) => [v.id, versionName(v)] as [string, string])} />
          </div>
        )}
        <button type="button" aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'} className="ml-auto rounded-lg p-2 text-ink-2 hover:bg-sunken hover:text-ink" onClick={toggleDark}>{dark ? <LuSun className="size-5" /> : <LuMoon className="size-5" />}</button>
      </header>

      <main key={current[0]} className="mx-auto max-w-[1280px] animate-rise px-4 py-6 lg:px-7"><ErrorBoundary><Page /></ErrorBoundary></main>

      <div aria-live="polite" className="pointer-events-none fixed inset-x-4 bottom-5 z-50 flex justify-center">
        {notice && <div className="flex max-w-lg animate-rise items-center gap-2.5 rounded-xl bg-navy px-4 py-3 text-sm text-white shadow-xl ring-1 ring-white/15">{notice.bad ? <LuCircleAlert className="shrink-0 text-red-300" aria-hidden /> : <LuCheck className="shrink-0 text-emerald-300" aria-hidden />}{notice.text}</div>}
      </div>
    </div>
  )
}
