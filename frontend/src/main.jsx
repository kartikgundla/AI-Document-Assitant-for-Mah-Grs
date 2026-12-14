// Mounts the React root application into the #root DOM element inside index.html.
// Wraps App in React StrictMode to catch side-effect and lifecycle bugs during development.
// Imports index.css so DESIGN.md tokens and base typography apply before rendering.

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
