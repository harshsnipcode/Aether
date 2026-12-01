import { AlertTriangle, ArrowUpRight, CircleDot, Radio, ShieldAlert, Zap } from 'lucide-react'

const KIND_ICON = {
  info: CircleDot,
  warning: AlertTriangle,
  critical: ShieldAlert,
  decision: Radio,
  system: Zap,
}

const EVENT_BUTTONS = [
  { kind: 'dust_storm', label: 'Dust storm' },
  { kind: 'oxygen_leak', label: 'O2 leak' },
  { kind: 'power_surge', label: 'Power surge' },
  { kind: 'supply_drop', label: 'Supply drop' },
]

export default function TimelinePanel({ snapshot, busy, onEvent }) {
  const events = snapshot?.events || []
  const activeStart = snapshot?.active_event?.started_at

  return (
    <section className="panel timeline-panel">
      <div className="timeline-panel__head">
        <div className="timeline-panel__heading">
          <span className="panel__eyebrow">MISSION LOG</span>
          <h2 className="panel__title">Event Timeline</h2>
        </div>
        <div className="event-controls">
          <span className="panel__eyebrow">SIMULATE</span>
          {EVENT_BUTTONS.map((button) => (
            <button key={button.kind} onClick={() => onEvent(button.kind)} disabled={busy}>
              {button.label}
            </button>
          ))}
          <button className="event-controls__clear" onClick={() => onEvent('clear')} disabled={busy}>
            Clear
          </button>
        </div>
      </div>

      <div className="timeline-track">
        <span className="timeline-track__line" />
        {events.slice(0, 9).map((event, index) => {
          const Icon = KIND_ICON[event.kind] || CircleDot
          return (
            <div className={`timeline-node timeline-node--${event.kind}`} key={event.id}>
              <span className="timeline-node__mark"><Icon size={10} /></span>
              <span className="timeline-node__time font-mono">{event.clock}</span>
              <span className="timeline-node__title">{event.title}</span>
              <span className="timeline-node__detail">{event.detail}</span>
              {index === 0 && activeStart === event.clock && <ArrowUpRight size={11} className="timeline-node__current" />}
            </div>
          )
        })}
      </div>
    </section>
  )
}
