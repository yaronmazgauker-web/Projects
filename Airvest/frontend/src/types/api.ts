export type MessageRole = 'user' | 'assistant'

export interface HistoryMessage {
  role: MessageRole
  content: string
}

export interface ChatRequest {
  question: string
  history: HistoryMessage[]
  debug?: boolean
}

export interface AnalysisContext {
  analysis_run_id: number
  period_start: string
  period_end: string
  forecast_version: number
  scoring_model_version: string
}

export interface ToolCall {
  name: string
  arguments: Record<string, unknown>
  ok: boolean
  source?: string | null
  context?: AnalysisContext | null
}

export interface TokenUsage {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
}

export interface ResponseTiming {
  generation_seconds?: number
  verification_seconds?: number
  api_setup_seconds?: number
  api_handler_seconds?: number
}

export interface ChatResponse {
  artifacts?: AnalysisArtifact[]
  answer: string
  tool_calls: ToolCall[]
  usage?: TokenUsage
  timing?: ResponseTiming
  coverage_warnings?: string[]
  availability_warnings?: string[]
  metric_availability?: unknown[]
  execution_path?: string
  llm_calls?: number
  resolution?: string
}

export interface ChatMessage extends HistoryMessage {
  id: string
  createdAt: string
  response?: ChatResponse
}
export interface ArtifactRow {
  airport_code: string | null
  airport_name?: string | null
  score: number | null
  coverage_pct: number | null
  confidence_score: number | null
  confidence_level?: string | null
  filtered_rank?: number | null
}
export interface ArtifactPoint { label: string; value: number | null }
export interface AnalysisArtifact {
  kind: 'ranking' | 'comparison' | 'breakdown' | 'confidence' | 'forecast'
  tool: string
  category: string
  context?: AnalysisContext | null
  limitations: string[]
  airport_code?: string
  rows?: ArtifactRow[]
  contributions?: ArtifactPoint[]
  points?: ArtifactPoint[]
}
