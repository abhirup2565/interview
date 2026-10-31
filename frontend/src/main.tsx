import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

// Global styles first: they declare Tailwind's layer order before any component CSS loads.
import '@/styles/globals.css'
import App from '@/app/App'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
