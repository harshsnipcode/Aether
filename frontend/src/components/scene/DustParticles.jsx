import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'

export default function DustParticles() {
  const points = useRef()
  const { positions, drift } = useMemo(() => {
    let seed = 19
    const rand = () => {
      seed = (seed * 16807) % 2147483647
      return (seed - 1) / 2147483646
    }
    const count = 260
    const positions = new Float32Array(count * 3)
    const drift = new Float32Array(count)
    for (let i = 0; i < count; i += 1) {
      positions[i * 3] = (rand() - 0.5) * 48
      positions[i * 3 + 1] = 0.2 + rand() * 5.5
      positions[i * 3 + 2] = (rand() - 0.5) * 48
      drift[i] = 0.35 + rand() * 0.9
    }
    return { positions, drift }
  }, [])

  useFrame((_, delta) => {
    if (!points.current) return
    const attribute = points.current.geometry.attributes.position
    for (let i = 0; i < drift.length; i += 1) {
      let x = attribute.getX(i) + delta * drift[i]
      if (x > 24) x = -24
      attribute.setX(i, x)
    }
    attribute.needsUpdate = true
  })

  return (
    <points ref={points} frustumCulled={false}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <pointsMaterial
        size={0.055}
        color="#e8a879"
        transparent
        opacity={0.42}
        depthWrite={false}
        sizeAttenuation
      />
    </points>
  )
}
