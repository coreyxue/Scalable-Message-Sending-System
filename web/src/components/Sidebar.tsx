import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useStore } from '../store/chat'
import { listGroups, listSSOUsers, createGroup, joinGroup } from '../lib/api'

export default function Sidebar() {
  const token = useStore((s) => s.token)
  const currentUser = useStore((s) => s.currentUser)
  const groups = useStore((s) => s.groups)
  const myGroupIds = useStore((s) => s.myGroupIds)
  const setGroups = useStore((s) => s.setGroups)
  const users = useStore((s) => s.users)
  const setUsers = useStore((s) => s.setUsers)
  const joinGroupLocal = useStore((s) => s.joinGroupLocal)
  const logout = useStore((s) => s.logout)

  const [tab, setTab] = useState<'groups' | 'people'>('groups')
  const [newGroupName, setNewGroupName] = useState('')
  const [showCreate, setShowCreate] = useState(false)
  const [joining, setJoining] = useState<string | null>(null)
  const navigate = useNavigate()

  useEffect(() => {
    if (!token) return
    listGroups(token).then(setGroups).catch(() => {})
    listSSOUsers()
      .then((all) => setUsers(all))
      .catch(() => {})
  }, [token]) // eslint-disable-line react-hooks/exhaustive-deps

  const isMember = (groupId: string, createdBy: string) =>
    myGroupIds.includes(groupId) || createdBy === currentUser?.id

  const myGroups = groups.filter((g) => isMember(g.id, g.created_by))
  const otherGroups = groups.filter((g) => !isMember(g.id, g.created_by))

  const handleJoin = async (groupId: string) => {
    if (!token) return
    setJoining(groupId)
    try {
      await joinGroup(token, groupId)
      joinGroupLocal(groupId)
      // Refresh groups list to get updated member_count
      listGroups(token).then(setGroups).catch(() => {})
      navigate(`/groups/${groupId}`)
    } finally {
      setJoining(null)
    }
  }

  const handleCreateGroup = async () => {
    if (!token || !newGroupName.trim()) return
    const g = await createGroup(token, newGroupName.trim())
    joinGroupLocal(g.id)
    listGroups(token).then(setGroups).catch(() => {})
    setNewGroupName('')
    setShowCreate(false)
    navigate(`/groups/${g.id}`)
  }

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <div className="flex w-60 shrink-0 flex-col border-r border-gray-200 bg-white">
      {/* Current user */}
      <div className="flex items-center gap-2 border-b border-gray-100 px-3 py-3">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-500 text-xs font-bold text-white">
          {currentUser?.username[0].toUpperCase()}
        </div>
        <span className="flex-1 truncate text-sm font-medium text-gray-900">
          {currentUser?.username}
        </span>
        <button
          onClick={handleLogout}
          className="text-xs text-gray-400 hover:text-gray-600"
          title="Sign out"
        >
          ⏏
        </button>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-gray-100 text-sm">
        {(['groups', 'people'] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`flex-1 py-2 font-medium capitalize transition ${
              tab === t
                ? 'border-b-2 border-indigo-500 text-indigo-600'
                : 'text-gray-500 hover:text-gray-700'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto">
        {tab === 'groups' && (
          <div className="py-2">
            {/* My Groups */}
            <p className="px-4 pt-1 text-[11px] font-semibold uppercase tracking-wider text-gray-400">
              My Groups
            </p>
            {myGroups.length === 0 && (
              <p className="px-4 py-1 text-xs text-gray-400">None yet — join one below!</p>
            )}
            {myGroups.map((g) => (
              <Link
                key={g.id}
                to={`/groups/${g.id}`}
                className="flex items-center gap-2 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
              >
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded bg-indigo-100 text-xs font-semibold text-indigo-600">
                  {g.name[0].toUpperCase()}
                </span>
                <span className="flex-1 truncate">{g.name}</span>
                <span className="text-xs text-gray-400">{g.member_count}</span>
              </Link>
            ))}

            {/* All Groups */}
            {otherGroups.length > 0 && (
              <>
                <p className="mt-2 px-4 text-[11px] font-semibold uppercase tracking-wider text-gray-400">
                  All Groups
                </p>
                {otherGroups.map((g) => (
                  <div
                    key={g.id}
                    className="flex items-center gap-2 px-4 py-2 text-sm text-gray-600"
                  >
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded bg-gray-100 text-xs font-semibold text-gray-500">
                      {g.name[0].toUpperCase()}
                    </span>
                    <span className="flex-1 truncate">{g.name}</span>
                    <button
                      onClick={() => handleJoin(g.id)}
                      disabled={joining === g.id}
                      className="rounded border border-indigo-200 px-2 py-0.5 text-xs text-indigo-600 hover:bg-indigo-50 disabled:opacity-50"
                    >
                      {joining === g.id ? '…' : 'Join'}
                    </button>
                  </div>
                ))}
              </>
            )}

            {/* Create Group */}
            <div className="mt-2 px-3">
              {showCreate ? (
                <div className="flex gap-1">
                  <input
                    value={newGroupName}
                    onChange={(e) => setNewGroupName(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleCreateGroup()}
                    placeholder="Group name"
                    autoFocus
                    className="flex-1 rounded border border-gray-300 px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-indigo-400"
                  />
                  <button
                    onClick={handleCreateGroup}
                    className="rounded bg-indigo-500 px-2 py-1 text-xs text-white hover:bg-indigo-600"
                  >
                    Create
                  </button>
                  <button
                    onClick={() => setShowCreate(false)}
                    className="rounded px-1 text-xs text-gray-400 hover:text-gray-600"
                  >
                    ✕
                  </button>
                </div>
              ) : (
                <button
                  onClick={() => setShowCreate(true)}
                  className="flex w-full items-center gap-1 rounded px-1 py-1.5 text-xs text-gray-400 hover:bg-gray-50 hover:text-gray-600"
                >
                  <span className="text-base leading-none">+</span> New Group
                </button>
              )}
            </div>
          </div>
        )}

        {tab === 'people' && (
          <div className="py-2">
            <p className="px-4 pt-1 text-[11px] font-semibold uppercase tracking-wider text-gray-400">
              Direct Messages
            </p>
            {users.filter((u) => u.id !== currentUser?.id).map((u) => (
              <Link
                key={u.id}
                to={`/dm/${u.id}`}
                className="flex items-center gap-2 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
              >
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gray-200 text-xs font-semibold text-gray-600">
                  {u.username[0].toUpperCase()}
                </div>
                <span className="truncate">{u.username}</span>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
