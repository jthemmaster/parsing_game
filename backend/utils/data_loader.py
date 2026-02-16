"""
Data loader utilities for extracting trajectory data from MongoDB and local XYZ files.
Handles both GridFS (compressed .npz files) and direct storage variants,
as well as multi-frame XYZ files from the mdagent pipeline.
"""

import gridfs
import numpy as np
from bson import ObjectId
from typing import Tuple, Optional, List
import io


# Element symbol → atomic number mapping
SYMBOL_TO_Z = {
    "H": 1,
    "He": 2,
    "Li": 3,
    "Be": 4,
    "B": 5,
    "C": 6,
    "N": 7,
    "O": 8,
    "F": 9,
    "Ne": 10,
    "Na": 11,
    "Mg": 12,
    "Al": 13,
    "Si": 14,
    "P": 15,
    "S": 16,
    "Cl": 17,
    "Ar": 18,
    "K": 19,
    "Ca": 20,
    "Sc": 21,
    "Ti": 22,
    "V": 23,
    "Cr": 24,
    "Mn": 25,
    "Fe": 26,
    "Co": 27,
    "Ni": 28,
    "Cu": 29,
    "Zn": 30,
    "Ga": 31,
    "Ge": 32,
    "As": 33,
    "Se": 34,
    "Br": 35,
    "Kr": 36,
}


def parse_xyz_trajectory(xyz_path: str) -> Tuple[Optional[List], Optional[List]]:
    """Parse a multi-frame XYZ file into positions and atomic numbers.

    Reads the mdagent-produced run.xyz format::

        21
        frame 0 epot=-1156.14821954 unc=0.0000
        C -1.47696015 0.19715633 -0.15870840
        S 0.01077178 -0.57233872 -0.80672223
        ...
        21
        frame 1 epot=...

    Args:
        xyz_path: Path to the run.xyz file.

    Returns:
        Tuple of (positions, atomic_numbers)
        - positions: List[List[List[float]]] — [frame][atom][xyz]
        - atomic_numbers: List[int] — atomic numbers (same for all frames)
    """
    frames: List[List[List[float]]] = []
    atomic_numbers: Optional[List[int]] = None

    try:
        with open(xyz_path, "r") as f:
            while True:
                # Line 1: atom count
                count_line = f.readline()
                if not count_line or not count_line.strip():
                    break  # EOF or blank trailing line

                n_atoms = int(count_line.strip())

                # Line 2: comment (skip)
                comment_line = f.readline()
                if not comment_line:
                    print(
                        f"Warning: truncated XYZ file at frame {len(frames)} (missing comment line)"
                    )
                    break

                # Lines 3..N+2: atom data
                frame_positions: List[List[float]] = []
                frame_numbers: List[int] = []
                truncated = False
                for _ in range(n_atoms):
                    line = f.readline()
                    if not line or not line.strip():
                        print(
                            f"Warning: truncated XYZ file at frame {len(frames)} (incomplete atom block)"
                        )
                        truncated = True
                        break
                    parts = line.split()
                    if len(parts) < 4:
                        print(
                            f"Warning: malformed atom line in frame {len(frames)}: {line.strip()!r}"
                        )
                        truncated = True
                        break
                    symbol = parts[0]
                    x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
                    frame_positions.append([x, y, z])
                    frame_numbers.append(SYMBOL_TO_Z.get(symbol, 0))

                if truncated:
                    break  # Discard incomplete frame but keep all previously parsed frames

                # Validate consistent atom count across frames
                if atomic_numbers is not None and len(frame_numbers) != len(
                    atomic_numbers
                ):
                    print(
                        f"Warning: inconsistent atom count in frame {len(frames)} "
                        f"(expected {len(atomic_numbers)}, got {len(frame_numbers)})"
                    )
                    break

                frames.append(frame_positions)

                # Set atomic numbers from first frame (same for all frames)
                if atomic_numbers is None:
                    atomic_numbers = frame_numbers

    except Exception as e:
        print(f"Error parsing XYZ trajectory {xyz_path}: {e}")
        # Return whatever frames were successfully parsed before the error
        if not frames or atomic_numbers is None:
            return None, None
        return frames, atomic_numbers

    if not frames or atomic_numbers is None:
        return None, None

    return frames, atomic_numbers


def get_trajectory_data(
    db, collection_name: str, traj_id: str
) -> Tuple[Optional[List[List[List[float]]]], Optional[List[int]]]:
    """
    Extract trajectory data from MongoDB.

    Args:
        db: MongoDB database instance
        collection_name: Name of the source collection (e.g., 'al', 'al1')
        traj_id: Trajectory ID as string

    Returns:
        Tuple of (positions, atomic_numbers)
        - positions: List of frames, each frame is list of [x, y, z] coordinates
        - atomic_numbers: List of atomic numbers for each atom
    """
    try:
        col = db[collection_name]
        doc = col.find_one({"_id": ObjectId(traj_id)})

        if not doc:
            return None, None

        output = doc.get("output", {})

        # Variant 1: GridFS (Heavy Data)
        if "atoms_store" in output and output["atoms_store"]:
            return _load_from_gridfs(db, output)

        # Variant 2: Direct (Light Data)
        elif "atoms" in output and output["atoms"]:
            return _load_from_direct(output)

        return None, None

    except Exception as e:
        print(f"Error loading trajectory data: {e}")
        return None, None


def _load_from_gridfs(db, output: dict) -> Tuple[Optional[List], Optional[List]]:
    """Load trajectory data from GridFS stored .npz file."""
    try:
        store = output["atoms_store"]
        bucket = store.get("bucket", "fs")
        file_id = store.get("file_id")

        if not file_id:
            return None, None

        # Get file from GridFS
        fs = gridfs.GridFS(db, collection=bucket)
        grid_out = fs.get(ObjectId(file_id))

        # Load NPZ from binary stream
        with grid_out:
            # Read GridFS file into BytesIO
            file_data = grid_out.read()
            npz_file = io.BytesIO(file_data)

            # Load numpy archive
            npz = np.load(npz_file, allow_pickle=False)

            # Handle key variations
            pos = npz["positions"] if "positions" in npz else npz.get("coords")
            nums = npz["numbers"] if "numbers" in npz else output.get("atomic_numbers")

            if pos is None or nums is None:
                return None, None

            # Convert to lists for JSON serialization
            return pos.tolist(), nums.tolist()

    except Exception as e:
        print(f"Error loading from GridFS: {e}")
        return None, None


def _load_from_direct(output: dict) -> Tuple[Optional[List], Optional[List]]:
    """Load trajectory data from direct storage in atoms field."""
    try:
        atoms_list = output["atoms"]

        if not atoms_list or len(atoms_list) == 0:
            return None, None

        # Extract atomic numbers (same for all frames)
        nums = atoms_list[0].get("numbers")

        # Extract positions for each frame
        positions = [frame.get("positions") for frame in atoms_list]

        if not nums or not positions:
            return None, None

        return positions, nums

    except Exception as e:
        print(f"Error loading from direct storage: {e}")
        return None, None
