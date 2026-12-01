import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, ChevronRight, Radio, Send, ShieldCheck, UserRound } from 'lucide-react'

const QUICK = {
  aria: ['Status report', 'Protect power reserve', 'Prioritize life support'],
  marcus: ['Inspect power grid', 'Repair critical systems', 'Reroute power safely'],
  elena: ['Lab status report', 'Analyze current anomaly', 'Dispatch rover for survey'],
  david: ['Medical status report', 'Stabilize oxygen systems', 'Check crew wellbeing'],
  nova: ['Resource status report', 'Conserve food reserves', 'Balance water and power'],
}

function Portrait({ accent, alert }) {
  return (
    <svg viewBox="0 0 64 64" className="aria-portrait" aria-label="Agent portrait">
      <path d="M12 60 L14 43 Q18 37 26 36 L38 36 Q46 37 50 43 L52 60 Z" fill="#d8d0c2" />
      <rect x="22" y="10" width="20" height="24" rx="8" fill="#d8d0c2" />
      <rect x="24" y="17" width="16" height="8" rx="3" fill="#141b21" />
      <rect x="25" y="18" width="14" height="5" rx="2" fill={accent} opacity="0.7" />
      <path d="M25 45 L39 45 L37 58 L27 58 Z" fill="#20262b" />
      <circle cx="32" cy="51" r="4.2" fill="none" stroke={accent} strokeWidth="1.8" />
      <circle cx="32" cy="51" r="1.6" fill={alert ? '#ff6a4d' : '#6fe3d0'} />
      <circle cx="45" cy="9" r="2" fill={alert ? '#ff6a4d' : accent} />
    </svg>
  )
}

