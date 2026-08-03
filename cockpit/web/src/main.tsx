import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { ToastHost } from './components/Toast.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {/* ToastHost 包在最外层:登录页也要能报"密码错了"这类反馈 */}
    <ToastHost>
      <App />
    </ToastHost>
  </StrictMode>,
)
