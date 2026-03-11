import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useStore } from '../store/chat'
import { getMessages, getOrCreateDirectSession } from '../lib/api'
import { socket } from '../lib/socket'
import MessageList from '../components/MessageList'
import MessageInput from '../components/MessageInput'

export default function DirectMessage() {
  const { userId: otherUserId } = useParams<{ userId: string }>()
  const token = useStore((s) => s.token)!
  const currentUser = useStore((s) => s.currentUser)!
  const setMessages = useStore((s) => s.setMessages)
  const prependMessages = useStore((s) => s.prependMessages)
  const otherUser = useStore((s) => s.users.find((u) => u.id === otherUserId) ?? null)

  const [sessionId, setSessionId] = useState<string | null>(null)
  const [loadingOlder, setLoadingOlder] = useState(false)
  const [hasMore, setHasMore] = useState(true)
  const initialized = useRef<string | null>(null)

  // Get or create DM session + load history
  useEffect(() => {
    if (!otherUserId || initialized.current === otherUserId) return
    initialized.current = otherUserId

    getOrCreateDirectSession(token, otherUserId)
      .then(({ session_id }) => {
        setSessionId(session_id)
        return getMessages(token, session_id).then((msgs) => {
          setMessages(session_id, msgs)
          setHasMore(msgs.length === 50)
        })
      })
      .catch(() => {})
  }, [otherUserId, token, setMessages])

  // Re-derive messages when sessionId resolves (useStore selector needs it)
  const storeMessages = useStore((s) =>
    sessionId ? (s.messages[sessionId] ?? []) : [],
  )

  // Mark as read when viewing
  useEffect(() => {
    if (!sessionId || storeMessages.length === 0) return
    const lastId = storeMessages[storeMessages.length - 1].id
    socket.send({ type: 'read', session_id: sessionId, up_to_msg_id: lastId })
  }, [sessionId, storeMessages.length]) // eslint-disable-line react-hooks/exhaustive-deps

  const handleLoadMore = async () => {
    if (!sessionId || loadingOlder || !hasMore) return
    const oldest = storeMessages[0]
    if (!oldest) return
    setLoadingOlder(true)
    try {
      const older = await getMessages(token, sessionId, 50, oldest.id)
      if (older.length === 0) {
        setHasMore(false)
      } else {
        prependMessages(sessionId, older)
        setHasMore(older.length === 50)
      }
    } finally {
      setLoadingOlder(false)
    }
  }

  const handleSend = (body: string) => {
    if (!sessionId) return
    socket.send({ type: 'message', session_id: sessionId, body })
  }

  return (
    <div className="flex flex-1 flex-col overflow-hidden">
      {/* Header */}
      <div className="flex items-center gap-3 border-b border-gray-200 bg-white px-4 py-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-full bg-gray-200 text-sm font-bold text-gray-600">
          {otherUser?.username[0].toUpperCase() ?? '?'}
        </div>
        <div>
          <p className="font-semibold text-gray-900">
            {otherUser?.username ?? otherUserId}
          </p>
          <p className="text-xs text-gray-400">Direct message</p>
        </div>
      </div>

      <MessageList
        messages={storeMessages}
        currentUserId={currentUser.id}
        showSenders={false}
        onLoadMore={handleLoadMore}
        hasMore={hasMore}
        loading={loadingOlder}
      />

      <MessageInput onSend={handleSend} disabled={!sessionId} />
    </div>
  )
}
