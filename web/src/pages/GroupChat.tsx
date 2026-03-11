import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useStore } from '../store/chat'
import { getMessages, listGroupMembers, type Member } from '../lib/api'
import { socket } from '../lib/socket'
import MessageList from '../components/MessageList'
import MessageInput from '../components/MessageInput'

export default function GroupChat() {
  const { id: groupId } = useParams<{ id: string }>()
  const token = useStore((s) => s.token)!
  const currentUser = useStore((s) => s.currentUser)!
  const groups = useStore((s) => s.groups)
  const messages = useStore((s) => (groupId ? (s.messages[groupId] ?? []) : []))
  const setMessages = useStore((s) => s.setMessages)
  const prependMessages = useStore((s) => s.prependMessages)

  const [members, setMembers] = useState<Member[]>([])
  const [loadingOlder, setLoadingOlder] = useState(false)
  const [hasMore, setHasMore] = useState(true)
  const initialized = useRef<string | null>(null)

  const group = groups.find((g) => g.id === groupId)

  // Load initial history + members when groupId changes
  useEffect(() => {
    if (!groupId || initialized.current === groupId) return
    initialized.current = groupId

    getMessages(token, groupId)
      .then((msgs) => {
        setMessages(groupId, msgs)
        setHasMore(msgs.length === 50)
      })
      .catch(() => {})

    listGroupMembers(token, groupId)
      .then(setMembers)
      .catch(() => {})
  }, [groupId, token, setMessages])

  // Mark messages as read when this chat is active
  useEffect(() => {
    if (!groupId || messages.length === 0) return
    const lastId = messages[messages.length - 1].id
    socket.send({ type: 'read', session_id: groupId, up_to_msg_id: lastId })
  }, [groupId, messages.length]) // eslint-disable-line react-hooks/exhaustive-deps

  const handleLoadMore = async () => {
    if (!groupId || loadingOlder || !hasMore) return
    const oldest = messages[0]
    if (!oldest) return
    setLoadingOlder(true)
    try {
      const older = await getMessages(token, groupId, 50, oldest.id)
      if (older.length === 0) {
        setHasMore(false)
      } else {
        prependMessages(groupId, older)
        setHasMore(older.length === 50)
      }
    } finally {
      setLoadingOlder(false)
    }
  }

  const handleSend = (body: string) => {
    if (!groupId) return
    socket.send({ type: 'message', session_id: groupId, body })
  }

  const memberCount = members.length || group?.member_count

  return (
    <div className="flex flex-1 flex-col overflow-hidden">
      {/* Header */}
      <div className="flex items-center gap-3 border-b border-gray-200 bg-white px-4 py-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-full bg-indigo-100 text-sm font-bold text-indigo-600">
          {group?.name[0].toUpperCase() ?? '#'}
        </div>
        <div>
          <p className="font-semibold text-gray-900">{group?.name ?? groupId}</p>
          {memberCount != null && (
            <p className="text-xs text-gray-400">{memberCount} members</p>
          )}
        </div>
      </div>

      <MessageList
        messages={messages}
        currentUserId={currentUser.id}
        showSenders={true}
        onLoadMore={handleLoadMore}
        hasMore={hasMore}
        loading={loadingOlder}
      />

      <MessageInput onSend={handleSend} />
    </div>
  )
}
