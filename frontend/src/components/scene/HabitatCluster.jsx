import { useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { Html } from '@react-three/drei'
import * as THREE from 'three'

function AlertHalo({ radius = 2.5 }) {
  const material = useRef()
  useFrame(({ clock }) => {
    if (material.current) {
      material.current.opacity = 0.24 + Math.sin(clock.elapsedTime * 4.2) * 0.18
    }
  })
  return (
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.05, 0]}>
      <ringGeometry args={[radius, radius + 0.14, 48]} />
      <meshBasicMaterial
        ref={material}
        color="#ff5c45"
        transparent
        opacity={0.35}
        side={THREE.DoubleSide}
        depthWrite={false}
      />
    </mesh>
  )
}

function Beacon({ alert }) {
  const material = useRef()
  useFrame(({ clock }) => {
    if (material.current) {
      material.current.emissiveIntensity = 0.5 + Math.max(0, Math.sin(clock.elapsedTime * 2.4)) * 1.5
    }
  })
  return (
    <mesh position={[0, 4.65, 0]}>
      <sphereGeometry args={[0.13, 10, 8]} />
      <meshStandardMaterial
        ref={material}
        color={alert ? '#ff6a4d' : '#ffc078'}
        emissive={alert ? '#ff3d24' : '#ff9a3d'}
        emissiveIntensity={1}
      />
    </mesh>
  )
}

