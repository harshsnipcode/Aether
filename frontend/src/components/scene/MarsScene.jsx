import { Component, Suspense, useMemo, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { Html, OrbitControls } from '@react-three/drei'
import Terrain from './Terrain.jsx'
import DustParticles from './DustParticles.jsx'
import {
  CommsTower,
  CommandHabitat,
  Greenhouse,
  ResearchModule,
  SolarArray,
} from './HabitatCluster.jsx'
import Rover from './Rover.jsx'
import RobotInhabitant from './RobotInhabitant.jsx'
import SceneFallback from './SceneFallback.jsx'

function supportsWebGL() {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(
      window.WebGLRenderingContext &&
        (canvas.getContext('webgl2') || canvas.getContext('webgl')),
    )
  } catch {
    return false
  }
}

class SceneErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { failed: false }
  }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error) {
    console.warn('[AETHER] 3D scene disabled:', error)
  }

  render() {
    if (this.state.failed) return this.props.fallback
    return this.props.children
  }
}

const AGENT_VISUALS = {
  aria: {
    id: 'aria', name: 'Commander Aria', role: 'Colony Commander', area: 'Central Command Habitat',
    position: [1.8, 0.07, 1.2], facing: -0.6, wander: 0.28, speed: 0.32, phase: 0,
    accent: '#ffb367', shell: '#d8d0c2', plate: '#c45a32', accessory: 'tablet',
    focusFacilities: ['habitat', 'power', 'comms', 'oxygen', 'water', 'food'], alwaysLabel: true,
  },
  marcus: {
    id: 'marcus', name: 'Marcus', role: 'Chief Engineer', area: 'Engineering / Power Infrastructure',
    position: [4.6, 0.07, -1.9], facing: 0.4, wander: 0.45, speed: 0.42, phase: 1.2,
    accent: '#7ec8ff', shell: '#cfd8de', plate: '#5f7788', accessory: 'wrench', torso: [0.82, 0.72, 0.46],
    focusFacilities: ['power', 'habitat', 'rover', 'comms'],
  },
  elena: {
    id: 'elena', name: 'Elena', role: 'Research Scientist', area: 'Research Laboratory',
    position: [-4.9, 0.07, -2.9], facing: 2.4, wander: 0.36, speed: 0.3, phase: 2.1,
    accent: '#b79cff', shell: '#ddd6ea', plate: '#7562a0', accessory: 'scanner', headScale: 0.29, crest: [0.12, 0.12, 0.34],
    focusFacilities: ['lab', 'comms', 'rover'],
  },
  david: {
    id: 'david', name: 'David', role: 'Medical Officer', area: 'Medical Habitat',
    position: [-1.8, 0.07, 0.8], facing: 1.2, wander: 0.3, speed: 0.28, phase: 3.1,
    accent: '#76e4a2', shell: '#d8e6dc', plate: '#5f9074', accessory: 'medkit', torso: [0.72, 0.68, 0.42],
    focusFacilities: ['habitat', 'oxygen', 'water'],
  },
  nova: {
    id: 'nova', name: 'Nova', role: 'Resource Manager', area: 'Energy & Resource Infrastructure',
    position: [-5.7, 0.07, 3.3], facing: -1.8, wander: 0.42, speed: 0.36, phase: 4.2,
    accent: '#ffd36e', shell: '#e5dcc7', plate: '#9a8450', accessory: 'tablet', crest: [0.16, 0.1, 0.22],
    focusFacilities: ['greenhouse', 'water', 'food', 'power'],
  },
}

export default function MarsScene({ snapshot, selectedAgentId, onSelectAgent }) {
  const [webglAvailable] = useState(supportsWebGL)
  const facility = snapshot?.active_event?.facility ?? 'none'
  const activeEvent = snapshot?.active_event

  const inhabitants = useMemo(() => {
    const byId = new Map((snapshot?.agents || []).map((a) => [a.id, a]))
    return Object.values(AGENT_VISUALS).map((visual) => {
      const live = byId.get(visual.id)
      return {
        ...visual,
        status: live?.status || 'ONLINE',
        lastMessage: live?.last_message || '',
      }
    })
  }, [snapshot?.agents])

  if (!webglAvailable) return <SceneFallback reason="WebGL is not available in this browser" />

  return (
    <SceneErrorBoundary fallback={<SceneFallback reason="3D renderer could not start" />}>
      <Canvas
        dpr={[1, 1.5]}
        gl={{ antialias: true, powerPreference: 'high-performance', alpha: false }}
        camera={{ position: [7.8, 6.2, 13.8], fov: 43, near: 0.1, far: 170 }}
      >
        <color attach="background" args={['#0d0908']} />
        <fog attach="fog" args={['#381a14', 26, 76]} />
        <ambientLight intensity={0.62} color="#ffd9c0" />
        <hemisphereLight args={['#ffb98a', '#2a0f0a', 0.5]} />
        <directionalLight position={[10, 15, 7]} intensity={2.2} color="#ffd1a1" />
        <directionalLight position={[-12, 6, -10]} intensity={0.38} color="#8aa8ff" />
        <pointLight position={[0, 2.2, -1.4]} intensity={2.4} distance={7} color="#ff9f5e" />
        <Suspense fallback={null}>
          <Terrain />
          <CommandHabitat alert={facility === 'habitat' || facility === 'oxygen'} />
          <ResearchModule alert={facility === 'lab'} />
          <SolarArray alert={facility === 'power'} />
          <CommsTower alert={facility === 'comms'} />
          <Greenhouse alert={facility === 'food' || facility === 'water'} />
          <Rover offset={0} />
          <Rover offset={2.7} radius={2.4} speed={0.08} center={[-2.4, 4.6]} />
          {inhabitants.map((agent) => (
            <RobotInhabitant
              key={agent.id}
              agent={agent}
              selected={selectedAgentId === agent.id}
              activeEvent={activeEvent}
              onSelect={onSelectAgent}
            />
          ))}
          <DustParticles />
          <Html position={[0, 2.55, -1.6]} center distanceFactor={11} style={{ pointerEvents: 'none' }}>
            <div className="facility-tag">COMMAND HABITAT · CMD-01</div>
          </Html>
        </Suspense>
        <OrbitControls
          makeDefault
          target={[0, 1.05, -1.0]}
          enablePan={false}
          enableDamping
          dampingFactor={0.07}
          minDistance={8}
          maxDistance={26}
          minPolarAngle={0.5}
          maxPolarAngle={Math.PI / 2.12}
        />
      </Canvas>
    </SceneErrorBoundary>
  )
}
