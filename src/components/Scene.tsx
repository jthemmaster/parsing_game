import { useMemo, Suspense } from 'react';
import { Canvas } from '@react-three/fiber';
import { OrbitControls, Stars, Html, useProgress } from '@react-three/drei';
import { useGameStore } from '../store/gameStore';
import { Atom } from './Atom';
import { Bond } from './Bond';
import { Measurements } from './Measurements';
import { Earth } from './Earth';
import { Vector3 } from 'three';
import { ErrorBoundary } from './ErrorBoundary';

const BOND_THRESHOLD = 1.6; // Angstroms

function Loader() {
    const { progress } = useProgress();
    return (
        <Html center>
            <div className="text-white font-mono text-sm bg-black/50 p-2 rounded">
                Loading Assets... {progress.toFixed(0)}%
            </div>
        </Html>
    );
}

const SceneContent = () => {
    const trajectory = useGameStore((state) => state.trajectory);
    const currentFrame = useGameStore((state) => state.currentFrame);
    const labelingStage = useGameStore((state) => state.labelingStage);
    const selectedAtoms = useGameStore((state) => state.selectedAtoms);
    const tempReactantConnectivity = useGameStore((state) => state.tempReactantConnectivity);
    const tempProductConnectivity = useGameStore((state) => state.tempProductConnectivity);


    const frameData = trajectory[currentFrame];

    // Filter atoms based on stage
    const visibleAtoms = useMemo(() => {
        if (!frameData) return [];
        if (labelingStage === 'SELECTION') {
            return frameData.atoms;
        }
        // In REACTANT or PRODUCT stage, only show selected atoms
        return frameData.atoms.filter(a => selectedAtoms.includes(a.id));
    }, [frameData, labelingStage, selectedAtoms]);

    // Calculate bonds
    const bonds = useMemo(() => {
        if (!frameData) return [];
        const bondsList = [];

        if (labelingStage === 'SELECTION') {
            // Standard distance-based bonds
            const atoms = frameData.atoms;
            for (let i = 0; i < atoms.length; i++) {
                for (let j = i + 1; j < atoms.length; j++) {
                    const p1 = new Vector3(...atoms[i].position);
                    const p2 = new Vector3(...atoms[j].position);
                    if (p1.distanceTo(p2) < BOND_THRESHOLD) {
                        bondsList.push({
                            key: `${atoms[i].id}-${atoms[j].id}`,
                            start: atoms[i].position,
                            end: atoms[j].position,
                            isManual: false
                        });
                    }
                }
            }
        } else {
            // Manual bonds
            const connectivity = labelingStage === 'REACTANT' ? tempReactantConnectivity : tempProductConnectivity;

            connectivity.forEach(pair => {
                const atom1 = frameData.atoms.find(a => a.id === pair[0]);
                const atom2 = frameData.atoms.find(a => a.id === pair[1]);

                if (atom1 && atom2) {
                    bondsList.push({
                        key: `manual-${pair[0]}-${pair[1]}`,
                        start: atom1.position,
                        end: atom2.position,
                        isManual: true
                    });
                }
            });

            // Active bond line (if start atom selected)
            // Note: This would require raycasting or mouse position to draw a dynamic line to cursor
            // For now, we'll just highlight the start atom in the Atom component
        }

        return bondsList;
    }, [frameData, labelingStage, tempReactantConnectivity, tempProductConnectivity]);

    if (!frameData) return null;

    return (
        <>
            <ambientLight intensity={0.5} />
            <pointLight position={[10, 10, 10]} intensity={1} />
            <Stars />

            {visibleAtoms.map((atom) => (
                <Atom
                    key={atom.id}
                    id={atom.id}
                    atomicNumber={atom.atomicNumber}
                    position={atom.position}
                />
            ))}

            {bonds.map((bond) => (
                <Bond key={bond.key} start={bond.start} end={bond.end} />
            ))}

            <OrbitControls />
            <Earth />
            <Measurements />
        </>
    );
};

export const Scene = () => {
    return (
        <div className="w-full h-full bg-black">
            <ErrorBoundary>
                <Canvas camera={{ position: [0, 0, 10], fov: 50 }}>
                    <Suspense fallback={<Loader />}>
                        <SceneContent />
                    </Suspense>
                </Canvas>
            </ErrorBoundary>
        </div>
    );
};
