import { useEffect, useRef } from 'react'
import MessageBubble from './MessageBubble'
import type { Message } from '../lib/api'

interface Props {
  messages: Message[]
  currentUserId: string
  showSenders: boolean // true for group chats
  onLoadMore?: () => void // called when user scrolls to top
  hasMore?: boolean
  loading?: boolean
}

export default function MessageList({
  messages,
  currentUserId,
  showSenders,
  onLoadMore,
  hasMore,
  loading,
}: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const prevScrollHeight = useRef(0)

  // Scroll to bottom when new messages arrive (but not when loading older ones)
  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    // If we're already near the bottom, scroll to new message
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    if (distFromBottom < 200) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [messages.length])

  // After prepending older messages, preserve scroll position
  useEffect(() => {
    const el = containerRef.current
    if (!el || !prevScrollHeight.current) return
    el.scrollTop = el.scrollHeight - prevScrollHeight.current
    prevScrollHeight.current = 0
  })

  const handleScroll = () => {
    const el = containerRef.current
    if (!el || !hasMore || loading) return
    if (el.scrollTop < 80) {
      prevScrollHeight.current = el.scrollHeight
      onLoadMore?.()
    }
  }

  return (
    <div
      ref={containerRef}
      onScroll={handleScroll}
      className="flex flex-1 flex-col overflow-y-auto px-4 py-3"
    >
      {loading && (
        <p className="mb-2 text-center text-xs text-gray-400">Loading older messages…</p>
      )}
      {messages.length === 0 && !loading && (
        <p className="m-auto text-sm text-gray-400">No messages yet. Say hello!</p>
      )}
      {messages.map((msg) => (
        <MessageBubble
          key={msg.id}
          message={msg}
          isOwn={msg.sender_id === currentUserId}
          showSender={showSenders}
        />
      ))}
      <div ref={bottomRef} />
    </div>
  )
}
