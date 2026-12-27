/** 与后端 validate_password_strength 保持一致的客户端提示；服务端仍是最终校验。 */
export function validatePasswordStrength(value: string): string | null {
  if (value.length < 8 || value.length > 128) return '密码长度需为 8-128 位'
  if (/\s/.test(value)) return '密码不能包含空白字符'

  const categories = [
    /[a-z]/.test(value),
    /[A-Z]/.test(value),
    /\d/.test(value),
    /[^A-Za-z0-9]/.test(value),
  ].filter(Boolean).length
  if (categories < 3) return '密码需包含大写字母、小写字母、数字、特殊字符中的至少三种'
  return null
}
