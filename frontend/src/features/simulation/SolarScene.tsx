import { Canvas, useThree, type ThreeEvent } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import { Component, useEffect, useState, type ReactNode } from 'react'
import { CanvasTexture, PerspectiveCamera, SRGBColorSpace } from 'three'
import type { SolarComponentId } from './solar-components'
import type { PanelEffects } from '../../services/panel-simulation'

type Props = { selected: SolarComponentId, onSelect: (id: SolarComponentId) => void, effects: PanelEffects | null }
const blue = '#3172ef'

// Keep labels inside the WebGL scene; no independent HTML React roots per panel.
function PanelLabel({ text, disconnected }: { text: string, disconnected: boolean }) {
  const [map, setMap] = useState<CanvasTexture | null>(null)
  useEffect(() => {
    const canvas = document.createElement('canvas'); canvas.width = 256; canvas.height = 80
    const context = canvas.getContext('2d')
    if (!context) return
    context.fillStyle = disconnected ? '#a92323' : '#ffffff'; context.fillRect(0, 0, 256, 80)
    context.fillStyle = disconnected ? '#ffffff' : '#173554'; context.font = '600 32px system-ui'
    context.textAlign = 'center'; context.textBaseline = 'middle'; context.fillText(text, 128, 42)
    const texture = new CanvasTexture(canvas); texture.colorSpace = SRGBColorSpace; setMap(texture)
    return () => texture.dispose()
  }, [text, disconnected])
  return map && <sprite position={[0, .28, 0]} scale={[1.2, .375, 1]} renderOrder={10}><spriteMaterial map={map} transparent depthTest={false} depthWrite={false} /></sprite>
}

function FitCamera() {
  const { camera, size, invalidate } = useThree()
  useEffect(() => {
    if (!(camera instanceof PerspectiveCamera) || size.height === 0) return
    const aspect = size.width / size.height
    const base = 36 * Math.PI / 180
    camera.fov = 2 * Math.atan(Math.tan(base / 2) * Math.max(1, 1.4 / aspect)) * 180 / Math.PI
    camera.updateProjectionMatrix()
    invalidate()
  }, [camera, size.width, size.height, invalidate])
  return null
}

