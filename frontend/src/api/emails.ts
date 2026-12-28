import { request } from '@/api/client'
import type { EmailSendPayload, EmailSendResult } from '@/types/email'

export function sendEmail(payload: EmailSendPayload): Promise<EmailSendResult> {
  return request<EmailSendResult>({ url: '/emails/send', method: 'post', data: payload })
}
