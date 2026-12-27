import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { api, setUnauthorizedHandler } from './api.js'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined)

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null))
    let active = true
    api.me().then((me) => { if (active) setUser(me) }).catch(() => { if (active) setUser(null) })
    return () => { active = false }
  }, [])

  const value = useMemo(() => ({
    user,
    async login(email, password) {
      const me = await api.login({ email, password })
      setUser(me)
      return me
    },
    async register(email, password) {
      const me = await api.register({ email, password })
      setUser(me)
      return me
    },
    async logout() {
      try {
        await api.logout()
      } finally {
        setUser(null)
      }
    },
  }), [user])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}

export function safeNext(value) {
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//')) return '/'
  return value
}
