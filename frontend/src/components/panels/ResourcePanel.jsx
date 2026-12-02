import { useEffect, useRef } from 'react'
import { Droplets, Leaf, ShieldCheck, TrendingDown, TrendingUp, Wheat, Wind, Zap } from 'lucide-react'

const RESOURCES = [
  { key: 'water', label: 'WATER', icon: Droplets, color: '#5bc8e8', note: 'Reserve A / B' },
  { key: 'oxygen', label: 'OXYGEN', icon: Wind, color: '#a7d8e6', note: 'Life support loop' },
  { key: 'food', label: 'FOOD', icon: Wheat, color: '#a8c878', note: 'Hydroponic stock' },
  { key: 'energy', label: 'ENERGY', icon: Zap, color: '#f0b86a', note: 'Grid capacity' },
]

function usePrevious(value) {
  const ref = useRef(null)
  useEffect(() => {
    ref.current = value
  }, [value])
  return ref.current
}

export default function ResourcePanel({ snapshot }) {
  const resources = snapshot?.resources || { water: 0, oxygen: 0, food: 0, energy: 0 }
  const previous = usePrevious(resources)

  return (
    <section className="panel resource-panel">
      <div className="panel__head">
        <div>
          <div className="panel__eyebrow">COLONY SYSTEMS</div>
          <h2 className="panel__title">Resources</h2>
        </div>
        <span className="panel__index">01 / 03</span>
      </div>

      <div className="resource-list">
        {RESOURCES.map(({ key, label, icon: Icon, color, note }) => {
          const value = Number(resources[key] ?? 0)
          const delta = previous ? value - Number(previous[key] ?? value) : 0
          const Trend = delta < -0.005 ? TrendingDown : TrendingUp
          return (
            <div className="resource" key={key}>
              <div className="resource__top">
                <span className="resource__icon" style={{ color }}>
                  <Icon size={19} strokeWidth={1.7} />
                </span>
                <span className="resource__label">{label}</span>
                <span className="resource__value font-mono">{value.toFixed(1)}%</span>
              </div>
              <div className="res-track">
                <div className="res-fill" style={{ width: `${value}%`, background: color }} />
              </div>
              <div className="resource__foot">
                <span>{note}</span>
                {Math.abs(delta) > 0.005 && (
                  <span className={`resource__trend ${delta < 0 ? 'is-down' : 'is-up'}`}>
                    <Trend size={13} /> {Math.abs(delta).toFixed(1)}
                  </span>
                )}
              </div>
            </div>
          )
        })}
      </div>

      <div className="panel__rule" />
      <div className="panel__eyebrow panel__eyebrow--spaced">HABITAT TELEMETRY</div>
      <div className="system-list">
        <div className="system-row">
          <ShieldCheck size={18} />
          <span>Structural integrity</span>
          <b className="font-mono">{(snapshot?.habitat_integrity ?? 0).toFixed(1)}%</b>
        </div>
        <div className="system-row">
          <Leaf size={18} />
          <span>Crew morale</span>
          <b className="font-mono">{(snapshot?.morale ?? 0).toFixed(1)}%</b>
        </div>
        <div className="system-row">
          <Wind size={18} />
          <span>Atmospheric pressure</span>
          <b className="font-mono">{(snapshot?.resources?.oxygen ?? 0) > 50 ? 'STABLE' : 'LOW'}</b>
        </div>
      </div>
    </section>
  )
}
