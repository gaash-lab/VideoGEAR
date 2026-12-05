import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

// Self-hosted fonts: Noto Sans (text, as on most benchmark pages) and STIX Two (the law formulas).
import '@fontsource/noto-sans/400.css'
import '@fontsource/noto-sans/400-italic.css'
import '@fontsource/noto-sans/600.css'
import '@fontsource/noto-sans/700.css'
import '@fontsource/sora/400.css'
import '@fontsource/sora/600.css'
import '@fontsource/stix-two-text/400.css'
import '@fontsource/stix-two-text/400-italic.css'
// Courier for numbers (Iram, 2026-12-05): Courier New where the system has it, Courier Prime otherwise.
import '@fontsource/courier-prime/400.css'
import '@fontsource/courier-prime/400-italic.css'
import '@fontsource/courier-prime/700.css'

import './theme/theme.css'
import './styles.css'
import App from './App.jsx'

// Page look (Iram, 2026-12-05): paper-white page, nothing boxed.
document.documentElement.dataset.look = 'open'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
