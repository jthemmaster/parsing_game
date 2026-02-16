import React, { useMemo } from 'react';
import { useGameStore } from '../store/gameStore';
import { Text, Line } from '@react-three/drei';
import { Vector3 } from 'three';

export const Measurements: React.FC = () => {
    const measuredPairs = useGameStore((state) => state.measuredPairs);
    const trajectory = useGameStore((state) => state.trajectory);
    const currentFrame = useGameStore((state) => state.currentFrame);

    const frameData = trajectory[currentFrame];

    const measurements = useMemo(() => {
        if (!frameData) return [];

        return measuredPairs.map(([id1, id2]) => {
            const atom1 = frameData.atoms.find(a => a.id === id1);
            const atom2 = frameData.atoms.find(a => a.id === id2);

            if (!atom1 || !atom2) return null;

            const pos1 = new Vector3(...atom1.position);
            const pos2 = new Vector3(...atom2.position);
            const distance = pos1.distanceTo(pos2);
            const midPoint = new Vector3().addVectors(pos1, pos2).multiplyScalar(0.5);

            // Offset label slightly above
            midPoint.y += 0.2;

            return {
                id: `${id1}-${id2}`,
                start: pos1,
                end: pos2,
                midPoint,
                distance: distance.toFixed(2)
            };
        }).filter(Boolean);
    }, [measuredPairs, frameData]);

    if (!frameData) return null;

    return (
        <group>
            {measurements.map((m) => m && (
                <group key={m.id}>
                    <Line
                        points={[m.start, m.end]}
                        color="white"
                        lineWidth={1}
                        dashed
                        dashScale={2}
                        dashSize={0.2}
                        gapSize={0.1}
                        opacity={0.5}
                        transparent
                    />
                    <Text
                        position={m.midPoint}
                        fontSize={0.3}
                        color="white"
                        anchorX="center"
                        anchorY="middle"
                        outlineWidth={0.02}
                        outlineColor="black"
                    >
                        {m.distance} Å
                    </Text>
                </group>
            ))}
        </group>
    );
};
