/**
 * Utilities for converting backend data to frontend Trajectory format
 */
import type { TrajectoryResponse } from '../types/backend';
import type { Trajectory, Frame } from '../data/mockData';

/**
 * Convert backend trajectory response to frontend Trajectory format
 */
export function convertBackendTrajectory(data: TrajectoryResponse): Trajectory {
    const { positions, atomic_numbers, frame_count } = data;

    const frames: Frame[] = [];

    for (let frameIdx = 0; frameIdx < frame_count; frameIdx++) {
        const framePositions = positions[frameIdx];

        const atoms = atomic_numbers.map((atomicNumber, atomIdx) => ({
            id: atomIdx,
            atomicNumber,
            position: framePositions[atomIdx] as [number, number, number]
        }));

        frames.push({
            frameNumber: frameIdx,
            atoms
        });
    }

    return frames;
}
