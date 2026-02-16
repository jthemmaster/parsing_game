import importlib.util
import json
import os
import traceback
import time
from typing import Dict, List, Tuple, Optional

import numpy as np
from openevolve.evaluation_result import EvaluationResult

# -----------------------------------------------------------------------------
# CONFIGURATION
# -----------------------------------------------------------------------------
RUNS_DIR = "/Users/janmeissner/code/parsing_dataset/runs_init"
LABELS_FILE = "/Users/janmeissner/code/parsing_dataset/labeled_reactions.json"
FRAME_TOLERANCE = 500
EVAL_LIMIT = 200  # Evaluate all labeled trajectories (100 currently labeled)

# Element symbol → atomic number mapping
SYMBOL_TO_Z: Dict[str, int] = {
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
    "Fe": 26,
    "Br": 35,
}

# -----------------------------------------------------------------------------
# DEPENDENCY CHECKS
# -----------------------------------------------------------------------------
try:
    from rdkit import Chem
    from rdkit.Chem.rdchem import BondType

    HAS_RDKIT = True
except ImportError:
    HAS_RDKIT = False

# -----------------------------------------------------------------------------
# HELPER FUNCTIONS
# -----------------------------------------------------------------------------


def _parse_xyz_trajectory(
    xyz_path: str,
) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
    """Parse a multi-frame XYZ file into numpy arrays.

    Each frame: line 1 = atom count, line 2 = comment, lines 3..N+2 = SYMBOL x y z.
    Frames are concatenated in the file.

    Returns:
        (positions, numbers) where positions has shape (T, N, 3) float32
        and numbers has shape (N,) int32.  Returns (None, None) on failure.
    """
    frames: List[List[List[float]]] = []
    atomic_numbers: Optional[List[int]] = None

    try:
        with open(xyz_path, "r") as f:
            while True:
                count_line = f.readline()
                if not count_line or not count_line.strip():
                    break  # EOF or trailing blank

                n_atoms = int(count_line.strip())

                comment_line = f.readline()
                if not comment_line:
                    break  # Truncated

                frame_positions: List[List[float]] = []
                frame_numbers: List[int] = []
                truncated = False
                for _ in range(n_atoms):
                    line = f.readline()
                    if not line or not line.strip():
                        truncated = True
                        break
                    parts = line.split()
                    if len(parts) < 4:
                        truncated = True
                        break
                    symbol = parts[0]
                    x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
                    frame_positions.append([x, y, z])
                    frame_numbers.append(SYMBOL_TO_Z.get(symbol, 0))

                if truncated:
                    break  # Keep previously parsed frames

                if atomic_numbers is not None and len(frame_numbers) != len(
                    atomic_numbers
                ):
                    break  # Inconsistent atom count

                frames.append(frame_positions)
                if atomic_numbers is None:
                    atomic_numbers = frame_numbers

    except Exception as e:
        print(f"Error parsing XYZ {xyz_path}: {e}")
        if not frames or atomic_numbers is None:
            return None, None

    if not frames or atomic_numbers is None:
        return None, None

    positions = np.array(frames, dtype=np.float32)  # (T, N, 3)
    numbers = np.array(atomic_numbers, dtype=np.int32)  # (N,)
    return positions, numbers


def _build_mol_from_connectivity(numbers, participants, connectivity):
    """Builds RDKit mol from connectivity list."""
    if not HAS_RDKIT:
        return None
    part_map = {idx: i for i, idx in enumerate(participants)}
    em = Chem.EditableMol(Chem.Mol())
    for p_idx in participants:
        z = int(numbers[p_idx])
        a = Chem.Atom(z)
        a.SetNoImplicit(True)
        em.AddAtom(a)
    for bond in connectivity:
        u, v = bond[0], bond[1]
        if u not in part_map or v not in part_map:
            continue
        order = BondType.SINGLE
        em.AddBond(part_map[u], part_map[v], order)
    mol = em.GetMol()
    try:
        Chem.SanitizeMol(mol)
    except:
        pass
    return mol


def _generate_smiles(numbers, participants, reactant_conn, product_conn):
    """Generates ReactantSMILES>>ProductSMILES string."""
    if not HAS_RDKIT:
        return "no_rdkit"
    try:
        rmol = _build_mol_from_connectivity(numbers, participants, reactant_conn)
        r_smi = Chem.MolToSmiles(rmol, canonical=True) if rmol else "err"
        pmol = _build_mol_from_connectivity(numbers, participants, product_conn)
        p_smi = Chem.MolToSmiles(pmol, canonical=True) if pmol else "err"
        return f"{r_smi}>>{p_smi}"
    except Exception as e:
        return "gen_error"


