#!/usr/bin/env python3
"""
Standalone evaluation script for reaction-parsing programs.

Usage:
    python evaluate_program.py --program initial_program.py
    python evaluate_program.py --program openevolve_output/best/best_program.py --verbose
    python evaluate_program.py --program initial_program.py --limit 10

Loads local XYZ trajectories + labeled_reactions.json, runs the parser,
and prints a detailed per-run comparison of ground truth vs predictions.
"""

import argparse
import importlib.util
import json
import os
import sys
import time
from typing import Dict, List, Tuple, Optional

import numpy as np

# Ensure imports work regardless of cwd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Reuse constants and helpers from evaluator.py
from evaluator import (
    RUNS_DIR,
    LABELS_FILE,
    FRAME_TOLERANCE,
    SYMBOL_TO_Z,
    _parse_xyz_trajectory,
    _normalize_connectivity,
    _is_event_match,
)

# Optional: RDKit for SMILES generation
try:
    from evaluator import _generate_smiles, HAS_RDKIT
except ImportError:
    HAS_RDKIT = False

    def _generate_smiles(numbers, participants, r_conn, p_conn):
        return "rdkit_unavailable"


# ── ANSI Colors ──────────────────────────────────────────────────────────────
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"


def _fmt_reaction(numbers, reaction: dict) -> str:
    """Format a single reaction dict into a readable one-liner."""
    parts = reaction.get("participants", [])
    start = reaction.get("start_idx", "?")
    end = reaction.get("end_idx", "?")
    comment = reaction.get("comments", "")

    smi = _generate_smiles(
        numbers,
        parts,
        reaction.get("reactant_connectivity", []),
        reaction.get("product_connectivity", []),
    )

    desc = f"frames {start}–{end}  atoms {parts}  SMILES: {smi}"
    if comment:
        desc += f'  "{comment}"'
    return desc


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate a reaction-parsing program against manually labeled ground truth."
    )
    parser.add_argument(
        "--program",
        required=True,
        help="Path to the Python file containing parse_md_trajectory().",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max number of labeled runs to evaluate (default: all).",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show per-run details even for correct runs with no issues.",
    )
    args = parser.parse_args()

    # ── Load program ─────────────────────────────────────────────────────
    program_path = os.path.abspath(args.program)
    if not os.path.exists(program_path):
        print(f"{RED}Error:{RESET} File not found: {program_path}")
        sys.exit(1)

    spec = importlib.util.spec_from_file_location("program", program_path)
    program = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(program)
    except Exception as e:
        print(f"{RED}Error loading program:{RESET} {e}")
        sys.exit(1)

    if not hasattr(program, "parse_md_trajectory"):
        print(
            f"{RED}Error:{RESET} Function 'parse_md_trajectory' not found in {args.program}"
        )
        sys.exit(1)

    # ── Load ground truth ────────────────────────────────────────────────
    if not os.path.exists(LABELS_FILE):
        print(f"{RED}Error:{RESET} Labels file not found: {LABELS_FILE}")
        sys.exit(1)

    with open(LABELS_FILE, "r") as f:
        labeled_data = json.load(f)

    if args.limit:
        labeled_data = labeled_data[: args.limit]

    print(f"\n{BOLD}{'═' * 70}{RESET}")
    print(f"{BOLD}  Reaction Parser Evaluation{RESET}")
    print(f"{BOLD}{'═' * 70}{RESET}")
    print(f"  Program:      {CYAN}{args.program}{RESET}")
    print(f"  Labels:       {CYAN}{LABELS_FILE}{RESET}")
    print(f"  Runs dir:     {CYAN}{RUNS_DIR}{RESET}")
    print(f"  Labeled runs: {CYAN}{len(labeled_data)}{RESET}")
    print(f"  Frame tol:    {CYAN}{FRAME_TOLERANCE}{RESET}")
    print(f"{BOLD}{'═' * 70}{RESET}\n")

    # ── Evaluation loop ──────────────────────────────────────────────────
    total_tp, total_fp, total_fn = 0, 0, 0
    correct_no_reaction = 0
    wrong_no_reaction = 0  # GT has reactions but parser found 0
    skipped = 0
    start_time = time.time()

    for entry in labeled_data:
        run_dir = entry["run_dir"]
        gts = entry.get("reactions", [])
        xyz_path = os.path.join(RUNS_DIR, run_dir, "run.xyz")

        # ── Load trajectory ──────────────────────────────────────────
        if not os.path.exists(xyz_path):
            print(f"  {DIM}[SKIP] {run_dir} — run.xyz not found{RESET}")
            skipped += 1
            continue

        positions, numbers = _parse_xyz_trajectory(xyz_path)
        if positions is None or numbers is None:
            print(f"  {DIM}[SKIP] {run_dir} — failed to parse XYZ{RESET}")
            skipped += 1
            continue

        n_frames = positions.shape[0]
        n_atoms = positions.shape[1]

        # ── Run parser ───────────────────────────────────────────────
        try:
            preds = program.parse_md_trajectory(positions, numbers)
        except Exception as e:
            preds = []
            print(f"  {RED}[CRASH] {run_dir} — parser raised: {e}{RESET}")

        # ── Match predictions to ground truth ────────────────────────
        matched_pred = set()
        matched_gt = set()

        for i, gt_ev in enumerate(gts):
            for j, pred_ev in enumerate(preds):
                if j in matched_pred:
                    continue
                if _is_event_match(gt_ev, pred_ev, FRAME_TOLERANCE):
                    matched_pred.add(j)
                    matched_gt.add(i)
                    break

        tp = len(matched_gt)
        fp = len(preds) - tp
        fn = len(gts) - tp

        total_tp += tp
        total_fp += fp
        total_fn += fn

        # ── Determine run status ─────────────────────────────────────
        is_no_reaction_gt = len(gts) == 0

        if is_no_reaction_gt and len(preds) == 0:
            correct_no_reaction += 1
            status = f"{GREEN}✓ CORRECT (no reactions){RESET}"
        elif is_no_reaction_gt and len(preds) > 0:
            wrong_no_reaction += 1
            status = f"{RED}✗ FALSE POSITIVES on no-reaction run ({len(preds)} predicted){RESET}"
        elif tp == len(gts) and fp == 0:
            status = f"{GREEN}✓ PERFECT ({tp}/{len(gts)} matched, 0 FP){RESET}"
        elif tp == len(gts) and fp > 0:
            status = f"{YELLOW}~ ALL FOUND but {fp} extra FP ({tp}/{len(gts)} matched){RESET}"
        elif tp > 0:
            status = f"{YELLOW}~ PARTIAL ({tp}/{len(gts)} matched, {fp} FP, {fn} missed){RESET}"
        else:
            status = f"{RED}✗ MISSED ALL ({len(gts)} GT reactions, {len(preds)} predictions){RESET}"

        # ── Print run header ─────────────────────────────────────────
        is_perfect = (tp == len(gts) and fp == 0) or (
            is_no_reaction_gt and len(preds) == 0
        )

        if not is_perfect or args.verbose:
            print(f"  {BOLD}┌─ {run_dir}{RESET}  ({n_frames} frames, {n_atoms} atoms)")
            print(f"  │  {status}")

            # Show matched reactions
            if tp > 0:
                print(f"  │")
                print(f"  │  {GREEN}Matched ({tp}):{RESET}")
                for i in sorted(matched_gt):
                    gt_desc = _fmt_reaction(numbers, gts[i])
                    print(f"  │    {GREEN}GT:   {gt_desc}{RESET}")
                    # Find the matching pred
                    for j, pred_ev in enumerate(preds):
                        if j in matched_pred and _is_event_match(
                            gts[i], pred_ev, FRAME_TOLERANCE
                        ):
                            pred_desc = _fmt_reaction(numbers, pred_ev)
                            print(f"  │    {GREEN}Pred: {pred_desc}{RESET}")
                            break

            # Show missed GT reactions
            if fn > 0:
                print(f"  │")
                print(f"  │  {RED}Missed ({fn}):{RESET}")
                for i, gt_ev in enumerate(gts):
                    if i not in matched_gt:
                        gt_desc = _fmt_reaction(numbers, gt_ev)
                        print(f"  │    {RED}GT: {gt_desc}{RESET}")

            # Show false positive predictions
            if fp > 0:
                print(f"  │")
                print(f"  │  {YELLOW}False Positives ({fp}):{RESET}")
                for j, pred_ev in enumerate(preds):
                    if j not in matched_pred:
                        pred_desc = _fmt_reaction(numbers, pred_ev)
                        print(f"  │    {YELLOW}Pred: {pred_desc}{RESET}")

            print(f"  └{'─' * 60}")
            print()
        else:
            # Compact line for perfect runs
            print(f"  {GREEN}✓{RESET} {run_dir}: {status}")

    # ── Summary ──────────────────────────────────────────────────────────
    elapsed = time.time() - start_time
    precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0.0
    recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )

    total_gt = total_tp + total_fn
    total_pred = total_tp + total_fp

    print(f"\n{BOLD}{'═' * 70}{RESET}")
    print(f"{BOLD}  RESULTS{RESET}")
    print(f"{BOLD}{'═' * 70}{RESET}")
    print(
        f"  Runs evaluated:         {len(labeled_data) - skipped}  (skipped: {skipped})"
    )
    print(
        f"  No-reaction runs:       {correct_no_reaction} correct, {wrong_no_reaction} with false alarms"
    )
    print()
    print(f"  Ground truth reactions:  {total_gt}")
    print(f"  Predicted reactions:     {total_pred}")
    print()
    print(f"  {GREEN}True Positives (TP):   {total_tp}{RESET}")
    print(f"  {YELLOW}False Positives (FP):  {total_fp}{RESET}")
    print(f"  {RED}False Negatives (FN):  {total_fn}{RESET}")
    print()
    print(f"  {BOLD}Precision:  {precision:.3f}{RESET}")
    print(f"  {BOLD}Recall:     {recall:.3f}{RESET}")
    print(f"  {BOLD}F1 Score:   {f1:.3f}{RESET}")
    print()
    print(f"  Time: {elapsed:.1f}s")
    print(f"{BOLD}{'═' * 70}{RESET}\n")


if __name__ == "__main__":
    main()
