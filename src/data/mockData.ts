import { Vector3 } from 'three';

export interface Atom {
    id: number;
    atomicNumber: number; // 8 for Oxygen, 1 for Hydrogen
    position: [number, number, number];
}

export interface Frame {
    frameNumber: number;
    atoms: Atom[];
}

export type Trajectory = Frame[];

export const ATOMIC_NUMBERS = [8, 1, 8, 1]; // O, H, O, H

export const generateTrajectory = (): Trajectory => {
    const frames: Frame[] = [];
    const numFrames = 200;

    // Initial positions: Two OH radicals separated
    // OH 1: O at (-5, 0, 0), H at (-4, 0, 0)
    // OH 2: O at (5, 0, 0), H at (6, 0, 0)

    const atom1Base = new Vector3(-5, 0, 0);
    const atom2Base = new Vector3(-4, 0, 0);
    const atom3Base = new Vector3(5, 0, 0);
    const atom4Base = new Vector3(6, 0, 0);

    const target1 = new Vector3(-0.7, 0, 0); // O in H2O2
    const target2 = new Vector3(-1.2, 0.8, 0); // H in H2O2
    const target3 = new Vector3(0.7, 0, 0); // O in H2O2
    const target4 = new Vector3(1.2, -0.8, 0.5); // H in H2O2 (twisted)

    for (let f = 0; f < numFrames; f++) {
        const t = f / 100; // 0 to 2
        const progress = Math.min(t, 1); // Clamp to 1 for collision

        // Ease in out
        const ease = progress < 0.5 ? 2 * progress * progress : -1 + (4 - 2 * progress) * progress;

        // Vibration noise
        const noise = () => (Math.random() - 0.5) * 0.1;

        let pos1, pos2, pos3, pos4;

        if (f < 100) {
            // Approaching
            pos1 = new Vector3().lerpVectors(atom1Base, target1, ease);
            pos2 = new Vector3().lerpVectors(atom2Base, target2, ease);
            pos3 = new Vector3().lerpVectors(atom3Base, target3, ease);
            pos4 = new Vector3().lerpVectors(atom4Base, target4, ease);
        } else {
            // Stuck together (vibrating H2O2)
            pos1 = target1.clone();
            pos2 = target2.clone();
            pos3 = target3.clone();
            pos4 = target4.clone();
        }

        // Add noise
        pos1.add(new Vector3(noise(), noise(), noise()));
        pos2.add(new Vector3(noise(), noise(), noise()));
        pos3.add(new Vector3(noise(), noise(), noise()));
        pos4.add(new Vector3(noise(), noise(), noise()));

        frames.push({
            frameNumber: f,
            atoms: [
                { id: 0, atomicNumber: 8, position: [pos1.x, pos1.y, pos1.z] },
                { id: 1, atomicNumber: 1, position: [pos2.x, pos2.y, pos2.z] },
                { id: 2, atomicNumber: 8, position: [pos3.x, pos3.y, pos3.z] },
                { id: 3, atomicNumber: 1, position: [pos4.x, pos4.y, pos4.z] },
            ],
        });
    }

    return frames;
};
