import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listSSOUsers, ssoLogin, type SSOUser } from '../lib/api'
import { useStore } from '../store/chat'

export default function Login() {
  const [users, setUsers] = useState<SSOUser[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const setAuth = useStore((s) => s.setAuth)
  const token = useStore((s) => s.token)
  const navigate = useNavigate()

  useEffect(() => {
    if (token) navigate('/groups')
  }, [token, navigate])

  useEffect(() => {
    listSSOUsers()
      .then(setUsers)
      .catch(() => setError('Failed to load users. Is the API running?'))
      .finally(() => setLoading(false))
  }, [])

  const handleLogin = async (userId: string) => {
    try {
      const resp = await ssoLogin(userId)
      setAuth(resp.token, { id: resp.user_id, username: resp.username })
      navigate('/groups')
    } catch {
      setError('Login failed')
    }
  }

  if (loading) {
    return (
      <div className="flex h-screen items-center justify-center text-gray-500">Loading…</div>
    )
  }

  return (
    <div className="flex h-screen items-center justify-center bg-gray-50">
      <div className="w-full max-w-sm px-4">
        <div className="mb-8 text-center">
          <h1 className="text-2xl font-bold text-gray-900">Messaging</h1>
          <p className="mt-1 text-sm text-gray-500">Click a user to sign in (mock SSO)</p>
        </div>

        {error && (
          <p className="mb-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>
        )}

        <div className="space-y-2">
          {users.map((u) => (
            <button
              key={u.id}
              onClick={() => handleLogin(u.id)}
              className="flex w-full items-center gap-3 rounded-lg border border-gray-200 bg-white px-4 py-3 text-left shadow-sm transition hover:border-indigo-300 hover:bg-indigo-50"
            >
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-sm font-semibold text-indigo-700">
                {u.username[0].toUpperCase()}
              </div>
              <div>
                <p className="font-medium text-gray-900">{u.username}</p>
                <p className="text-sm text-gray-500">{u.email}</p>
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