def _normalize_connectivity(conn_list):
    if not conn_list:
        return set()
    return set(tuple(sorted((int(u), int(v)))) for u, v in conn_list)


def _is_event_match(gt, pred, frame_tol, participant_jaccard_min=0.75):
    """Match a GT event to a predicted event.

    Matching criteria:
    1. Participant overlap (Jaccard similarity) >= participant_jaccard_min
    2. Start frame within frame_tol
    3. Connectivity matches on the *shared* atoms (bonds between overlapping participants)
    """
    gt_parts = set(map(int, gt.get("participants", [])))
    pred_parts = set(map(int, pred.get("participants", [])))

    # Participant overlap check (Jaccard)
    intersection = gt_parts & pred_parts
    union = gt_parts | pred_parts
    if not union:
        return False
    jaccard = len(intersection) / len(union)
    if jaccard < participant_jaccard_min:
        return False

    # Frame timing check
    if abs(int(gt["start_idx"]) - int(pred["start_idx"])) > frame_tol:
        return False

    # Connectivity check on shared atoms only
    shared = intersection
    gt_r = _normalize_connectivity(gt.get("reactant_connectivity", []))
    pred_r = _normalize_connectivity(pred.get("reactant_connectivity", []))
    gt_r_shared = {(u, v) for u, v in gt_r if u in shared and v in shared}
    pred_r_shared = {(u, v) for u, v in pred_r if u in shared and v in shared}
    if gt_r_shared != pred_r_shared:
        return False

    gt_p = _normalize_connectivity(gt.get("product_connectivity", []))
    pred_p = _normalize_connectivity(pred.get("product_connectivity", []))
    gt_p_shared = {(u, v) for u, v in gt_p if u in shared and v in shared}
    pred_p_shared = {(u, v) for u, v in pred_p if u in shared and v in shared}
    if gt_p_shared != pred_p_shared:
        return False

    return True


# -----------------------------------------------------------------------------
# MAIN EVALUATION LOGIC
# -----------------------------------------------------------------------------


