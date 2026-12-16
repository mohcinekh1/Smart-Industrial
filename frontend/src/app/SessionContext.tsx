import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { readAdminContext, type AdminContext } from '../services/accounts'
import { InstallationReadError } from '../services/installations'
import { SESSION_EXPIRED } from '../services/session'
import { useInstallation } from './InstallationContext'

type State = { status: 'checking' | 'signed_out' | 'signed_in' | 'unavailable', profile: AdminContext | null }
type SessionContextValue = State & { refresh: () => Promise<void>, clear: () => void }
const Context = createContext<SessionContextValue | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>({ status: 'checking', profile: null })
  const { choose } = useInstallation()
  const chooseRef = useRef(choose); chooseRef.current = choose
  const pending = useRef<AbortController | null>(null)
  const clear = useCallback(() => { pending.current?.abort(); chooseRef.current(null); setState({ status: 'signed_out', profile: null }) }, [])
  const refresh = useCallback(async () => {
    pending.current?.abort(); const controller = new AbortController(); pending.current = controller
    try { const profile = await readAdminContext(controller.signal); if (!controller.signal.aborted) setState({ status: 'signed_in', profile }) }
    catch (cause) {
      if (controller.signal.aborted) return
      if (cause instanceof InstallationReadError && cause.kind === 'unauthenticated') clear()
      else setState({ status: 'unavailable', profile: null })
    }
  }, [clear])
  useEffect(() => { void refresh(); window.addEventListener(SESSION_EXPIRED, clear)
    return () => { pending.current?.abort(); window.removeEventListener(SESSION_EXPIRED, clear) }
  }, [refresh, clear])
  return <Context.Provider value={{ ...state, refresh, clear }}>{children}</Context.Provider>
}
export function useSession() { const value = useContext(Context); if (!value) throw new Error('SessionProvider absent'); return value }
