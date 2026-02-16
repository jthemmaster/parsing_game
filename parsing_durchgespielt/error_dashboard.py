#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import os
from collections import Counter
from evaluator import (
    FRAME_TOLERANCE,
    LABELS_FILE,
    RUNS_DIR,
    _is_event_match,
    _normalize_connectivity,
    _parse_xyz_trajectory,
)
import json


def _load_program(program_path: str):
    spec = importlib.util.spec_from_file_location("program", program_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "parse_md_trajectory"):
        raise ValueError("Program missing parse_md_trajectory")
    return module


def _event_signature(ev: dict) -> str:
    r = _normalize_connectivity(ev.get("reactant_connectivity", []))
    p = _normalize_connectivity(ev.get("product_connectivity", []))
    add = sorted(list(p - r))
    rem = sorted(list(r - p))
    return f"parts={len(ev.get('participants', []))} add={len(add)} rem={len(rem)}"


def _is_oh4(ev: dict, numbers) -> bool:
    parts = list(map(int, ev.get("participants", [])))
    if len(parts) != 4:
        return False
    return all(int(numbers[a]) in (1, 8) for a in parts)


def main():
    ap = argparse.ArgumentParser(description="Error dashboard for parser programs")
    ap.add_argument("--program", required=True, help="Path to parser .py file")
    ap.add_argument("--top", type=int, default=15, help="Top patterns to print")
    args = ap.parse_args()

    program = _load_program(os.path.abspath(args.program))
    with open(LABELS_FILE, "r") as f:
        labeled = json.load(f)

    miss_labels = Counter()
    fp_sig = Counter()
    fp_comments = Counter()
    miss_sig = Counter()
    fp_oh4 = 0
    tp = fp = fn = 0

    for entry in labeled:
        run = entry["run_dir"]
        xyz = os.path.join(RUNS_DIR, run, "run.xyz")
        positions, numbers = _parse_xyz_trajectory(xyz)
        preds = program.parse_md_trajectory(positions, numbers)
        gts = entry.get("reactions", [])

        used_pred = set()
        used_gt = set()
        for i, gt in enumerate(gts):
            for j, pred in enumerate(preds):
                if j in used_pred:
                    continue
                if _is_event_match(gt, pred, FRAME_TOLERANCE):
                    used_pred.add(j)
                    used_gt.add(i)
                    break

        tp += len(used_gt)
        fp += len(preds) - len(used_gt)
        fn += len(gts) - len(used_gt)

        for i, gt in enumerate(gts):
            if i in used_gt:
                continue
            miss_labels[gt.get("comments", "(no comment)")] += 1
            miss_sig[_event_signature(gt)] += 1

        for j, pred in enumerate(preds):
            if j in used_pred:
                continue
            fp_sig[_event_signature(pred)] += 1
            fp_comments[pred.get("comments", "(no comment)")] += 1
            if _is_oh4(pred, numbers):
                fp_oh4 += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    print("=== SCORE ===")
    print(f"TP={tp} FP={fp} FN={fn}")
    print(f"precision={precision:.4f} recall={recall:.4f} f1={f1:.4f}")
    print("")

    print(f"=== TOP MISSED LABELS (top {args.top}) ===")
    for label, cnt in miss_labels.most_common(args.top):
        print(f"{cnt:>3}  {label}")
    print("")

    print(f"=== TOP MISSED SIGNATURES (top {args.top}) ===")
    for sig, cnt in miss_sig.most_common(args.top):
        print(f"{cnt:>3}  {sig}")
    print("")

    print(f"=== TOP FALSE-POSITIVE SIGNATURES (top {args.top}) ===")
    for sig, cnt in fp_sig.most_common(args.top):
        print(f"{cnt:>3}  {sig}")
    print("")

    print(f"=== TOP FALSE-POSITIVE COMMENTS (top {args.top}) ===")
    for c, cnt in fp_comments.most_common(args.top):
        print(f"{cnt:>3}  {c}")
    print("")

    print(f"OH4 false positives: {fp_oh4}")


if __name__ == "__main__":
    main()