def evaluate(program_path):
    """
    Evaluates the generated parser script against manually labeled ground truth.
    Loads trajectories from local XYZ files and labels from labeled_reactions.json.
    Returns an EvaluationResult with score and detailed artifacts.
    """
    try:
        # 1. Load the generated program
        spec = importlib.util.spec_from_file_location("program", program_path)
        program = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(program)
        except Exception as e:
            return EvaluationResult(
                metrics={"combined_score": 0.0, "error": "ImportError"},
                artifacts={"error_trace": traceback.format_exc()},
            )

        if not hasattr(program, "parse_md_trajectory"):
            return EvaluationResult(
                metrics={"combined_score": 0.0, "error": "MissingFunction"},
                artifacts={
                    "error_message": "Function 'parse_md_trajectory' not found."
                },
            )

        # 2. Load ground truth from local JSON
        if not os.path.exists(LABELS_FILE):
            return EvaluationResult(
                metrics={"combined_score": 0.0, "error": "NoLabels"},
                artifacts={"error_message": f"Labels file not found: {LABELS_FILE}"},
            )

        with open(LABELS_FILE, "r") as f:
            labeled_data = json.load(f)

        # Build GT lookup: run_dir -> list of reaction dicts
        gt_by_run: Dict[str, List[dict]] = {}
        for entry in labeled_data:
            run_dir = entry["run_dir"]
            gt_by_run[run_dir] = entry.get("reactions", [])

        # Select runs (up to EVAL_LIMIT)
        all_run_dirs = list(gt_by_run.keys())
        selected_runs = all_run_dirs[:EVAL_LIMIT]

        total_tp, total_fp, total_fn = 0, 0, 0
        correct_no_reaction = 0  # Runs with 0 GT reactions where parser also found 0
        start_time = time.time()

        # Artifact builders
        match_examples = []
        hallucination_examples = []
        missed_examples = []

        # 3. Evaluation Loop
        for run_dir in selected_runs:
            xyz_path = os.path.join(RUNS_DIR, run_dir, "run.xyz")

            if not os.path.exists(xyz_path):
                print(f"XYZ file missing for {run_dir}, skipping")
                continue

            try:
                positions, numbers = _parse_xyz_trajectory(xyz_path)
            except Exception as e:
                print(f"Data load error for {run_dir}: {e}")
                continue

            if positions is None or numbers is None:
                print(f"Failed to parse XYZ for {run_dir}, skipping")
                continue

            # Run the candidate parser
            try:
                preds = program.parse_md_trajectory(positions, numbers)
            except Exception as e:
                preds = []

            gts = gt_by_run[run_dir]

            # Handle no-reaction ground truth
            if len(gts) == 0:
                if len(preds) == 0:
                    correct_no_reaction += 1
                else:
                    # All predictions are false positives
                    total_fp += len(preds)
                    if len(hallucination_examples) < 5:
                        for p in preds:
                            smi = _generate_smiles(
                                numbers,
                                p["participants"],
                                p.get("reactant_connectivity", []),
                                p.get("product_connectivity", []),
                            )
                            hallucination_examples.append(
                                f"Run {run_dir} Frame {p.get('start_idx')}: Predicted {smi} (GT: no reactions)"
                            )
                            if len(hallucination_examples) >= 5:
                                break
                continue

            # Matching Logic (same as before)
            matched_pred_indices = set()
            matched_gt_indices = set()

            current_tp = 0

            for i, gt_event in enumerate(gts):
                for j, pred_event in enumerate(preds):
                    if j in matched_pred_indices:
                        continue

                    if _is_event_match(gt_event, pred_event, FRAME_TOLERANCE):
                        matched_pred_indices.add(j)
                        matched_gt_indices.add(i)
                        current_tp += 1

                        if len(match_examples) < 5:
                            lbl = (
                                gt_event.get("comments")
                                or gt_event.get("label")
                                or "unknown"
                            )
                            delta = int(pred_event.get("start_idx")) - int(
                                gt_event.get("start_idx")
                            )
                            match_examples.append(
                                f"Run {run_dir}: Correctly found '{lbl}' (Delta: {delta} frames)"
                            )
                        break

            fn_count = len(gts) - current_tp
            fp_count = len(preds) - current_tp

            total_tp += current_tp
            total_fp += fp_count
            total_fn += fn_count

            # Collect specific error examples for the LLM
            if len(hallucination_examples) < 5 and fp_count > 0:
                for j, p in enumerate(preds):
                    if j not in matched_pred_indices:
                        smi = _generate_smiles(
                            numbers,
                            p["participants"],
                            p.get("reactant_connectivity", []),
                            p.get("product_connectivity", []),
                        )
                        hallucination_examples.append(
                            f"Run {run_dir} Frame {p.get('start_idx')}: Predicted {smi} (Not in GT)"
                        )
                        if len(hallucination_examples) >= 5:
                            break

            if len(missed_examples) < 5 and fn_count > 0:
                for i, g in enumerate(gts):
                    if i not in matched_gt_indices:
                        lbl = g.get("comments") or g.get("label") or "unknown"
                        missed_examples.append(
                            f"Run {run_dir} Frame {g.get('start_idx')}: Missed '{lbl}'"
                        )
                        if len(missed_examples) >= 5:
                            break

        # 4. Metrics & Scoring
        precision = (
            total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0.0
        )
        recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 0.0
        f1 = (
            2 * (precision * recall) / (precision + recall)
            if (precision + recall) > 0
            else 0.0
        )

        eval_time = time.time() - start_time

        artifacts = {
            "metrics": f"TP={total_tp}, FP={total_fp}, FN={total_fn}",
            "precision": f"{precision:.3f}",
            "recall": f"{recall:.3f}",
            "F1": f"{f1:.3f}",
            "correct_no_reaction_runs": f"{correct_no_reaction}",
            "evaluated_runs": f"{len(selected_runs)}",
            "successful_samples": "\n".join(match_examples),
            "hallucination_samples": "\n".join(hallucination_examples),
            "missed_samples": "\n".join(missed_examples),
            "eval_time": f"{eval_time:.2f}s",
        }

        return EvaluationResult(
            metrics={
                "combined_score": f1,
                "precision": precision,
                "recall": recall,
                "f1": f1,
            },
            artifacts=artifacts,
        )

    except Exception as e:
        return EvaluationResult(
            metrics={"combined_score": 0.0, "error": "SystemError"},
            artifacts={"error_trace": traceback.format_exc()},
        )
