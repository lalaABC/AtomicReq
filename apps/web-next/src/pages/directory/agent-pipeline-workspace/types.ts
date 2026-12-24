export type AgentDetailTab = 'prompt' | 'skills' | 'tools' | 'rules'
export type SharedDetailTab = 'skills' | 'rules'

export interface PipelineFeedback {
  status: 'success' | 'error'
  title: string
  description?: string
}
