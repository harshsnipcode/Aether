import { useRef } from 'react'
import { useFrame } from '@react-three/fiber'

export default function Rover({ offset = 0, radius = 3.1, speed = 0.11, center = [4.4, -0.6] }) {
  const chassis = useRef()
  const wheels = useRef([])

  useFrame(({ clock }) => {
    const t = clock.elapsedTime * speed + offset
    const x = center[0] + Math.cos(t) * radius
    const z = center[1] + Math.sin(t) * radius * 0.72
    if (chassis.current) {
      chassis.current.position.set(x, 0.16 + Math.sin(t * 7) * 0.012, z)
      chassis.current.rotation.y = -t + Math.PI / 2
    }
    wheels.current.forEach((wheel) => {
      if (wheel) wheel.rotation.x -= 0.035
    })
  })

  return (
    <group ref={chassis}>
      <mesh position={[0, 0.16, 0]}>
        <boxGeometry args={[0.7, 0.26, 1.05]} />
        <meshStandardMaterial color="#c8b9a4" metalness={0.5} roughness={0.55} flatShading />
      </mesh>
      <mesh position={[0, 0.34, -0.12]}>
        <boxGeometry args={[0.56, 0.14, 0.55]} />
        <meshStandardMaterial color="#c45c34" metalness={0.35} roughness={0.6} />
      </mesh>
      <mesh position={[0, 0.55, -0.12]}>
        <cylinderGeometry args={[0.025, 0.025, 0.38, 6]} />
        <meshStandardMaterial color="#6d645b" metalness={0.7} roughness={0.4} />
      </mesh>
      <mesh position={[0, 0.76, -0.12]}>
        <boxGeometry args={[0.28, 0.14, 0.18]} />
        <meshStandardMaterial color="#2a3035" emissive="#ffb367" emissiveIntensity={0.35} />
      </mesh>
      <mesh position={[0, 0.33, 0.5]}>
        <boxGeometry args={[0.46, 0.06, 0.14]} />
        <meshStandardMaterial color="#394048" metalness={0.6} roughness={0.4} />
      </mesh>
      {[
        [-0.4, -0.34],
        [0.4, -0.34],
        [-0.4, 0.36],
        [0.4, 0.36],
      ].map(([x, z], i) => (
        <group
          key={i}
          ref={(element) => {
            wheels.current[i] = element
          }}
          position={[x, 0.12, z]}
        >
          <mesh rotation={[0, 0, Math.PI / 2]}>
            <cylinderGeometry args={[0.2, 0.2, 0.14, 10]} />
            <meshStandardMaterial color="#26292c" roughness={0.95} flatShading />
          </mesh>
          <mesh rotation={[0, 0, Math.PI / 2]} position={[0, 0, 0.075]}>
            <cylinderGeometry args={[0.08, 0.08, 0.02, 8]} />
            <meshStandardMaterial color="#9a9086" metalness={0.7} roughness={0.4} />
          </mesh>
        </group>
      ))}
    </group>
  )
}