export function CommandHabitat({ alert }) {
  return (
    <group
      position={[0, 0, -1.6]}
      onPointerOver={() => (document.body.style.cursor = 'pointer')}
      onPointerOut={() => (document.body.style.cursor = 'auto')}
    >
      <mesh position={[0, 0.16, 0]}>
        <cylinderGeometry args={[2.25, 2.42, 0.32, 20]} />
        <meshStandardMaterial color="#3b3431" metalness={0.55} roughness={0.7} />
      </mesh>
      <mesh position={[0, 0.32, 0]}>
        <sphereGeometry args={[1.95, 20, 12, 0, Math.PI * 2, 0, Math.PI / 2]} />
        <meshStandardMaterial
          color={alert ? '#d99684' : '#cfc5b5'}
          metalness={0.35}
          roughness={0.55}
          flatShading
          emissive={alert ? '#5b1308' : '#000000'}
          emissiveIntensity={alert ? 0.55 : 0}
        />
      </mesh>
      <mesh position={[0, 0.35, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <torusGeometry args={[2.0, 0.075, 8, 40]} />
        <meshStandardMaterial color="#95806e" metalness={0.7} roughness={0.4} />
      </mesh>
      <mesh position={[0, 1.02, 1.77]}>
        <boxGeometry args={[1.35, 0.32, 0.12]} />
        <meshStandardMaterial
          color="#ffc07a"
          emissive="#ff9a4d"
          emissiveIntensity={alert ? 1.6 : 0.85}
        />
      </mesh>
      <mesh position={[0, 0.64, 2.18]}>
        <boxGeometry args={[0.82, 0.98, 0.36]} />
        <meshStandardMaterial color="#6d6056" metalness={0.6} roughness={0.5} />
      </mesh>
      <mesh position={[0, 0.75, 2.38]}>
        <boxGeometry args={[0.5, 0.5, 0.04]} />
        <meshStandardMaterial color="#1e2429" emissive="#ffb367" emissiveIntensity={0.35} />
      </mesh>
      {[-1, 1].map((side) => (
        <group key={side} position={[side * 2.35, 0, 0.4]}>
          <mesh position={[0, 0.42, 0]}>
            <cylinderGeometry args={[0.52, 0.6, 0.85, 12]} />
            <meshStandardMaterial color="#8b7f72" metalness={0.5} roughness={0.6} flatShading />
          </mesh>
          <mesh position={[0, 0.87, 0]}>
            <cylinderGeometry args={[0.54, 0.54, 0.08, 12]} />
            <meshStandardMaterial color="#3b3431" metalness={0.6} roughness={0.5} />
          </mesh>
        </group>
      ))}
      {alert && <AlertHalo radius={2.85} />}
    </group>
  )
}

export function ResearchModule({ alert }) {
  return (
    <group position={[-5.6, 0, -3.6]} rotation={[0, 0.32, 0]}>
      <mesh position={[0, 0.55, 0]}>
        <boxGeometry args={[3.1, 1.1, 1.7]} />
        <meshStandardMaterial color="#8e8579" metalness={0.45} roughness={0.6} flatShading />
      </mesh>
      <mesh position={[0, 1.17, 0]}>
        <boxGeometry args={[2.9, 0.12, 1.55]} />
        <meshStandardMaterial color="#3a3430" metalness={0.6} roughness={0.5} />
      </mesh>
      <mesh position={[-0.7, 0.68, 0.88]}>
        <boxGeometry args={[1.1, 0.34, 0.06]} />
        <meshStandardMaterial color="#9ad5d0" emissive="#4ac2b4" emissiveIntensity={0.7} />
      </mesh>
      {[-1, 1].map((side) => (
        <mesh key={side} position={[side * 1.75, 0.6, -0.3]}>
          <cylinderGeometry args={[0.42, 0.42, 1.3, 12]} />
          <meshStandardMaterial color="#b3aa9c" metalness={0.55} roughness={0.45} />
        </mesh>
      ))}
      <mesh position={[0.9, 1.62, -0.4]}>
        <cylinderGeometry args={[0.03, 0.03, 0.9, 6]} />
        <meshStandardMaterial color="#5b534b" metalness={0.7} roughness={0.4} />
      </mesh>
      {alert && <AlertHalo radius={2.1} />}
      <Html position={[0, 2.05, 0]} center distanceFactor={11} style={{ pointerEvents: 'none' }}>
        <div className="facility-tag">RESEARCH · LAB-02</div>
      </Html>
    </group>
  )
}

export function SolarArray({ alert }) {
  const panels = Array.from({ length: 6 }, (_, i) => ({
    x: ((i % 3) - 1) * 1.45,
    z: (Math.floor(i / 3) - 0.5) * 1.6,
  }))
  return (
    <group position={[5.5, 0, -2.7]} rotation={[0, -0.25, 0]}>
      <mesh position={[0, 0.08, 0]}>
        <boxGeometry args={[5.2, 0.16, 3.8]} />
        <meshStandardMaterial color="#413832" roughness={0.9} />
      </mesh>
      {panels.map((panel, i) => (
        <group key={i} position={[panel.x, 0.55, panel.z]} rotation={[-0.42, 0, 0]}>
          <mesh>
            <boxGeometry args={[1.28, 0.045, 0.86]} />
            <meshStandardMaterial
              color="#1b2b4a"
              metalness={0.6}
              roughness={0.35}
              emissive="#0b1630"
              emissiveIntensity={alert ? 0.1 : 0.45}
            />
          </mesh>
          <mesh position={[0, -0.045, 0]}>
            <boxGeometry args={[1.32, 0.025, 0.9]} />
            <meshStandardMaterial color="#8b8378" metalness={0.8} roughness={0.4} />
          </mesh>
        </group>
      ))}
      {alert && <AlertHalo radius={3.0} />}
      <Html position={[0, 1.65, 0]} center distanceFactor={11} style={{ pointerEvents: 'none' }}>
        <div className="facility-tag">SOLAR ARRAY · PWR-04</div>
      </Html>
    </group>
  )
}

export function CommsTower({ alert }) {
  return (
    <group position={[8.6, 0, -7.2]}>
      <mesh position={[0, 0.12, 0]}>
        <cylinderGeometry args={[1.05, 1.25, 0.24, 16]} />
        <meshStandardMaterial color="#413832" metalness={0.5} roughness={0.7} />
      </mesh>
      <mesh position={[0, 2.3, 0]}>
        <cylinderGeometry args={[0.08, 0.17, 4.4, 8]} />
        <meshStandardMaterial color="#a89c8d" metalness={0.75} roughness={0.4} />
      </mesh>
      {[1.2, 2.3, 3.4].map((y) => (
        <mesh key={y} position={[0, y, 0]} rotation={[0, Math.PI / 4, 0]}>
          <boxGeometry args={[1.05, 0.06, 0.06]} />
          <meshStandardMaterial color="#8c8073" metalness={0.7} roughness={0.45} />
        </mesh>
      ))}
      <mesh position={[0.42, 4.28, 0]} rotation={[0, 0, -0.45]}>
        <sphereGeometry args={[0.78, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2]} />
        <meshStandardMaterial color="#c9c2b5" side={THREE.DoubleSide} metalness={0.5} roughness={0.5} />
      </mesh>
      <mesh position={[0.42, 4.28, 0]} rotation={[0, 0, -0.45]}>
        <cylinderGeometry args={[0.03, 0.03, 0.75, 6]} />
        <meshStandardMaterial color="#6f655b" metalness={0.7} roughness={0.4} />
      </mesh>
      <Beacon alert={alert} />
      {alert && <AlertHalo radius={1.45} />}
      <Html position={[0, 5.25, 0]} center distanceFactor={11} style={{ pointerEvents: 'none' }}>
        <div className="facility-tag">UPLINK · COM-07</div>
      </Html>
    </group>
  )
}

export function Greenhouse({ alert }) {
  return (
    <group position={[-6.6, 0, 2.7]} rotation={[0, -0.3, 0]}>
      <mesh position={[0, 0.12, 0]}>
        <cylinderGeometry args={[1.85, 1.95, 0.24, 16]} />
        <meshStandardMaterial color="#3d3630" metalness={0.5} roughness={0.7} />
      </mesh>
      <mesh position={[0, 0.72, 0]}>
        <cylinderGeometry args={[1.6, 1.7, 1.1, 16, 1, true]} />
        <meshStandardMaterial
          color="#6f9b7d"
          metalness={0.2}
          roughness={0.35}
          transparent
          opacity={0.62}
          emissive="#2f6b48"
          emissiveIntensity={alert ? 0.6 : 0.25}
          side={THREE.DoubleSide}
        />
      </mesh>
      <mesh position={[0, 1.32, 0]}>
        <sphereGeometry args={[1.6, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2]} />
        <meshStandardMaterial color="#9a9186" metalness={0.45} roughness={0.5} flatShading transparent opacity={0.9} />
      </mesh>
      {alert && <AlertHalo radius={2.1} />}
      <Html position={[0, 2.0, 0]} center distanceFactor={11} style={{ pointerEvents: 'none' }}>
        <div className="facility-tag">GREENHOUSE · BIO-03</div>
      </Html>
    </group>
  )
}
