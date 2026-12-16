import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { readInstallation, type Installation } from '../services/installations'

type ContextValue = { installation: Installation | null, checking: boolean, choose: (value: Installation | null) => void }
const Context = createContext<ContextValue | null>(null)
const storageKey = 'siip-selected-installation-id'
function storedId(): string | null { try { return sessionStorage.getItem(storageKey) } catch { return null } }
function saveId(id: string | null) { try { if (id) sessionStorage.setItem(storageKey, id); else sessionStorage.removeItem(storageKey) } catch { /* navigation remains usable */ } }

export function InstallationProvider({ children }: { children: ReactNode }) {
  const [initialId] = useState(storedId)
  const [installation, setInstallation] = useState<Installation | null>(null)
  const [checking, setChecking] = useState(Boolean(initialId))
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    if (!initialId || revision !== 0) return
    const controller = new AbortController()
    readInstallation(initialId, controller.signal).then(setInstallation).catch(() => {
      if (!controller.signal.aborted) saveId(null)
    }).finally(() => { if (!controller.signal.aborted) setChecking(false) })
    return () => controller.abort()
  }, [initialId, revision])
  function choose(value: Installation | null) { setRevision(current => current + 1); setChecking(false); setInstallation(value); saveId(value?.id ?? null) }
  return <Context.Provider value={{ installation, checking, choose }}>{children}</Context.Provider>
}
export function useInstallation() {
  const value = useContext(Context)
  if (!value) throw new Error('InstallationProvider absent')
  return value
}
