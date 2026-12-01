import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { Html } from '@react-three/drei'
import * as THREE from 'three'

const DARK = '#20262b'

function statusColor(status, alert) {
  if (alert || status === 'ALERT') return '#ff6a4d'
  if (status === 'BUSY' || status === 'FOCUSED') return '#f0b86a'
  return '#6fe3d0'
}

export default function RobotInhabitant({
  agent,
  selected,
  activeEvent,
  onSelect,
}) {
  const group = useRef()
  const bob = useRef()
  const head = useRef()
  const leftArm = useRef()
  const rightArm = useRef()
  const ring = useRef()
  const base = useMemo(() => new THREE.Vector3(...agent.position), [agent.position])

  const alert = activeEvent?.facility && agent.focusFacilities?.includes(activeEvent.facility) && activeEvent.severity !== 'info'
  const color = statusColor(agent.status, alert)
  const accent = agent.accent || '#ffb367'
  const shell = agent.shell || '#d8d0c2'
  const plate = agent.plate || '#8e8375'

  useFrame(({ clock }) => {
    const t = clock.elapsedTime * (agent.speed || 0.35) + (agent.phase || 0)
    const wander = agent.wander || 0.35
    if (group.current) {
      group.current.position.x = base.x + Math.sin(t) * wander
      group.current.position.z = base.z + Math.cos(t * 0.85) * wander * 0.7
      group.current.rotation.y = agent.facing + Math.sin(t * 0.7) * 0.35
    }
    if (bob.current) bob.current.position.y = Math.sin(clock.elapsedTime * 1.5 + (agent.phase || 0)) * 0.03
    if (head.current) head.current.rotation.y = Math.sin(clock.elapsedTime * 0.7 + (agent.phase || 0)) * 0.18
    if (leftArm.current) leftArm.current.rotation.x = Math.sin(clock.elapsedTime * 1.2 + (agent.phase || 0)) * 0.1
    if (rightArm.current) rightArm.current.rotation.x = -Math.sin(clock.elapsedTime * 1.2 + (agent.phase || 0)) * 0.1
    if (ring.current) {
      ring.current.material.opacity = selected ? 0.5 + Math.sin(clock.elapsedTime * 3) * 0.2 : 0.12 + Math.sin(clock.elapsedTime * 1.4) * 0.04
    }
  })

  return (
    <group
      ref={group}
      position={agent.position}
      onClick={(e) => {
        e.stopPropagation()
        onSelect?.(agent.id)
      }}
      onPointerOver={(e) => {
        e.stopPropagation()
        document.body.style.cursor = 'pointer'
      }}
      onPointerOut={() => {
        document.body.style.cursor = 'auto'
      }}
    >
      <group ref={bob}>
        {[-1, 1].map((side) => (
          <group key={side} position={[side * 0.2, 0, 0]}>
            <mesh position={[0, 0.06, 0.04]}><boxGeometry args={[0.24, 0.1, 0.36]} /><meshStandardMaterial color={DARK} metalness={0.5} roughness={0.55} /></mesh>
            <mesh position={[0, 0.33, 0]}><boxGeometry args={[0.16, 0.42, 0.18]} /><meshStandardMaterial color={shell} metalness={0.5} roughness={0.55} flatShading /></mesh>
            <mesh position={[0, 0.58, 0]}><sphereGeometry args={[0.09, 8, 8]} /><meshStandardMaterial color={plate} metalness={0.6} roughness={0.4} /></mesh>
            <mesh position={[0, 0.83, 0]}><boxGeometry args={[0.2, 0.44, 0.2]} /><meshStandardMaterial color={shell} metalness={0.5} roughness={0.55} flatShading /></mesh>
          </group>
        ))}

        <mesh position={[0, 1.12, 0]}><boxGeometry args={[0.62, 0.22, 0.34]} /><meshStandardMaterial color={plate} metalness={0.55} roughness={0.5} flatShading /></mesh>
        <mesh position={[0, 1.56, 0]}><boxGeometry args={[agent.torso?.[0] || 0.74, agent.torso?.[1] || 0.7, agent.torso?.[2] || 0.42]} /><meshStandardMaterial color={shell} metalness={0.5} roughness={0.5} flatShading /></mesh>
        <mesh position={[0, 1.58, 0.225]}><boxGeometry args={[0.46, 0.34, 0.05]} /><meshStandardMaterial color={DARK} metalness={0.55} roughness={0.4} /></mesh>
        <mesh position={[0, 1.58, 0.255]}><torusGeometry args={[0.1, 0.025, 8, 20]} /><meshStandardMaterial color={accent} emissive={accent} emissiveIntensity={alert ? 1.7 : 0.9} /></mesh>
        <mesh position={[0, 1.58, 0.26]}><sphereGeometry args={[0.05, 8, 8]} /><meshStandardMaterial color="#fff0d0" emissive={color} emissiveIntensity={1.3} /></mesh>

        {/* role accessory */}
        {agent.accessory === 'wrench' && (
          <group position={[0.48, 1.3, -0.1]} rotation={[0.2, 0, 0.9]}>
            <mesh><boxGeometry args={[0.08, 0.5, 0.06]} /><meshStandardMaterial color="#7a848d" metalness={0.8} roughness={0.3} /></mesh>
            <mesh position={[0, 0.28, 0]}><boxGeometry args={[0.18, 0.12, 0.08]} /><meshStandardMaterial color="#7a848d" metalness={0.8} roughness={0.3} /></mesh>
          </group>
        )}
        {agent.accessory === 'scanner' && (
          <group position={[0.45, 1.35, 0.05]} rotation={[0, -0.4, 0.3]}>
            <mesh><boxGeometry args={[0.14, 0.22, 0.08]} /><meshStandardMaterial color="#515a73" metalness={0.6} roughness={0.35} /></mesh>
            <mesh position={[0, 0.14, 0]}><sphereGeometry args={[0.05, 8, 8]} /><meshStandardMaterial color={accent} emissive={accent} emissiveIntensity={1.2} /></mesh>
          </group>
        )}
        {agent.accessory === 'medkit' && (
          <mesh position={[0, 1.34, -0.27]}><boxGeometry args={[0.28, 0.2, 0.12]} /><meshStandardMaterial color="#dce7de" metalness={0.2} roughness={0.7} /></mesh>
        )}
        {agent.accessory === 'tablet' && (
          <group position={[0.42, 1.42, 0.2]} rotation={[-0.2, -0.5, 0]}>
            <mesh><boxGeometry args={[0.22, 0.28, 0.03]} /><meshStandardMaterial color="#33404b" metalness={0.5} roughness={0.4} /></mesh>
            <mesh position={[0, 0, 0.018]}><boxGeometry args={[0.18, 0.22, 0.01]} /><meshStandardMaterial color={accent} emissive={accent} emissiveIntensity={0.5} /></mesh>
          </group>
        )}

        {[
          { side: -1, ref: leftArm },
          { side: 1, ref: rightArm },
        ].map(({ side, ref }) => (
          <group key={side} ref={ref} position={[side * 0.48, 1.86, 0]} rotation={[0, 0, side * -0.08]}>
            <mesh><sphereGeometry args={[0.14, 10, 8]} /><meshStandardMaterial color={plate} metalness={0.6} roughness={0.45} /></mesh>
            <mesh position={[0, -0.23, 0]}><boxGeometry args={[0.16, 0.42, 0.18]} /><meshStandardMaterial color={shell} metalness={0.5} roughness={0.55} flatShading /></mesh>
            <mesh position={[0, -0.46, 0]}><sphereGeometry args={[0.085, 8, 8]} /><meshStandardMaterial color={DARK} metalness={0.6} roughness={0.4} /></mesh>
            <mesh position={[0, -0.68, 0]}><boxGeometry args={[0.14, 0.4, 0.16]} /><meshStandardMaterial color="#bdb3a4" metalness={0.55} roughness={0.5} flatShading /></mesh>
          </group>
        ))}

        <group ref={head} position={[0, 2.22, 0]}>
          <mesh scale={[1, 1.08, 1]}><sphereGeometry args={[agent.headScale || 0.27, 14, 12]} /><meshStandardMaterial color={shell} metalness={0.5} roughness={0.5} flatShading /></mesh>
          <mesh position={[0, 0.02, 0.23]}><boxGeometry args={[0.4, 0.15, 0.08]} /><meshStandardMaterial color="#141b21" emissive={accent} emissiveIntensity={alert ? 0.9 : 0.35} /></mesh>
          <mesh position={[0, 0.29, -0.02]}><boxGeometry args={[agent.crest?.[0] || 0.08, agent.crest?.[1] || 0.16, agent.crest?.[2] || 0.28]} /><meshStandardMaterial color={plate} flatShading /></mesh>
          <mesh position={[0.18, 0.43, 0]}><sphereGeometry args={[0.04, 8, 8]} /><meshStandardMaterial color={color} emissive={color} emissiveIntensity={1.4} /></mesh>
        </group>
      </group>

      <mesh ref={ring} position={[0, 0.03, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.62, 0.72, 40]} />
        <meshBasicMaterial color={selected ? accent : color} transparent opacity={0.2} depthWrite={false} />
      </mesh>

      {(selected || agent.alwaysLabel) && (
        <Html position={[0, 2.95, 0]} center distanceFactor={10} style={{ pointerEvents: 'none' }}>
          <div className={`robot-tag ${selected ? 'robot-tag--selected' : ''}`}>
            <div className="robot-tag__name">
              <span className="robot-tag__dot" style={{ background: color, boxShadow: `0 0 8px ${color}` }} />
              {agent.name.toUpperCase()}
            </div>
            <div className="robot-tag__role">{agent.role.toUpperCase()} · {agent.status || 'ONLINE'}</div>
            {selected && agent.lastMessage && <div className="robot-tag__decision">{agent.lastMessage}</div>}
          </div>
        </Html>
      )}
    </group>
  )
}
