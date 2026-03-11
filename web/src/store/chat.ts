import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { Group, Message, SSOUser } from '../lib/api'

export type { Group, Message, SSOUser }

export interface CurrentUser {
  id: string
  username: string
}

interface State {
  token: string | null
  currentUser: CurrentUser | null
  myGroupIds: string[]
  groups: Group[]
  users: SSOUser[]
  // messages keyed by sessionId, stored oldest-first for display
  messages: Record<string, Message[]>

  setAuth: (token: string, user: CurrentUser) => void
  logout: () => void
  setGroups: (groups: Group[]) => void
  setUsers: (users: SSOUser[]) => void
  joinGroupLocal: (groupId: string) => void
  setMessages: (sessionId: string, msgs: Message[]) => void
  prependMessages: (sessionId: string, msgs: Message[]) => void
  appendMessage: (sessionId: string, msg: Message) => void
  updateStatus: (sessionId: string, msgId: string, userId: string, status: string) => void
}

export const useStore = create<State>()(
  persist(
    (set) => ({
      token: null,
      currentUser: null,
      myGroupIds: [],
      groups: [],
      users: [],
      messages: {},

      setAuth: (token, user) => set({ token, currentUser: user }),

      logout: () =>
        set({ token: null, currentUser: null, myGroupIds: [], messages: {}, groups: [], users: [] }),

      setGroups: (groups) => set({ groups }),

      setUsers: (users) => set({ users }),

      joinGroupLocal: (groupId) =>
        set((s) => ({
          myGroupIds: s.myGroupIds.includes(groupId)
            ? s.myGroupIds
            : [...s.myGroupIds, groupId],
        })),

      // API returns newest-first; reverse so store is oldest-first
      setMessages: (sessionId, msgs) =>
        set((s) => ({
          messages: { ...s.messages, [sessionId]: [...msgs].reverse() },
        })),

      // Older page loaded at top — also arrives newest-first from API
      prependMessages: (sessionId, msgs) =>
        set((s) => ({
          messages: {
            ...s.messages,
            [sessionId]: [...[...msgs].reverse(), ...(s.messages[sessionId] ?? [])],
          },
        })),

      appendMessage: (sessionId, msg) =>
        set((s) => {
          const existing = s.messages[sessionId] ?? []
          if (existing.some((m) => m.id === msg.id)) return {}
          return {
            messages: {
              ...s.messages,
              [sessionId]: [...existing, msg],
            },
          }
        }),

      updateStatus: (sessionId, msgId, userId, status) =>
        set((s) => {
          const msgs = s.messages[sessionId]
          if (!msgs) return {}
          return {
            messages: {
              ...s.messages,
              [sessionId]: msgs.map((m) =>
                m.id === msgId
                  ? {
                      ...m,
                      statuses: [
                        ...m.statuses.filter((st) => st.user_id !== userId),
                        { user_id: userId, status: status as 'sent' | 'delivered' | 'read' },
                      ],
                    }
                  : m,
              ),
            },
          }
        }),
    }),
    {
      name: 'chat-storage',
      // Only persist auth + membership; messages are ephemeral
      partialize: (s) => ({
        token: s.token,
        currentUser: s.currentUser,
        myGroupIds: s.myGroupIds,
      }),
    },
  ),
)
