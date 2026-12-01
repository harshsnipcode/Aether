import { useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { Html } from '@react-three/drei'

const SHELL = '#d8d0c2'
const PLATE = '#c45a32'
const DARK = '#20262b'
const AMBER = '#ffb367'

export default function RobotAria({ selected, status, lastDecision, eventSeverity, onSelect }) {
  const bob = useRef()
  const head = useRef()
  const armLeft = useRef()
  const armRight = useRef()
  const ring = useRef()

  const alert = eventSeverity === 'critical' || status === 'ALERT'
  const statusColor = alert ? '#ff6a4d' : status === 'FOCUSED' ? '#f0b86a' : '#6fe3d0'

  useFrame(({ clock }) => {
    const t = clock.elapsedTime
    if (bob.current) bob.current.position.y = Math.sin(t * 1.45) * 0.028
    if (head.current) head.current.rotation.y = Math.sin(t * 0.5) * 0.14
    if (armLeft.current) armLeft.current.rotation.x = Math.sin(t * 1.1) * 0.075
    if (armRight.current) armRight.current.rotation.x = -Math.sin(t * 1.1) * 0.075
    if (ring.current) {
      ring.current.material.opacity = selected
        ? 0.4 + Math.sin(t * 3.2) * 0.22
        : 0.12 + Math.sin(t * 1.5) * 0.04
    }
  })

  return (
    <group
      position={[2.05, 0.07, 1.85]}
      rotation={[0, -0.5, 0]}
      onClick={(event) => {
        event.stopPropagation()
        onSelect?.()
      }}
      onPointerOver={(event) => {
        event.stopPropagation()
        document.body.style.cursor = 'pointer'
      }}
      onPointerOut={() => {
        document.body.style.cursor = 'auto'
      }}
    >
      <group ref={bob}>
        {/* legs */}
        {[-1, 1].map((side) => (
          <group key={side} position={[side * 0.22, 0, 0]}>
            <mesh position={[0, 0.06, 0.05]}>
              <boxGeometry args={[0.26, 0.1, 0.4]} />
              <meshStandardMaterial color={DARK} metalness={0.5} roughness={0.55} />
            </mesh>
            <mesh position={[0, 0.34, 0]}>
              <boxGeometry args={[0.18, 0.44, 0.2]} />
              <meshStandardMaterial color={SHELL} metalness={0.55} roughness={0.5} flatShading />
            </mesh>
            <mesh position={[0, 0.6, 0]}>
              <sphereGeometry args={[0.1, 10, 8]} />
              <meshStandardMaterial color={PLATE} metalness={0.6} roughness={0.4} />
            </mesh>
            <mesh position={[0, 0.86, 0]}>
              <boxGeometry args={[0.22, 0.48, 0.23]} />
              <meshStandardMaterial color={SHELL} metalness={0.5} roughness={0.55} flatShading />
            </mesh>
            <mesh position={[0, 0.86, 0.125]}>
              <boxGeometry args={[0.13, 0.22, 0.03]} />
              <meshStandardMaterial color={PLATE} metalness={0.4} roughness={0.6} />
            </mesh>
          </group>
        ))}

        <mesh position={[0, 1.16, 0]}>
          <boxGeometry args={[0.66, 0.24, 0.36]} />
          <meshStandardMaterial color="#a89d8e" metalness={0.6} roughness={0.5} flatShading />
        </mesh>

        {/* torso */}
        <mesh position={[0, 1.62, 0]}>
          <boxGeometry args={[0.8, 0.74, 0.46]} />
          <meshStandardMaterial color={SHELL} metalness={0.5} roughness={0.5} flatShading />
        </mesh>
        <mesh position={[0, 1.66, 0.245]}>
          <boxGeometry args={[0.5, 0.4, 0.06]} />
          <meshStandardMaterial color={DARK} metalness={0.55} roughness={0.4} />
        </mesh>
        <mesh position={[0, 1.68, 0.285]}>
          <torusGeometry args={[0.115, 0.03, 8, 24]} />
          <meshStandardMaterial color={AMBER} emissive="#ff8c39" emissiveIntensity={alert ? 1.8 : 1} />
        </mesh>
        <mesh position={[0, 1.68, 0.29]}>
          <sphereGeometry args={[0.06, 10, 8]} />
          <meshStandardMaterial color="#fff0d0" emissive={statusColor} emissiveIntensity={1.4} />
        </mesh>
        <mesh position={[0, 1.62, -0.3]}>
          <boxGeometry args={[0.56, 0.56, 0.2]} />
          <meshStandardMaterial color="#8e8375" metalness={0.55} roughness={0.55} flatShading />
        </mesh>
        <mesh position={[-0.18, 1.9, -0.42]}>
          <cylinderGeometry args={[0.02, 0.02, 0.42, 6]} />
          <meshStandardMaterial color="#6c635a" metalness={0.7} roughness={0.4} />
        </mesh>

        {/* arms */}
        {[
          { side: -1, ref: armLeft },
          { side: 1, ref: armRight },
        ].map(({ side, ref }) => (
          <group key={side} ref={ref} position={[side * 0.52, 1.94, 0]} rotation={[0, 0, side * -0.08]}>
            <mesh position={[0, 0, 0]}>
              <sphereGeometry args={[0.16, 12, 10]} />
              <meshStandardMaterial color={PLATE} metalness={0.6} roughness={0.45} />
            </mesh>
            <mesh position={[0, -0.25, 0]}>
              <boxGeometry args={[0.18, 0.46, 0.2]} />
              <meshStandardMaterial color={SHELL} metalness={0.5} roughness={0.55} flatShading />
            </mesh>
            <mesh position={[0, -0.5, 0]}>
              <sphereGeometry args={[0.095, 10, 8]} />
              <meshStandardMaterial color={DARK} metalness={0.6} roughness={0.4} />
            </mesh>
            <mesh position={[0, -0.73, 0]}>
              <boxGeometry args={[0.16, 0.44, 0.18]} />
              <meshStandardMaterial color="#bdb3a4" metalness={0.55} roughness={0.5} flatShading />
            </mesh>
            <mesh position={[0, -0.99, 0.02]}>
              <boxGeometry args={[0.14, 0.14, 0.2]} />
              <meshStandardMaterial color={DARK} metalness={0.5} roughness={0.6} />
            </mesh>
          </group>
        ))}

        {/* head */}
        <group ref={head} position={[0, 2.3, 0]}>
          <mesh position={[0, 0, 0]} scale={[1, 1.12, 1]}>
            <sphereGeometry args={[0.29, 16, 12]} />
            <meshStandardMaterial color={SHELL} metalness={0.5} roughness={0.5} flatShading />
          </mesh>
          <mesh position={[0, 0.01, 0.245]}>
            <boxGeometry args={[0.44, 0.18, 0.09]} />
            <meshStandardMaterial
              color="#141b21"
              metalness={0.7}
              roughness={0.25}
              emissive={AMBER}
              emissiveIntensity={alert ? 0.9 : 0.45}
            />
          </mesh>
          <mesh position={[0, -0.13, 0.23]}>
            <boxGeometry args={[0.34, 0.05, 0.06]} />
            <meshStandardMaterial color={PLATE} metalness={0.5} roughness={0.5} />
          </mesh>
          <mesh position={[0, 0.31, -0.02]}>
            <boxGeometry args={[0.1, 0.2, 0.34]} />
            <meshStandardMaterial color={PLATE} metalness={0.55} roughness={0.45} flatShading />
          </mesh>
          {[-1, 1].map((side) => (
            <mesh key={side} position={[side * 0.29, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[0.075, 0.075, 0.06, 10]} />
              <meshStandardMaterial color={PLATE} metalness={0.65} roughness={0.4} />
            </mesh>
          ))}
          <mesh position={[0.2, 0.32, 0]}>
            <cylinderGeometry args={[0.014, 0.014, 0.3, 6]} />
            <meshStandardMaterial color="#6c635a" metalness={0.7} roughness={0.4} />
          </mesh>
          <mesh position={[0.2, 0.49, 0]}>
            <sphereGeometry args={[0.045, 10, 8]} />
            <meshStandardMaterial color={statusColor} emissive={statusColor} emissiveIntensity={1.4} />
          </mesh>
        </group>
      </group>

      <mesh ref={ring} position={[0, 0.03, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.72, 0.82, 48]} />
        <meshBasicMaterial color={selected ? AMBER : statusColor} transparent opacity={0.2} depthWrite={false} />
      </mesh>

      <Html position={[0, 3.05, 0]} center distanceFactor={9} style={{ pointerEvents: 'none' }}>
        <div className={`robot-tag ${selected ? 'robot-tag--selected' : ''}`}>
          <div className="robot-tag__name">
            <span className="robot-tag__dot" style={{ background: statusColor, boxShadow: `0 0 8px ${statusColor}` }} />
            COMMANDER ARIA
          </div>
          <div className="robot-tag__role">COLONY COMMANDER · {status}</div>
          {lastDecision && <div className="robot-tag__decision">{lastDecision}</div>}
        </div>
      </Html>
    </group>
  )
}
