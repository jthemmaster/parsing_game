import React, { useMemo } from 'react';
import { Vector3, Quaternion } from 'three';

interface BondProps {
    start: [number, number, number];
    end: [number, number, number];
}

export const Bond: React.FC<BondProps> = ({ start, end }) => {
    const { position, quaternion, height } = useMemo(() => {
        const vStart = new Vector3(...start);
        const vEnd = new Vector3(...end);

        const distance = vStart.distanceTo(vEnd);
        const position = new Vector3().lerpVectors(vStart, vEnd, 0.5);

        const up = new Vector3(0, 1, 0);
        const direction = new Vector3().subVectors(vEnd, vStart).normalize();
        const quaternion = new Quaternion().setFromUnitVectors(up, direction);

        return { position, quaternion, height: distance };
    }, [start, end]);

    return (
        <mesh position={position} quaternion={quaternion}>
            <cylinderGeometry args={[0.1, 0.1, height, 8]} />
            <meshStandardMaterial color="#888888" transparent opacity={0.6} />
        </mesh>
    );
};
