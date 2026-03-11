// WebSocket singleton — one connection per browser tab, shared across all views.

export type WsMessage =
  | {
      type: 'message'
      id: string
      session_id: string
      sender_id: string
      sender_username: string
      body: string
      msg_type: 'text' | 'image' | 'file'
      created_at: string
      statuses: Array<{ user_id: string; status: 'sent' | 'delivered' | 'read' }>
    }
  | { type: 'ack'; msg_id: string; session_id: string; body: string; msg_type: 'text' | 'image' | 'file' }
  | { type: 'status'; session_id: string; msg_id: string; user_id: string; status: string }
  | { type: 'error'; code: string }

type Handler = (msg: WsMessage) => void

class ChatSocket {
  private ws: WebSocket | null = null
  private token: string | null = null
  private handlers = new Set<Handler>()
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null

  connect(token: string) {
    this.token = token
    this.open()
  }

  disconnect() {
    this.token = null
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer)
    this.ws?.close()
    this.ws = null
  }

  send(data: object) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data))
    }
  }

  // Returns unsubscribe function
  subscribe(handler: Handler): () => void {
    this.handlers.add(handler)
    return () => this.handlers.delete(handler)
  }

  get connected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN
  }

  private open() {
    if (!this.token) return
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const url = `${proto}//${window.location.host}/ws?token=${this.token}`
    this.ws = new WebSocket(url)

    this.ws.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data) as WsMessage
        this.handlers.forEach((h) => h(data))
      } catch {
        // ignore malformed frames
      }
    }

    this.ws.onclose = () => {
      if (this.token) {
        // Reconnect after 3s
        this.reconnectTimer = setTimeout(() => this.open(), 3000)
      }
    }

    this.ws.onerror = () => this.ws?.close()
  }
}

export const socket = new ChatSocket()
