export interface EmailSendPayload {
  to: string[]
  subject: string
  content: string
}

export interface EmailSendResult {
  task_count: number
}
