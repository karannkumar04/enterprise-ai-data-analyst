export type ColumnType = 'number' | 'date' | 'category' | 'boolean' | 'text' | 'identifier'
export type Cell = string | null
export interface Version { id: string; dataset_id: string; version_no: number; kind: 'raw' | 'cleaned'; row_count: number; column_count: number; quality_score: number; created_at: string }
export interface Dataset { id: string; name: string; original_filename: string; file_type: string; sheet_name: string | null; size_bytes: number; created_at: string; versions: Version[] }
export interface Column {
  name: string; type: ColumnType; missing: number; unique: number; filled: number; role?: string | null; additive?: boolean
  min?: number | string | null; max?: number | string | null; mean?: number | null; unreadable?: number; currencies?: string[]
  top_values?: { value: string; count: number }[]
}
export interface Issue { category: string; severity: 'high' | 'medium' | 'low' | 'info'; column: string | null; count: number; percent: number; title: string; detail: string; examples: { row: number | null; value: string }[] }
export interface Quality { score: number; dimensions: Record<string, number>; totals: Record<string, number>; issues: Issue[] }
export interface VersionDetail extends Version { dataset_name: string; profile: { row_count: number; column_count: number; columns: Column[] }; quality: Quality; estimates: Record<string, number> }
export interface Condition { column: string; op: string; value?: string | number | (string | number)[] | null }
export interface FilterSpec { match: 'all' | 'any'; conditions: Condition[] }
export interface Kpi { label: string; value: number | null; column: string | null; agg: string; unit?: string | null; rows_without_value?: number }
export interface Scope { filter: string; rows_matching: number; rows_in_dataset: number }
export interface Trend extends Scope { measure: string; grain: string; date_column: string; points: { period: string; value: number | null }[]; change: { from_period: string; to_period: string; from_value: number; to_value: number; difference: number; percent: number | null } | null; notes: string[]; rows_without_date: number; rows_without_value: number }
export interface Breakdown extends Scope { measure: string; group_by: string; rows: { group: string; value: number | null; rows: number; share_percent?: number }[]; groups_total: number; groups_not_shown: number; overall: number | null; rows_without_value: number; split_by?: string; series?: string[]; split_rows?: Record<string, string | number | null>[] }
export interface Distribution extends Scope { measure: string; bins: { from: number; to: number; count: number }[]; stats: Record<string, number | null> | null; rows_without_value: number }
export interface Choices { metric: string | null; agg: string; date_column: string | null; group_by: string | null; split_by: string | null; grain: string | null }
export interface Overview extends Scope { choices: Choices; kpis: Kpi[]; trend: Trend | null; breakdown: Breakdown | null; distribution: Distribution | null; analysis_id?: string }
export interface Comparison extends Scope { measure: string; column: string; sides: { group: string; value: number | null; rows: number }[]; difference: number | null; percent_difference: number | null }
export interface Operation { type: string; column: string | null; params: Record<string, unknown> }
export interface Suggestion extends Operation { id: string; risk: 'safe' | 'review'; reason: string; description: string; affected: number; unit: string; label?: string; groups?: { row: number; values: Record<string, Cell> }[][] }
export interface PlanStep extends Operation { id: string; risk: 'safe' | 'review'; reason: string; description: string; affected: number }
export interface Plan { plan_id: string; before: Record<string, number>; after: Record<string, number>; steps: PlanStep[]; changes: { row: number; column: string; before: Cell; after: Cell; step: string }[]; removed_rows: { row: number; step: string; values: Record<string, Cell> }[] }
export interface LogStep { id: string; step_no: number; description: string; affected_count: number; risk: string; created_at: string; source_version_no: number; result_version_no: number }
export interface ToolCall { tool: string; input: Record<string, unknown>; result: Record<string, unknown>; ok: boolean }
export interface Evidence { check?: 'passed' | 'withheld' | 'none'; calls?: ToolCall[]; model?: string }
export interface Message { id: string; sender: 'user' | 'assistant'; content: string; evidence: Evidence }
export interface Conversation { id: string; dataset_id: string; version_id: string; title: string; messages: Message[] }
export interface Report { id: string; title: string; format: 'pdf' | 'xlsx'; size_bytes: number; created_at: string; dataset_name: string; version_no: number; kind: string }
export interface Health { database: boolean; database_engine: string; ai_configured: boolean; model: string; max_upload_mb: number }
export interface Activity { id: string; kind: string; message: string; dataset_id: string | null; created_at: string; dataset_name?: string | null }
export interface Dashboard { totals: { datasets: number; rows: number; average_quality: number | null; cells_cleaned: number; questions: number; reports: number }; recent_datasets: { id: string; name: string; file_type: string; created_at: string; version_id: string; version_no: number; kind: string; row_count: number; column_count: number; quality_score: number; raw_score: number }[]; activity: Activity[] }
export interface History { analyses: { id: string; dataset_id: string; version_id: string; title: string; params: Choices & { filters: FilterSpec | null }; created_at: string; dataset_name: string }[]; conversations: { id: string; dataset_id: string; version_id: string; title: string; created_at: string; dataset_name: string }[]; activity: Activity[] }
