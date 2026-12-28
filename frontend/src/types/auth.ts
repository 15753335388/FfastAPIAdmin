export interface LoginPayload {
  username: string
  password: string
  captcha_id?: string
  captcha_code?: string
}

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: 'bearer'
  expires_in: number
  must_change_password: boolean
}

export interface CaptchaResponse {
  captcha_id: string
  image: string
  expires_in: number
}

export interface ChangePasswordPayload {
  old_password: string
  new_password: string
}
