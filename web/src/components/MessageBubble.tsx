import type { Message } from '../lib/api'

interface Props {
  message: Message
  isOwn: boolean
  showSender: boolean // true in group chats
}

// Derive the "worst" status across all recipients:
// read > delivered > sent
function aggregateStatus(
  statuses: Message['statuses'],
): 'sent' | 'delivered' | 'read' | null {
  if (statuses.length === 0) return 'sent'
  const levels = { sent: 0, delivered: 1, read: 2 }
  let min: 'sent' | 'delivered' | 'read' = 'read'
  for (const s of statuses) {
    const status = s.status as 'sent' | 'delivered' | 'read'
    if (levels[status] < levels[min]) min = status
  }
  return min
}

function StatusTicks({ status }: { status: 'sent' | 'delivered' | 'read' | null }) {
  if (!status || status === 'sent') {
    return <span className="text-gray-400 text-xs">✓</span>
  }
  if (status === 'delivered') {
    return <span className="text-gray-400 text-xs">✓✓</span>
  }
  // read
  return <span className="text-blue-400 text-xs">✓✓</span>
}

function formatTime(iso: string): string {
  const d = new Date(iso)
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

export default function MessageBubble({ message, isOwn, showSender }: Props) {
  const status = isOwn ? aggregateStatus(message.statuses) : null

  return (
    <div className={`flex mb-1 ${isOwn ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[70%] ${isOwn ? 'items-end' : 'items-start'} flex flex-col`}>
        {showSender && !isOwn && (
          <span className="mb-0.5 ml-1 text-xs font-medium text-indigo-600">
            {message.sender_username}
          </span>
        )}
        <div
          className={`rounded-2xl px-3 py-2 text-sm leading-relaxed ${
            isOwn
              ? 'rounded-tr-sm bg-indigo-500 text-white'
              : 'rounded-tl-sm bg-white text-gray-800 shadow-sm border border-gray-100'
          }`}
        >
          {message.body}
        </div>
        <div className={`mt-0.5 flex items-center gap-1 px-1 ${isOwn ? 'flex-row-reverse' : ''}`}>
          <span className="text-xs text-gray-400">{formatTime(message.created_at)}</span>
          {isOwn && <StatusTicks status={status} />}
        </div>
      </div>
    </div>
  )
}
