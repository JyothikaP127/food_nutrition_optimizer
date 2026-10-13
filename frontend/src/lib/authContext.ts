// Shared auth context and hook (the provider is in auth.tsx). See auth.tsx for what is and isn't kept client-side.
import { createContext, useContext } from 'react'

export type AuthState =
  | { status: 'loading' }
  | { status: 'signedOut' }
  | { status: 'signedIn'; email: string; csrf: string }

export type AuthContextValue = {
  state: AuthState
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string) => Promise<string>
  logout: () => Promise<void>
  deleteAccount: (password: string) => Promise<void>
  /** Call after a request answered 401 (session expired or revoked elsewhere). */
  sessionExpired: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside <AuthProvider>')
  return value
}
