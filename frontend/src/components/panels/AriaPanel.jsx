import { useState } from 'react'
import { AlertTriangle, ChevronRight, Radio, Send, ShieldCheck } from 'lucide-react'

const QUICK_PROMPTS = ['Status report', 'Protect the power reserve', 'Prioritize life support']

function AriaPortrait({ alert }) {
  return (
    <svg viewBox="0 0 64 64" className="aria-portrait" aria-label="Commander Aria robot portrait">
      <path d="M12 60 L14 43 Q18 37 26 36 L38 36 Q46 37 50 43 L52 60 Z" fill="#d8d0c2" />
      <path d="M12 60 L14 43 Q18 37 26 36 L38 36 Q46 37 50 43 L52 60 Z" fill="none" stroke="#8a7f70" strokeWidth="1" />
      <path d="M25 45 L39 45 L37 58 L27 58 Z" fill="#20262b" />
      <circle cx="32" cy="51" r="4.5" fill="none" stroke="#ffb367" strokeWidth="1.8" />
      <circle cx="32" cy="51" r="1.6" fill={alert ? '#ff6a4d' : '#6fe3d0'} />
      <rect x="22" y="10" width="20" height="24" rx="8" fill="#d8d0c2" />
      <rect x="24" y="17" width="16" height="8" rx="3" fill="#141b21" />
      <rect x="25" y="18" width="14" height="5" rx="2" fill="#ffb367" opacity="0.65" />
      <rect x="30" y="4" width="4" height="9" fill="#c45a32" />
      <circle cx="45" cy="9" r="2" fill={alert ? '#ff6a4d' : '#6fe3d0'} />
      <path d="M14 40 L8 50 M50 40 L56 50" stroke="#c45a32" strokeWidth="4" strokeLinecap="round" />
    </svg>
  )
}

export default function AriaPanel({ snapshot, health, error, busy, onSend, selected }) {
  const [message, setMessage] = useState('')
  const aria = snapshot?.aria || {}
  const alert = aria.status === 'ALERT'
  const aiError = snapshot?.ai?.error || health?.error || error

  const comms = (snapshot?.events || [])
    .filter((event) => event.kind === 'decision' || event.title === 'Command uplink')
    .slice(0, 5)
    .reverse()

  const submit = (event) => {
    event.preventDefault()
    const text = message.trim()
    if (!text || busy) return
    onSend(text)
    setMessage('')
  }

  return (
    <section className={`panel aria-panel ${selected ? 'aria-panel--selected' : ''}`}>
      <div className="panel__head">
        <div>
          <div className="panel__eyebrow">AI INHABITANT · 01</div>
          <h2 className="panel__title">Command Link</h2>
        </div>
        <span className="panel__index">02 / 03</span>
      </div>

      <div className="aria-identity">
        <AriaPortrait alert={alert} />
        <div className="aria-identity__info">
          <div className="aria-identity__name">{aria.name || 'Commander Aria'}</div>
          <div className="aria-identity__role">{aria.role || 'Colony Commander'}</div>
          <div className={`aria-identity__status ${alert ? 'is-alert' : ''}`}>
            <span className="status-dot" style={{ background: alert ? '#ff6a4d' : aria.status === 'FOCUSED' ? '#f0b86a' : '#6fe3d0' }} />
            {aria.status || 'ONLINE'}
          </div>
        </div>
      </div>

      <div className="decision-card">
        <div className="decision-card__head">
          <span className="panel__eyebrow">MOST RECENT DECISION</span>
          <span className={`priority-chip priority-chip--${aria.last_priority || 'medium'}`}>
            {aria.last_priority || 'medium'}
          </span>
        </div>
        <p className="decision-card__text">{aria.last_decision || 'Awaiting first directive from command.'}</p>
        <div className="decision-card__meta">
          <ShieldCheck size={15} />
          <span>ACTION: {(aria.last_action || 'none').replaceAll('_', ' ').toUpperCase()}</span>
        </div>
        {aria.last_reasoning && <p className="decision-card__reasoning">{aria.last_reasoning}</p>}
      </div>

      <div className="panel__rule" />
      <div className="comms-head">
        <span className="panel__eyebrow panel__eyebrow--spaced">COMMS LOG</span>
        <Radio size={16} />
      </div>
      <div className="comms-log">
        {comms.length === 0 && <div className="comms-empty">No transmissions logged this sol.</div>}
        {comms.map((event) => (
          <div key={event.id} className={`comms-line ${event.title === 'Command uplink' ? 'comms-line--operator' : ''}`}>
            <span className="comms-line__time font-mono">{event.clock}</span>
            <span className="comms-line__speaker">{event.title === 'Command uplink' ? 'CMD' : 'ARIA'}</span>
            <span className="comms-line__text">{event.detail}</span>
          </div>
        ))}
      </div>

      {aiError && (
        <div className="ai-error">
          <AlertTriangle size={17} />
          <span>{aiError}</span>
        </div>
      )}

      <form className="comms-input" onSubmit={submit}>
        <input
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          placeholder="Transmit to Commander Aria…"
          aria-label="Message to Commander Aria"
          maxLength={300}
        />
        <button type="submit" disabled={busy || !message.trim()} aria-label="Send message">
          {busy ? <span className="spinner" /> : <Send size={18} />}
        </button>
      </form>
      <div className="quick-prompts">
        {QUICK_PROMPTS.map((prompt) => (
          <button key={prompt} onClick={() => onSend(prompt)} disabled={busy}>
            {prompt} <ChevronRight size={13} />
          </button>
        ))}
      </div>
    </section>
  )
}
