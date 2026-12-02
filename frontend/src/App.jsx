import { useState } from 'react'
import { Crosshair, MousePointer2, TriangleAlert } from 'lucide-react'
import MarsScene from './components/scene/MarsScene.jsx'
import TopBar from './components/panels/TopBar.jsx'
import ResourcePanel from './components/panels/ResourcePanel.jsx'
import AgentPanel from './components/panels/AgentPanel.jsx'
import TimelinePanel from './components/panels/TimelinePanel.jsx'
import { useSimulation } from './hooks/useSimulation.js'

export default function App() {
  const { snapshot, health, busy, busyAgentId, error, sendMessage, triggerEvent, advance, setError } = useSimulation()
  const [selectedAgentId, setSelectedAgentId] = useState('aria')
  const event = snapshot?.active_event

  return (
    <div className="aether-shell">
      <TopBar snapshot={snapshot} health={health} busy={busy} onAdvance={advance} />

      <div className="aether-grid">
        <aside className="panel-column panel-column--left">
          <ResourcePanel snapshot={snapshot} />
        </aside>

        <main className="viewport">
          <MarsScene
            snapshot={snapshot}
            selectedAgentId={selectedAgentId}
            onSelectAgent={setSelectedAgentId}
          />

          <div className="viewport__hud viewport__hud--tl">
            <div className="hud-live"><span className="hud-live__dot" /> LIVE FEED · CAM 01</div>
            <div className="hud-sub">SECTOR 07 // AETHER BASE</div>
          </div>
          <div className="viewport__hud viewport__hud--tr">
            <Crosshair size={17} />
            <span className="font-mono">LAT 18.65°N · LON 226.2°E</span>
          </div>
          <div className="viewport__hud viewport__hud--bl">
            <MousePointer2 size={15} /> DRAG TO ORBIT · SCROLL TO ZOOM · SELECT AN INHABITANT
          </div>

          {event && event.severity !== 'info' && (
            <div className={`viewport__alert viewport__alert--${event.severity}`}>
              <TriangleAlert size={17} />
              <span>{event.title}</span>
              <span className="viewport__alert__facility">{event.facility?.toUpperCase()}</span>
            </div>
          )}

          {!snapshot && (
            <div className="viewport__loading">
              <div className="viewport__loading-mark">A</div>
              <span>ESTABLISHING COLONY UPLINK…</span>
            </div>
          )}
        </main>

        <aside className="panel-column panel-column--right">
          <AgentPanel
            snapshot={snapshot}
            health={health}
            error={error}
            busy={busy}
            busyAgentId={busyAgentId}
            selectedAgentId={selectedAgentId}
            onSelectAgent={setSelectedAgentId}
            onSend={sendMessage}
          />
        </aside>
      </div>

      <div className="aether-bottom">
        <TimelinePanel snapshot={snapshot} busy={busy} onEvent={triggerEvent} />
      </div>

      {error && (
        <div className="global-error" role="alert">
          <TriangleAlert size={18} />
          <span>{error}</span>
          <button onClick={() => setError(null)}>DISMISS</button>
        </div>
      )}
    </div>
  )
}