export default function AgentPanel({ snapshot, health, error, busy, busyAgentId, selectedAgentId, onSelectAgent, onSend }) {
  const [message, setMessage] = useState('')
  const [pendingAgentId, setPendingAgentId] = useState(null)
  const agents = snapshot?.agents || []
  const selected = agents.find((a) => a.id === selectedAgentId) || agents[0] || null

  useEffect(() => {
    if (!selectedAgentId && agents[0]) onSelectAgent(agents[0].id)
  }, [agents, selectedAgentId, onSelectAgent])

  useEffect(() => {
    if (busy !== 'message') setPendingAgentId(null)
  }, [busy])

  const comms = useMemo(() => {
    if (!selected) return []
    return (snapshot?.events || [])
      .filter((e) => e.title === selected.name || e.title === `Command → ${selected.name}`)
      .slice(0, 5)
      .reverse()
  }, [snapshot?.events, selected])

  const aiError = snapshot?.ai?.error || health?.error || error
  const accent = { aria: '#ffb367', marcus: '#7ec8ff', elena: '#b79cff', david: '#76e4a2', nova: '#ffd36e' }[selected?.id] || '#ffb367'
  const alert = selected?.status === 'ALERT'
  const selectedBusy = busy === 'message' && (busyAgentId === selected?.id || pendingAgentId === selected?.id || selected?.status === 'BUSY')
  const controlsLocked = busy === 'message' || busy === 'event'

  const submit = async (e) => {
    e.preventDefault()
    const text = message.trim()
    if (!text || !selected || controlsLocked) return
    setPendingAgentId(selected.id)
    setMessage('')
    await onSend(selected.id, text)
  }

  return (
    <section className="panel aria-panel">
      <div className="panel__head">
        <div>
          <div className="panel__eyebrow">AI INHABITANTS · 05</div>
          <h2 className="panel__title">Agent Network</h2>
        </div>
        <span className="panel__index">02 / 03</span>
      </div>

      <div className="agent-roster">
        {agents.map((agent) => (
          <button
            key={agent.id}
            className={`agent-chip ${selected?.id === agent.id ? 'is-selected' : ''}`}
            onClick={() => onSelectAgent(agent.id)}
            style={{ '--agent-accent': ({ aria: '#ffb367', marcus: '#7ec8ff', elena: '#b79cff', david: '#76e4a2', nova: '#ffd36e' }[agent.id] || '#ffb367') }}
          >
            <span className="status-dot" style={{ background: agent.status === 'ALERT' ? '#ff6a4d' : agent.status === 'BUSY' || agent.status === 'FOCUSED' ? '#f0b86a' : '#6fe3d0' }} />
            <span>{agent.name.split(' ')[0]}</span>
          </button>
        ))}
      </div>

      {!selected && (
        <div className="ai-error"><AlertTriangle size={13} /><span>Waiting for colony agent state from backend…</span></div>
      )}

      {selected && (
        <>
          <div className="aria-identity">
            <Portrait accent={accent} alert={alert} />
            <div className="aria-identity__info">
              <div className="aria-identity__name">{selected.name}</div>
              <div className="aria-identity__role">{selected.role}</div>
              <div className={`aria-identity__status ${alert ? 'is-alert' : ''}`}>
                <span className="status-dot" style={{ background: alert ? '#ff6a4d' : selected.status === 'BUSY' || selected.status === 'FOCUSED' ? '#f0b86a' : '#6fe3d0' }} />
                {selectedBusy ? 'BUSY · LOCAL INFERENCE' : `${selected.status} · ${selected.area}`}
              </div>
            </div>
          </div>

          <div className="decision-card">
            <div className="decision-card__head">
              <span className="panel__eyebrow">RECENT ACTIVITY</span>
              <span className={`priority-chip priority-chip--${selected.last_priority || 'medium'}`}>{selected.last_priority || 'medium'}</span>
            </div>
            <p className="decision-card__text">{selected.last_message || 'Awaiting first directive from command.'}</p>
            <div className="decision-card__meta">
              <ShieldCheck size={11} />
              <span>ACTION: {(selected.last_action || 'none').replaceAll('_', ' ').toUpperCase()}</span>
            </div>
            {selected.last_reasoning && <p className="decision-card__reasoning">{selected.last_reasoning}</p>}
          </div>

          <div className="panel__rule" />
          <div className="comms-head">
            <span className="panel__eyebrow panel__eyebrow--spaced">MEMORY / COMMS</span>
            <Radio size={12} />
          </div>
          <div className="comms-log">
            {comms.length === 0 && (selected.memory_summary || []).length === 0 && <div className="comms-empty">No transmissions logged for this agent.</div>}
            {comms.map((event) => (
              <div key={event.id} className={`comms-line ${event.title.startsWith('Command') ? 'comms-line--operator' : ''}`}>
                <span className="comms-line__time font-mono">{event.clock}</span>
                <span className="comms-line__speaker">{event.title.startsWith('Command') ? 'CMD' : selected.name.split(' ')[0].toUpperCase()}</span>
                <span className="comms-line__text">{event.detail}</span>
              </div>
            ))}
            {comms.length === 0 && (selected.memory_summary || []).slice().reverse().map((m, i) => (
              <div key={i} className="comms-line"><span className="comms-line__speaker"><UserRound size={10} /></span><span className="comms-line__text">{m}</span></div>
            ))}
          </div>

          {aiError && (
            <div className="ai-error">
              <AlertTriangle size={13} />
              <span>{aiError}</span>
            </div>
          )}

          <form className="comms-input" onSubmit={submit}>
            <input
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder={selectedBusy ? `${selected.name} is processing on local Ollama…` : `Transmit to ${selected.name}…`}
              aria-label={`Message to ${selected.name}`}
              maxLength={300}
              disabled={controlsLocked}
            />
            <button type="submit" disabled={controlsLocked || !message.trim()} aria-label="Send message">
              {selectedBusy ? <span className="spinner" /> : <Send size={14} />}
            </button>
          </form>
          {selectedBusy && <div className="ai-wait">Local model inference in progress. This can take up to a minute on qwen3.5:4b.</div>}
          <div className="quick-prompts">
            {(QUICK[selected.id] || QUICK.aria).map((prompt) => (
              <button
                key={prompt}
                onClick={async () => { setPendingAgentId(selected.id); await onSend(selected.id, prompt) }}
                disabled={controlsLocked}
              >
                {prompt} <ChevronRight size={10} />
              </button>
            ))}
          </div>
        </>
      )}
    </section>
  )
}
