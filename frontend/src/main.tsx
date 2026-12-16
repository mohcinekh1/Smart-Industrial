import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import '@fontsource/inter/latin-400.css'
import '@fontsource/inter/latin-500.css'
import '@fontsource/inter/latin-600.css'
import '@fontsource/inter/latin-700.css'
import './design-system/styles.css'
import { App } from './app/App'
import { InstallationProvider } from './app/InstallationContext'
import { SessionProvider } from './app/SessionContext'

createRoot(document.getElementById('root')!).render(
  <StrictMode><BrowserRouter><InstallationProvider><SessionProvider><App /></SessionProvider></InstallationProvider></BrowserRouter></StrictMode>,
)
