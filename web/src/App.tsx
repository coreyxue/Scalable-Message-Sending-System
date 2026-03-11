import { useEffect } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { useStore } from './store/chat'
import { socket } from './lib/socket'
import Login from './pages/Login'
import Groups from './pages/Groups'
import GroupChat from './pages/GroupChat'
import DirectMessage from './pages/DirectMessage'
import Sidebar from './components/Sidebar'

function Layout() {
  const token = useStore((s) => s.token)
  const currentUser = useStore((s) => s.currentUser)
  const appendMessage = useStore((s) => s.appendMessage)
  const updateStatus = useStore((s) => s.updateStatus)

  // Connect WebSocket when logged in
  useEffect(() => {
    if (!token) return
    socket.connect(token)
    return () => socket.disconnect()
  }, [token])

  // Global WebSocket dispatch into store
  useEffect(() => {
    return socket.subscribe((msg) => {
      if (msg.type === 'ack') {
        // Optimistically show the sender's own message immediately
        appendMessage(msg.session_id, {
          id: msg.msg_id,
          sender_id: currentUser!.id,
          sender_username: currentUser!.username,
          body: msg.body,
          type: msg.msg_type,
          created_at: new Date().toISOString(),
          statuses: [],
        })
      } else if (msg.type === 'message') {
        appendMessage(msg.session_id, {
          id: msg.id,
          sender_id: msg.sender_id,
          sender_username: msg.sender_username,
          body: msg.body,
          type: msg.msg_type,
          created_at: msg.created_at,
          statuses: msg.statuses,
        })
        // Auto-acknowledge delivery
        socket.send({ type: 'delivered', session_id: msg.session_id, msg_id: msg.id })
      } else if (msg.type === 'status') {
        updateStatus(msg.session_id, msg.msg_id, msg.user_id, msg.status)
      }
    })
  }, [appendMessage, updateStatus])

  return (
    <div className="flex h-screen overflow-hidden bg-gray-50">
      <Sidebar />
      <main className="flex flex-1 overflow-hidden">
        <Routes>
          <Route index element={<Groups />} />
          <Route path="groups" element={<Groups />} />
          <Route path="groups/:id" element={<GroupChat />} />
          <Route path="dm/:userId" element={<DirectMessage />} />
        </Routes>
      </main>
    </div>
  )
}

function RequireAuth({ children }: { children: React.ReactNode }) {
  const token = useStore((s) => s.token)
  return token ? <>{children}</> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        path="/*"
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      />
    </Routes>
  )
}
