import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import './index.css'

// React StrictMode is intentionally omitted: drei's <Html> portals inside the
// R3F canvas are sensitive to StrictMode's double render/unmount cycle.
createRoot(document.getElementById('root')).render(<App />)
