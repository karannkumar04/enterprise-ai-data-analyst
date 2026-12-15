export class ApiError extends Error {
  constructor(message: string, public code: string, public status: number, public extra: Record<string, unknown> = {}) { super(message) }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, init)
  } catch {
    throw new ApiError("The backend isn't responding. Check that it's running.", 'offline', 0)
  }
  const body = await response.json().catch(() => null)
  if (response.ok) return body as T
  if (body?.error) throw new ApiError(body.error.message, body.error.code, response.status, body.error)
  if (Array.isArray(body?.detail)) throw new ApiError(`Check this input: ${body.detail[0]?.msg ?? 'invalid value'}.`, 'invalid', response.status)
  throw new ApiError(response.status >= 500 ? "The backend isn't responding. Check that it's running." : 'The request failed. Try again.', 'http', response.status)
}

export const get = <T,>(path: string) => request<T>(path)
export const post = <T,>(path: string, body: unknown = {}) =>
  request<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
export const upload = <T,>(path: string, form: FormData) => request<T>(path, { method: 'POST', body: form })
