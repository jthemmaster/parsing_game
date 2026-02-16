import React, { useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { Mesh } from 'three';
import { useGameStore } from '../store/gameStore';

interface AtomProps {
    id: number;
    atomicNumber: number;
    position: [number, number, number];
}

const CPK_COLORS: Record<number, string> = {
    1: '#FFFFFF', // Hydrogen
    8: '#FF0000', // Oxygen
    16: '#FFFF00', // Sulfur
};

const ATOM_RADII: Record<number, number> = {
    1: 0.3,
    8: 0.45,
    16: 0.6,
};

export const Atom: React.FC<AtomProps> = ({ id, atomicNumber, position }) => {
    const meshRef = useRef<Mesh>(null);
    const selectAtom = useGameStore((state) => state.selectAtom);
    const selectedAtoms = useGameStore((state) => state.selectedAtoms);
    const activeBondStartAtom = useGameStore((state) => state.activeBondStartAtom);
    const labelingStage = useGameStore((state) => state.labelingStage);
    const areAtomsVisible = useGameStore((state) => state.areAtomsVisible);

    const isSelected = selectedAtoms.includes(id);
    const isActiveStart = activeBondStartAtom === id;

    // In selection mode, green if selected.
    // In manual mode, yellow if active start, white/normal otherwise (since all visible are "selected")
    let emissiveColor = '#000000';
    let emissiveIntensity = 0;

    if (labelingStage === 'SELECTION') {
        if (isSelected) {
            emissiveColor = '#00FF00';
            emissiveIntensity = 0.5;
        }
    } else {
        // Manual mode
        if (isActiveStart) {
            emissiveColor = '#FFFF00'; // Yellow pulse
            emissiveIntensity = 0.8;
        }
    }

    useFrame(() => {
        if (meshRef.current) {
            meshRef.current.position.set(...position);
        }
    });

    return (
        <mesh
            ref={meshRef}
            position={position}
            onClick={(e) => {
                e.stopPropagation();
                selectAtom(id);
            }}
            visible={areAtomsVisible}
        >
            <sphereGeometry args={[ATOM_RADII[atomicNumber] || 0.4, 32, 32]} />
            <meshStandardMaterial
                color={CPK_COLORS[atomicNumber] || '#CCCCCC'}
                emissive={emissiveColor}
                emissiveIntensity={emissiveIntensity}
            />
        </mesh>
    );
};
