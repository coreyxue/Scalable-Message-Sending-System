const BASE = '/api'

function authHeaders(token: string): Record<string, string> {
  return {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${token}`,
  }
}

async function ok(r: Response): Promise<Response> {
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`)
  return r
}

export interface SSOUser {
  id: string
  username: string
  email: string
}

export interface LoginResponse {
  token: string
  user_id: string
  username: string
}

export interface Group {
  id: string
  name: string
  created_by: string
  created_by_username: string
  member_count: number
}

export interface Member {
  id: string
  username: string
  email: string
  joined_at: string
}

export interface Message {
  id: string
  sender_id: string
  sender_username: string
  body: string
  type: 'text' | 'image' | 'file'
  created_at: string
  statuses: Array<{ user_id: string; status: 'sent' | 'delivered' | 'read' }>
}

export async function listSSOUsers(): Promise<SSOUser[]> {
  return (await ok(await fetch(`${BASE}/sso/users`))).json()
}

export async function ssoLogin(userId: string): Promise<LoginResponse> {
  return (
    await ok(
      await fetch(`${BASE}/sso/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId }),
      }),
    )
  ).json()
}

export async function listGroups(token: string): Promise<Group[]> {
  return (await ok(await fetch(`${BASE}/groups`, { headers: authHeaders(token) }))).json()
}

export async function createGroup(token: string, name: string): Promise<{ id: string; name: string }> {
  return (
    await ok(
      await fetch(`${BASE}/groups`, {
        method: 'POST',
        headers: authHeaders(token),
        body: JSON.stringify({ name }),
      }),
    )
  ).json()
}

export async function joinGroup(token: string, groupId: string): Promise<void> {
  await ok(
    await fetch(`${BASE}/groups/${groupId}/join`, {
      method: 'POST',
      headers: authHeaders(token),
    }),
  )
}

export async function listGroupMembers(token: string, groupId: string): Promise<Member[]> {
  return (
    await ok(await fetch(`${BASE}/groups/${groupId}/members`, { headers: authHeaders(token) }))
  ).json()
}

export async function getOrCreateDirectSession(
  token: string,
  otherUserId: string,
): Promise<{ session_id: string; created: boolean }> {
  return (
    await ok(
      await fetch(`${BASE}/sessions/direct`, {
        method: 'POST',
        headers: authHeaders(token),
        body: JSON.stringify({ other_user_id: otherUserId }),
      }),
    )
  ).json()
}

export async function getMessages(
  token: string,
  sessionId: string,
  limit = 50,
  before?: string,
): Promise<Message[]> {
  const params = new URLSearchParams({ limit: String(limit) })
  if (before) params.set('before', before)
  return (
    await ok(
      await fetch(`${BASE}/sessions/${sessionId}/messages?${params}`, {
        headers: authHeaders(token),
      }),
    )
  ).json()
}
