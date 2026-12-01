import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'

function hash(x, z) {
  const n = Math.sin(x * 127.1 + z * 311.7) * 43758.5453
  return n - Math.floor(n)
}

function heightAt(x, z) {
  const dunes =
    Math.sin(x * 0.19) * 0.42 +
    Math.cos(z * 0.16) * 0.36 +
    Math.sin((x + z) * 0.075) * 0.8
  const grain = (hash(Math.floor(x * 0.8), Math.floor(z * 0.8)) - 0.5) * 0.22
  const plateau = THREE.MathUtils.smoothstep(Math.hypot(x, z), 3.5, 12)
  return (dunes * 0.55 + grain) * plateau - 0.06
}

export default function Terrain() {
  const rockRef = useRef()

  const geometry = useMemo(() => {
    const geo = new THREE.PlaneGeometry(70, 70, 72, 72)
    geo.rotateX(-Math.PI / 2)
    const position = geo.attributes.position
    const colors = []
    const low = new THREE.Color('#5b261a')
    const high = new THREE.Color('#b45c3d')
    const color = new THREE.Color()
    for (let i = 0; i < position.count; i += 1) {
      const x = position.getX(i)
      const z = position.getZ(i)
      const h = heightAt(x, z)
      position.setY(i, h)
      const t = THREE.MathUtils.clamp(0.45 + h * 0.28 + hash(x * 0.5, z * 0.5) * 0.25, 0, 1)
      color.copy(low).lerp(high, t)
      colors.push(color.r, color.g, color.b)
    }
    geo.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
    geo.computeVertexNormals()
    return geo
  }, [])

  const rocks = useMemo(() => {
    let seed = 27
    const rand = () => {
      seed = (seed * 16807) % 2147483647
      return (seed - 1) / 2147483646
    }
    return Array.from({ length: 130 }, () => {
      const angle = rand() * Math.PI * 2
      const radius = 4.5 + Math.sqrt(rand()) * 26
      const x = Math.cos(angle) * radius
      const z = Math.sin(angle) * radius
      const scale = 0.12 + rand() * 0.55
      return {
        x,
        y: heightAt(x, z) + scale * 0.35,
        z,
        scale,
        rotation: rand() * Math.PI,
        tint: 0.3 + rand() * 0.7,
      }
    })
  }, [])

  const mountains = useMemo(() => {
    let seed = 91
    const rand = () => {
      seed = (seed * 48271) % 2147483647
      return (seed - 1) / 2147483646
    }
    return Array.from({ length: 18 }, (_, i) => {
      const angle = (i / 18) * Math.PI * 2 + (rand() - 0.5) * 0.24
      const radius = 30 + rand() * 12
      const height = 3.2 + rand() * 6.5
      const broad = 2.6 + rand() * 4.2
      const color = new THREE.Color('#6d3021').lerp(new THREE.Color('#a35238'), rand() * 0.5)
      return {
        key: i,
        x: Math.cos(angle) * radius,
        z: Math.sin(angle) * radius,
        height,
        broad,
        rotation: rand() * Math.PI,
        color: `#${color.getHexString()}`,
      }
    })
  }, [])

  useEffect(() => () => geometry.dispose(), [geometry])

  useLayoutEffect(() => {
    const mesh = rockRef.current
    if (!mesh) return
    const matrix = new THREE.Matrix4()
    const quaternion = new THREE.Quaternion()
    const scale = new THREE.Vector3()
    const position = new THREE.Vector3()
    const color = new THREE.Color()
    const dark = new THREE.Color('#5c2a1e')
    const light = new THREE.Color('#c16848')
    rocks.forEach((rock, index) => {
      position.set(rock.x, rock.y, rock.z)
      quaternion.setFromEuler(new THREE.Euler(rock.rotation * 0.3, rock.rotation, rock.rotation * 0.2))
      scale.set(rock.scale, rock.scale * 0.7, rock.scale * 1.15)
      matrix.compose(position, quaternion, scale)
      mesh.setMatrixAt(index, matrix)
      mesh.setColorAt(index, color.copy(dark).lerp(light, rock.tint))
    })
    mesh.instanceMatrix.needsUpdate = true
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
  }, [rocks])

  return (
    <group>
      <mesh geometry={geometry} receiveShadow>
        <meshStandardMaterial vertexColors roughness={1} metalness={0} flatShading />
      </mesh>
      <instancedMesh ref={rockRef} args={[undefined, undefined, rocks.length]} castShadow>
        <dodecahedronGeometry args={[1, 0]} />
        <meshStandardMaterial roughness={1} metalness={0} flatShading />
      </instancedMesh>
      <group>
        {mountains.map((m) => (
          <mesh key={m.key} position={[m.x, m.height * 0.42 - 0.4, m.z]} rotation={[0, m.rotation, 0]}>
            <coneGeometry args={[m.broad, m.height, 5, 1]} />
            <meshStandardMaterial color={m.color} roughness={1} flatShading />
          </mesh>
        ))}
      </group>
    </group>
  )
}