function Scene({ selected, onSelect, effects }: Props) {
  const choose = (id: SolarComponentId) => (event: ThreeEvent<MouseEvent>) => {
    event.stopPropagation()
    onSelect(id)
  }
  const highlighted = (id: SolarComponentId, base: string) => selected === id ? blue : base
  return <>
    <FitCamera />
    <color attach="background" args={['#e8f1fa']} />
    <ambientLight intensity={1.55} />
    <directionalLight position={[5, 10, 6]} intensity={2.2} />
    <group position={[0, -.2, 0]}>
      <mesh position={[0, -.20, 0]}><boxGeometry args={[10.5, .38, 7.2]} /><meshStandardMaterial color="#a8bfa8" roughness={1} /></mesh>
      <mesh position={[0, .005, 0]}><boxGeometry args={[10.3, .04, 7]} /><meshStandardMaterial color="#d8e6d5" roughness={1} /></mesh>
      <mesh position={[2.1, .035, 0]}><boxGeometry args={[1.1, .025, 6.9]} /><meshStandardMaterial color="#d7dce0" /></mesh>
      {Array.from({ length: 3 }, (_, row) => Array.from({ length: 3 }, (_, col) => {
        const x = -3.65 + col * 1.62
        const z = -2.15 + row * 1.95
        const panelId = `P${row * 3 + col + 1}`
        const disconnected = effects?.disconnectedPanelId === panelId
        const stringOpen = effects?.disconnectedPanelId ? Math.floor((Number(effects.disconnectedPanelId.slice(1)) - 1) / 3) === row : false
        const attenuation = effects?.shadedPanelId === panelId ? effects.shadingPercent : 0
        return <group key={`${row}-${col}`} position={[x, .54, z]} onClick={choose('panels')}>
          <mesh position={[-.43, -.32, 0]}><boxGeometry args={[.08, .48, .08]} /><meshStandardMaterial color="#8297a4" /></mesh>
          <mesh position={[.43, -.32, 0]}><boxGeometry args={[.08, .48, .08]} /><meshStandardMaterial color="#8297a4" /></mesh>
          <group rotation={[-.32, 0, 0]}>
            <mesh><boxGeometry args={[1.42, .08, 1.18]} /><meshStandardMaterial color="#b4c9d2" metalness={.35} roughness={.6} /></mesh>
            <mesh position={[0, .05, 0]}><boxGeometry args={[1.34, .025, 1.10]} /><meshStandardMaterial color={disconnected ? '#d05555' : stringOpen ? '#777f88' : highlighted('panels', '#183f6c')} metalness={.2} roughness={.5} /></mesh>
            {attenuation > 0 && <mesh position={[0, .085, 0]}><boxGeometry args={[1.34, .01, 1.10]} /><meshBasicMaterial color="#101828" transparent opacity={attenuation / 100 * .85} depthWrite={false} /></mesh>}
            {[-.45, -.225, 0, .225, .45].map(v => <mesh key={`v${v}`} position={[v, .069, 0]}><boxGeometry args={[.012, .008, 1.09]} /><meshBasicMaterial color="#a7c7e8" /></mesh>)}
            {[-.27, 0, .27].map(v => <mesh key={`h${v}`} position={[0, .07, v]}><boxGeometry args={[1.33, .008, .012]} /><meshBasicMaterial color="#a7c7e8" /></mesh>)}
          </group>
          {effects && <PanelLabel text={`${panelId} · S${row + 1}`} disconnected={disconnected} />}
        </group>
      }))}
      <group position={[3.45, .55, -1.55]} onClick={choose('inverter')}>
        <mesh><boxGeometry args={[1.05, 1.1, .7]} /><meshStandardMaterial color={highlighted('inverter', '#f2f6fa')} roughness={.7} /></mesh>
        <mesh position={[0, .12, .36]}><boxGeometry args={[.59, .28, .025]} /><meshStandardMaterial color="#274b70" /></mesh>
        <mesh position={[0, -.28, .36]}><boxGeometry args={[.77, .025, .025]} /><meshBasicMaterial color="#83b5dc" /></mesh>
      </group>
      <group position={[3.45, .42, .15]} onClick={choose('meter')}>
        <mesh><boxGeometry args={[.72, .83, .5]} /><meshStandardMaterial color={highlighted('meter', '#f7f9fb')} roughness={.65} /></mesh>
        <mesh position={[0, .13, .26]}><boxGeometry args={[.40, .25, .02]} /><meshStandardMaterial color="#486981" /></mesh>
        <mesh position={[0, -.18, .26]}><boxGeometry args={[.38, .035, .02]} /><meshBasicMaterial color="#aac9dc" /></mesh>
      </group>
      <group position={[3.3, .95, 2.15]} onClick={choose('weather')}>
        <mesh><cylinderGeometry args={[.07, .07, 1.9, 12]} /><meshStandardMaterial color={highlighted('weather', '#829bab')} /></mesh>
        <mesh position={[0, .90, 0]}><boxGeometry args={[.8, .08, .08]} /><meshStandardMaterial color={highlighted('weather', '#829bab')} /></mesh>
        <mesh position={[-.35, 1.02, 0]}><cylinderGeometry args={[.15, .18, .13, 16]} /><meshStandardMaterial color="#f6f9fb" /></mesh>
        <mesh position={[.35, .96, 0]}><cylinderGeometry args={[.15, .12, .28, 16]} /><meshStandardMaterial color="#f6f9fb" /></mesh>
      </group>
    </group>
    <OrbitControls makeDefault enablePan={false} minDistance={9} maxDistance={19} minPolarAngle={.25} maxPolarAngle={1.34} />
  </>
}

class SceneBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() { return this.state.failed ? <div className="scene-fallback">La vue 3D ne peut pas s’afficher sur ce navigateur. La liste des composants reste utilisable.</div> : this.props.children }
}

export default function SolarScene(props: Props) {
  return <SceneBoundary><Canvas camera={{ position: [10, 9, 12], fov: 36 }} dpr={[1, 1.5]} frameloop="demand"
    fallback={<div className="scene-fallback">Si la vue 3D n’est pas disponible, la liste des composants reste utilisable.</div>}
    aria-label="Scène 3D illustrative d’une centrale solaire : panneaux, onduleur, compteur et station météo.">
    <Scene {...props} />
  </Canvas></SceneBoundary>
}
