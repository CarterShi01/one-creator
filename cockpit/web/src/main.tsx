import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './ui/styles/index.css'
import App from './App.tsx'
import { ToastHost } from './components/Toast.tsx'
import { QueryClientProvider } from '@tanstack/react-query'
import { queryClient } from './query/client.ts'
import { completeWorkbenchSsoReturn } from './workbench-sso.ts'

if (!completeWorkbenchSsoReturn()) {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      {/* ToastHost wraps the outermost level — the login page needs to be
          able to report feedback like a wrong password too. */}
      <QueryClientProvider client={queryClient}>
        <ToastHost>
          <App />
        </ToastHost>
      </QueryClientProvider>
    </StrictMode>,
  )
}
