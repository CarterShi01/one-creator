import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { ToastHost } from './components/Toast.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {/* ToastHost wraps the outermost level — the login page needs to be
        able to report feedback like a wrong password too. */}
    <ToastHost>
      <App />
    </ToastHost>
  </StrictMode>,
)
