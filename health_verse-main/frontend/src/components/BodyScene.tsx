import { Canvas } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';

const limbs = [
  { p: [-0.43, 0.64, 0], scale: [0.13, 0.46, 0.13], angle: -0.26 },
  { p: [0.43, 0.64, 0], scale: [0.13, 0.46, 0.13], angle: 0.26 },
  { p: [-0.58, 0.03, 0], scale: [0.1, 0.33, 0.1], angle: -0.21 },
  { p: [0.58, 0.03, 0], scale: [0.1, 0.33, 0.1], angle: 0.21 },
  { p: [-0.17, -0.53, 0], scale: [0.15, 0.49, 0.15], angle: -0.06 },
  { p: [0.17, -0.53, 0], scale: [0.15, 0.49, 0.15], angle: 0.06 },
  { p: [-0.22, -1.19, 0], scale: [0.105, 0.34, 0.11], angle: -0.06 },
  { p: [0.22, -1.19, 0], scale: [0.105, 0.34, 0.11], angle: 0.06 },
] as const;

const organs = [
  { p: [0.065, 0.73, 0.23], scale: [0.085, 0.11, 0.075], system: 0 },
  { p: [0.14, 0.34, 0.22], scale: [0.12, 0.08, 0.075], system: 1 },
  { p: [-0.15, 0.20, 0.11], scale: [0.07, 0.12, 0.065], system: 2 },
  { p: [0.15, 0.20, 0.11], scale: [0.07, 0.12, 0.065], system: 2 },
  { p: [-0.13, 0.76, 0.15], scale: [0.098, 0.23, 0.088], system: 3 },
  { p: [0.13, 0.76, 0.15], scale: [0.098, 0.23, 0.088], system: 3 },
  { p: [0.20, -0.64, 0.10], scale: [0.05, 0.28, 0.045], system: 4 },
] as const;

export default function BodyScene({ active, onSelect }: { active: number; onSelect: (index: number) => void }) {
  return <Canvas camera={{ position: [0.85, 0.32, 5.6], fov: 36 }} dpr={[1, 1.5]} frameloop="demand" fallback={<p>3D view unavailable. Choose the body map.</p>}>
    <ambientLight intensity={1.5} />
    <directionalLight position={[3, 3, 5]} intensity={2.3} color="#aaffed" />
    <group rotation={[0, -0.23, 0]}>
      <mesh position={[0, 1.4, 0]} scale={[0.18, 0.24, 0.17]}><sphereGeometry args={[1, 36, 24]} /><meshStandardMaterial color="#7ee6d6" transparent opacity={0.28} depthWrite={false} /></mesh>
      <mesh position={[0, 0.57, 0]} scale={[0.34, 0.62, 0.21]}><sphereGeometry args={[1, 36, 24]} /><meshStandardMaterial color="#7ee6d6" transparent opacity={0.26} depthWrite={false} /></mesh>
      <mesh position={[0, -0.02, 0]} scale={[0.31, 0.22, 0.18]}><sphereGeometry args={[1, 32, 20]} /><meshStandardMaterial color="#7ee6d6" transparent opacity={0.25} depthWrite={false} /></mesh>
      {limbs.map((part, index) => <mesh key={index} position={[...part.p]} scale={[...part.scale]} rotation={[0, 0, part.angle]}>
        <sphereGeometry args={[1, 28, 20]} /><meshStandardMaterial color="#7ee6d6" transparent opacity={0.25} depthWrite={false} />
      </mesh>)}
      {organs.map((organ, index) => <mesh key={index} position={[...organ.p]} scale={[...organ.scale]} onClick={(event) => { event.stopPropagation(); onSelect(organ.system); }}>
        <sphereGeometry args={[1, 28, 20]} /><meshStandardMaterial color={active === organ.system ? '#ffd1ae' : '#46c8b8'} emissive={active === organ.system ? '#a34825' : '#0b655d'} emissiveIntensity={0.35} />
      </mesh>)}
    </group>
    <OrbitControls makeDefault enablePan={false} minDistance={2.7} maxDistance={8.5} />
  </Canvas>;
}
