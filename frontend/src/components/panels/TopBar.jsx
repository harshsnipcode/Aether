import { FastForward, Radio, Satellite } from 'lucide-react'

export default function TopBar({ snapshot, health, busy, onAdvance }) {
  const status = (snapshot?.status || 'NOMINAL').toLowerCase()
  const aiOnline = health?.ollama_available && health?.model_available
  const aiLabel = aiOnline ? 'AI LINK · LOCAL' : health ? 'AI LINK · OFFLINE' : 'AI LINK · CHECKING'
  const event = snapshot?.active_event

  return (
    <header className="topbar">
      <div className="topbar__identity">
        <svg viewBox="0 0 34 34" className="brand-mark" aria-hidden="true">
          <path d="M17 2.5 31 28.5H3L17 2.5Z" fill="none" stroke="currentColor" strokeWidth="1.3" />
          <path d="M17 9.5 25.5 25H8.5L17 9.5Z" fill="none" stroke="currentColor" strokeWidth="0.7" opacity="0.6" />
          <circle cx="17" cy="20" r="3.2" fill="currentColor" />
          <path d="M17 2.5V12" stroke="currentColor" strokeWidth="1" opacity="0.7" />
        </svg>
        <div>
          <div className="brand-name">AETHER</div>
          <div className="brand-sub">MARS COLONY COMMAND</div>
        </div>
      </div>

      <div className="topbar__center">
        <span className={`status-pill status-pill--${status}`}>
          <span className="status-pill__dot" />
          {snapshot?.status || 'NOMINAL'}
        </span>
        <span className="topbar__divider" />
        <div className="topbar__metric">
          <span className="topbar__metric-label">MISSION CLOCK</span>
          <span className="topbar__metric-value font-mono">
            SOL {String(snapshot?.sol ?? 14).padStart(3, '0')} · {snapshot?.clock || '06:42'}
          </span>
        </div>
        {event && (
          <>
            <span className="topbar__divider" />
            <span className={`event-chip event-chip--${event.severity}`}>
              <Radio size={12} /> {event.title}
            </span>
          </>
        )}
      </div>

      <div className="topbar__actions">
        <div className={`ai-link ${aiOnline ? 'ai-link--online' : 'ai-link--offline'}`} title={health?.error || 'Local AI link'}>
          <Satellite size={13} />
          <span className="ai-link__text">{aiLabel}</span>
          <span className="ai-link__model">{health?.model || 'qwen3.5:4b'}</span>
        </div>
        <button className="time-jump" onClick={onAdvance} disabled={busy} title="Advance simulation by one minute">
          <FastForward size={13} /> ADVANCE
        </button>
      </div>
    </header>
  )
}
