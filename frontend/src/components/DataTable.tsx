import type { ReactNode } from 'react'
import { LuArrowDown, LuArrowUp } from 'react-icons/lu'
import type { Cell, Column } from '../types'
import { cx } from './ui'

export const th = 'border-b border-line bg-sunken px-3 py-2 text-left text-[13px] font-medium whitespace-nowrap text-ink-2'
export const td = 'border-b border-line px-3 py-2 align-top'
export const CellText = ({ value }: { value: Cell }) => (value === null || value === '' ? <span className="text-ink-3 italic">empty</span> : <span className="whitespace-pre-wrap">{value}</span>)

export function Table({ head, children }: { head: ReactNode[]; children: ReactNode }) {
  return <div className="overflow-x-auto"><table className="w-full border-separate border-spacing-0 text-sm"><thead><tr>{head.map((h, i) => <th key={i} scope="col" className={th}>{h}</th>)}</tr></thead><tbody className="[&>tr:last-child>td]:border-b-0">{children}</tbody></table></div>
}

export default function DataTable({ columns, rows, sort, onSort }: { columns: Column[]; rows: { row: number; values: Record<string, Cell> }[]; sort?: { by: string; desc: boolean } | null; onSort?: (column: string) => void }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-0 text-sm">
        <thead><tr><th scope="col" className={th}>Row</th>{columns.map((c) => (
          <th key={c.name} scope="col" className={th} aria-sort={sort?.by === c.name ? (sort.desc ? 'descending' : 'ascending') : undefined}>
            <button type="button" className="inline-flex items-center gap-1.5 hover:text-ink" onClick={() => onSort?.(c.name)}>{c.name}<span className="font-normal text-ink-3">{c.type}</span>{sort?.by === c.name && (sort.desc ? <LuArrowDown aria-hidden /> : <LuArrowUp aria-hidden />)}</button>
          </th>))}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i} className="hover:bg-sunken"><td className={cx(td, 'text-ink-3 tabular-nums')}>{r.row}</td>{columns.map((c) => <td key={c.name} className={cx(td, 'max-w-72', c.type === 'number' && 'tabular-nums')}><CellText value={r.values[c.name]} /></td>)}</tr>)}</tbody>
      </table>
    </div>
  )
}
