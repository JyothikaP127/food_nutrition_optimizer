// Signed-in state for the whole app.
//
// The session itself lives in an httpOnly cookie that JavaScript can't read. What the app keeps, in React state
// only (never localStorage/sessionStorage), is the signed-in email and the CSRF token from /api/auth/me, which must
// accompany every state-changing request. Reloading the page simply asks /api/auth/me again.
// The server is always authoritative: hiding account-only UI here is convenience, not protection.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import * as api from './api'
import { AuthContext, type AuthState } from './authContext'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    api
      .getMe(controller.signal)
      .then((me) => setState({ status: 'signedIn', email: me.email, csrf: me.csrf_token }))
      .catch((error: unknown) => {
        if (!api.isAbortError(error)) setState({ status: 'signedOut' }) // 401, or the service is unreachable
      })
    return () => controller.abort()
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const me = await api.login(email, password)
    setState({ status: 'signedIn', email: me.email, csrf: me.csrf_token })
  }, [])

  const register = useCallback(async (email: string, password: string) => (await api.register(email, password)).detail, [])

  const logout = useCallback(async () => {
    if (state.status === 'signedIn') {
      try {
        await api.logout(state.csrf)
      } catch (error) {
        // Already signed out on the server (401) is fine; anything else is reported.
        if (!(error instanceof api.ApiError && error.status === 401)) throw error
      }
    }
    setState({ status: 'signedOut' })
  }, [state])

  const deleteAccount = useCallback(
    async (password: string) => {
      if (state.status !== 'signedIn') return
      await api.deleteAccount(password, state.csrf)
      setState({ status: 'signedOut' })
    },
    [state],
  )

  const sessionExpired = useCallback(() => setState({ status: 'signedOut' }), [])

  const value = useMemo(
    () => ({ state, login, register, logout, deleteAccount, sessionExpired }),
    [state, login, register, logout, deleteAccount, sessionExpired],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
