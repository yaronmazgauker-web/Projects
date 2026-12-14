import type {
  ChatRequest,
  ChatResponse,
} from '../types/api'

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || '/api'

let accessToken = ""
export function setAccessToken(token: string) { accessToken = token }
export async function login(username: string, password: string): Promise<string> {
  const response = await fetch(`${API_BASE_URL}/auth/login`, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({username,password})})
  if (!response.ok) throw new Error("Login failed")
  return (await response.json()).access_token
}

export async function sendChatMessage(
  request: ChatRequest,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  const response = await fetch(`${API_BASE_URL}/chat`, {
    method: 'POST',

    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${accessToken}`, 
    },

    body: JSON.stringify(request),
    signal,
  })

  if (!response.ok) {
    const errorBody = await response.text()

    throw new Error(
      `Request failed (${response.status}): ${errorBody}`,
    )
  }

  const data: ChatResponse = await response.json()

  if (typeof data.answer !== 'string') {
    throw new Error('Invalid response from Airvest API')
  }

  return data
}