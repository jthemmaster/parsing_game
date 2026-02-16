from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
from ase.data import atomic_numbers

Z_H, Z_C, Z_N, Z_O, Z_F, Z_P, Z_S, Z_Cl = (
    atomic_numbers[s] for s in ["H", "C", "N", "O", "F", "P", "S", "Cl"]
)

_COVALENT_RADII: Dict[int, float] = {
    Z_H: 0.31,
    Z_C: 0.76,
    Z_N: 0.71,
    Z_O: 0.66,
    Z_F: 0.57,
    Z_P: 1.07,
    Z_S: 1.10,
    Z_Cl: 1.02,
}
_DEFAULT_RADIUS = 0.75

_BASE_PAIR_OVERRIDES: Dict[Tuple[int, int], Tuple[float, float]] = {
    (Z_S, Z_S): (1.15, 1.60),
    (Z_H, Z_O): (1.10, 1.50),
    (Z_O, Z_H): (1.10, 1.50),
    (Z_C, Z_H): (1.10, 1.50),
    (Z_H, Z_C): (1.10, 1.50),
    (Z_C, Z_S): (1.10, 1.50),
    (Z_S, Z_C): (1.10, 1.50),
    (Z_C, Z_O): (1.15, 1.50),
    (Z_O, Z_C): (1.15, 1.50),
}

_CONFIGS: List[Dict[str, Any]] = [
    # conservative / precision-first
    {
        "name": "cons",
        "bond_scale_form": 1.03,
        "bond_scale_break": 1.33,
        "oo_form": 1.14,
        "oo_break": 1.55,
        "os_form": 1.18,
        "os_break": 1.60,
        "smoothing_window": 11,
        "min_persist_frames": 45,
        "reversion_check_frames": 350,
        "group_tolerance": 30,
    },
    # balanced
    {
        "name": "bal",
        "bond_scale_form": 1.04,
        "bond_scale_break": 1.35,
        "oo_form": 1.13,
        "oo_break": 1.55,
        "os_form": 1.18,
        "os_break": 1.60,
        "smoothing_window": 11,
        "min_persist_frames": 45,
        "reversion_check_frames": 350,
        "group_tolerance": 30,
    },
    # permissive / recall booster
    {
        "name": "recall",
        "bond_scale_form": 1.05,
        "bond_scale_break": 1.35,
        "oo_form": 1.15,
        "oo_break": 1.58,
        "os_form": 1.20,
        "os_break": 1.60,
        "smoothing_window": 9,
        "min_persist_frames": 35,
        "reversion_check_frames": 260,
        "group_tolerance": 35,
    },
]

_PRE_WINDOW = 15
_POST_WINDOW = 15
_MIN_PARTICIPANT_ATOMS = 2
_WARMUP_FRAMES = 0

_MAX_DEGREE: Dict[int, int] = {Z_H: 1, Z_C: 4, Z_O: 2, Z_S: 4}

# Learned-by-search acceptance settings
_SOURCE_WEIGHT = {"cons": 0.45, "bal": 0.25, "recall": 0.05}
_MIN_PRIOR_BOND_FRAMES_OH4_BREAK = 100
_ACCEPT_SCORE = 0.55


def _covalent_radius(z: int) -> float:
    return _COVALENT_RADII.get(int(z), _DEFAULT_RADIUS)


def _pair_overrides_for_config(
    cfg: Dict[str, Any],
) -> Dict[Tuple[int, int], Tuple[float, float]]:
    out = dict(_BASE_PAIR_OVERRIDES)
    out[(Z_O, Z_O)] = (cfg["oo_form"], cfg["oo_break"])
    out[(Z_O, Z_S)] = (cfg["os_form"], cfg["os_break"])
    out[(Z_S, Z_O)] = (cfg["os_form"], cfg["os_break"])
    return out


def _compute_raw_adjacency(
    positions: np.ndarray, numbers: np.ndarray, cfg: Dict[str, Any]
) -> np.ndarray:
    t_count, n_count, _ = positions.shape
    radii = np.array([_covalent_radius(int(z)) for z in numbers], dtype=np.float32)
    sum_radii = radii[:, None] + radii[None, :]
    thresh_form = sum_radii * float(cfg["bond_scale_form"])
    thresh_break = sum_radii * float(cfg["bond_scale_break"])

    for (z1, z2), (sf, sb) in _pair_overrides_for_config(cfg).items():
        mask = (numbers == z1)[:, None] & (numbers == z2)[None, :]
        if np.any(mask):
            thresh_form[mask] = sum_radii[mask] * sf
            thresh_break[mask] = sum_radii[mask] * sb

    adj_series = np.zeros((t_count, n_count, n_count), dtype=bool)
    d0 = np.linalg.norm(positions[0][:, None, :] - positions[0][None, :, :], axis=-1)
    adj_series[0] = (d0 < thresh_form) & (d0 > 0)

    for t in range(1, t_count):
        d = np.linalg.norm(positions[t, :, None] - positions[t, None, :], axis=-1)
        adj_series[t] = (adj_series[t - 1] & (d < thresh_break)) | (
            (~adj_series[t - 1]) & (d < thresh_form) & (d > 0)
        )
    return adj_series


def _apply_temporal_smoothing(adj_series: np.ndarray, window: int) -> List[np.ndarray]:
    t_count, _, _ = adj_series.shape
    if t_count < window:
        return [adj_series[t] for t in range(t_count)]
    x = adj_series.astype(np.float32)
    cumsum = np.cumsum(x, axis=0)
    counts = np.zeros_like(x)
    counts[:window] = cumsum[:window]
    counts[window:] = cumsum[window:] - cumsum[:-window]
    divisors = np.arange(1, t_count + 1, dtype=np.float32)
    divisors[window:] = window
    means = counts / divisors[:, None, None]
    out = means > 0.5
    return [out[t] for t in range(t_count)]


def _detect_persistent_bond_events(
    adjacency: List[np.ndarray], min_persist_frames: int
) -> List[Dict[str, Any]]:
    t_count = len(adjacency)
    if t_count < 2:
        return []
    n_count = adjacency[0].shape[0]
    adj_stack = np.stack(adjacency, axis=0)
    events: List[Dict[str, Any]] = []
    for i in range(n_count):
        for j in range(i + 1, n_count):
            series = adj_stack[:, i, j]
            changes = np.where(series[:-1] != series[1:])[0] + 1
            for t_change in changes:
                if t_change < _WARMUP_FRAMES:
                    continue
                end_check = min(t_count, t_change + min_persist_frames)
                if end_check - t_change < min_persist_frames:
                    continue
                new_state = bool(series[t_change])
                if np.all(series[t_change:end_check] == new_state):
                    events.append(
                        {
                            "frame": int(t_change),
                            "pair": (i, j),
                            "kind": "form" if new_state else "break",
                        }
                    )
    return events


def _group_events_by_frame(
    events: List[Dict[str, Any]], tolerance: int
) -> List[Tuple[int, List[Dict[str, Any]]]]:
    if not events:
        return []
    events = sorted(events, key=lambda e: e["frame"])
    grouped: List[Tuple[int, List[Dict[str, Any]]]] = []
    current = [events[0]]
    for ev in events[1:]:
        if ev["frame"] - current[-1]["frame"] <= tolerance:
            current.append(ev)
        else:
            grouped.append((int(np.mean([x["frame"] for x in current])), current))
            current = [ev]
    grouped.append((int(np.mean([x["frame"] for x in current])), current))
    return grouped


def _expand_participants(adj: np.ndarray, seeds: List[int]) -> List[int]:
    visited = set(seeds)
    stack = list(seeds)
    while stack:
        node = stack.pop()
        for n in np.where(adj[node])[0]:
            n = int(n)
            if n not in visited:
                visited.add(n)
                stack.append(n)
    return sorted(visited)


def _get_connectivity_list(adj: np.ndarray, participants: List[int]) -> List[List[int]]:
    out: List[List[int]] = []
    p = sorted(participants)
    for i_idx, i in enumerate(p):
        for j in p[i_idx + 1 :]:
            if adj[i, j]:
                out.append([int(i), int(j)])
    return out


def _get_connectivity_tuple(
    adj: np.ndarray, participants: List[int]
) -> Tuple[Tuple[int, int], ...]:
    out: List[Tuple[int, int]] = []
    p = sorted(participants)
    for i_idx, i in enumerate(p):
        for j in p[i_idx + 1 :]:
            if adj[i, j]:
                out.append((int(i), int(j)))
    return tuple(out)


def _connectivity_sets(
    reaction: Dict[str, Any],
) -> Tuple[set[Tuple[int, int]], set[Tuple[int, int]]]:
    reactant = {
        tuple(sorted((int(u), int(v))))
        for u, v in reaction.get("reactant_connectivity", [])
    }
    product = {
        tuple(sorted((int(u), int(v))))
        for u, v in reaction.get("product_connectivity", [])
    }
    return reactant, product


def _passes_valence(
    numbers: np.ndarray, participants: List[int], conn: Tuple[Tuple[int, int], ...]
) -> bool:
    degree: Dict[int, int] = {}
    for u, v in conn:
        degree[u] = degree.get(u, 0) + 1
        degree[v] = degree.get(v, 0) + 1
    for atom in participants:
        max_d = _MAX_DEGREE.get(int(numbers[atom]))
        if max_d is not None and degree.get(atom, 0) > max_d:
            return False
    return True


def _is_oh4_single_break(reaction: Dict[str, Any], numbers: np.ndarray) -> bool:
    participants = list(map(int, reaction.get("participants", [])))
    if len(participants) != 4:
        return False
    if any(int(numbers[a]) not in (Z_H, Z_O) for a in participants):
        return False
    reactant, product = _connectivity_sets(reaction)
    return (
        len(reactant - product) == 1
        and len(product - reactant) == 0
        and len(reactant ^ product) == 1
    )


def _prior_bond_run_length(
    adjacency: List[np.ndarray], bond: Tuple[int, int], frame: int
) -> int:
    u, v = int(bond[0]), int(bond[1])
    t = max(0, int(frame) - 1)
    run = 0
    while t >= 0 and bool(adjacency[t][u, v]):
        run += 1
        t -= 1
    return run


def _jaccard(a: List[int], b: List[int]) -> float:
    sa, sb = set(a), set(b)
    u = sa | sb
    if not u:
        return 1.0
    return len(sa & sb) / len(u)


def _support_count(
    candidates: List[Dict[str, Any]], idx: int, frame_tol: int = 80
) -> int:
    c = candidates[idx]
    c_re, c_pr = _connectivity_sets(c)
    count = 0
    for j, other in enumerate(candidates):
        if j == idx:
            continue
        if abs(int(c["start_idx"]) - int(other["start_idx"])) > frame_tol:
            continue
        o_re, o_pr = _connectivity_sets(other)
        if (
            c_re == o_re
            and c_pr == o_pr
            and _jaccard(c["participants"], other["participants"]) >= 0.75
        ):
            count += 1
    return count


def _score_candidate(
    cand: Dict[str, Any],
    candidates: List[Dict[str, Any]],
    idx: int,
    numbers: np.ndarray,
    adjacency: List[np.ndarray],
) -> float:
    source = str(cand.get("_source", "bal"))
    score = _SOURCE_WEIGHT.get(source, 0.0)

    participants = list(map(int, cand.get("participants", [])))
    reactant, product = _connectivity_sets(cand)
    changed = reactant ^ product
    added = product - reactant
    removed = reactant - product
    changed_count = len(changed)

    score += min(0.30, 0.10 * _support_count(candidates, idx))
    if changed_count <= 2:
        score += 0.12
    if changed_count >= 4:
        score -= 0.20
    if len(participants) >= 10:
        score += 0.08

    has_sulfur_or_carbon = any(int(numbers[a]) in (Z_C, Z_S) for a in participants)
    if has_sulfur_or_carbon and changed_count <= 3:
        score += 0.10

    if _is_oh4_single_break(cand, numbers):
        bond = next(iter(removed))
        prior_frames = _prior_bond_run_length(adjacency, bond, int(cand["start_idx"]))
        score += min(0.15, 0.0015 * prior_frames)
        if prior_frames < _MIN_PRIOR_BOND_FRAMES_OH4_BREAK:
            score -= 0.80

    if len(added) == 1 and len(removed) == 0:
        score += 0.05
    if len(removed) == 1 and len(added) == 0:
        score += 0.03

    return score


def _dedupe_reactions(
    reactions: List[Dict[str, Any]], frame_tol: int = 60
) -> List[Dict[str, Any]]:
    if not reactions:
        return reactions
    reactions = sorted(
        reactions, key=lambda r: (int(r["start_idx"]), len(r["participants"]))
    )
    kept: List[Dict[str, Any]] = []
    for r in reactions:
        is_dup = False
        r_re, r_pr = _connectivity_sets(r)
        for k in kept:
            if abs(int(r["start_idx"]) - int(k["start_idx"])) > frame_tol:
                continue
            k_re, k_pr = _connectivity_sets(k)
            if (
                r_re == k_re
                and r_pr == k_pr
                and _jaccard(r["participants"], k["participants"]) >= 0.9
            ):
                is_dup = True
                break
        if not is_dup:
            kept.append(r)
    return kept


def _run_config(
    positions: np.ndarray, numbers: np.ndarray, cfg: Dict[str, Any]
) -> Tuple[List[Dict[str, Any]], List[np.ndarray]]:
    t_count, _, _ = positions.shape
    raw_adj = _compute_raw_adjacency(positions, numbers, cfg)
    adjacency = _apply_temporal_smoothing(raw_adj, int(cfg["smoothing_window"]))
    raw_events = _detect_persistent_bond_events(
        adjacency, int(cfg["min_persist_frames"])
    )
    grouped = _group_events_by_frame(raw_events, int(cfg["group_tolerance"]))

    reactions: List[Dict[str, Any]] = []
    for frame_idx, group in grouped:
        seeds = set()
        active_pairs = set()
        for ev in group:
            i, j = ev["pair"]
            seeds.add(i)
            seeds.add(j)
            active_pairs.add((i, j))

        start_idx = max(0, frame_idx - _PRE_WINDOW)
        end_idx = min(t_count - 1, frame_idx + _POST_WINDOW)
        adj_start = adjacency[start_idx]
        adj_end = adjacency[end_idx]

        adj_stable = adj_start & adj_end
        adj_expand = adj_stable.copy()
        for i, j in active_pairs:
            adj_expand[i, j] = True
            adj_expand[j, i] = True

        unprocessed = set(seeds)
        while unprocessed:
            seed = next(iter(unprocessed))
            participants = _expand_participants(adj_expand, [int(seed)])
            unprocessed -= unprocessed.intersection(set(participants))
            if len(participants) < _MIN_PARTICIPANT_ATOMS:
                continue

            react_t = _get_connectivity_tuple(adj_start, participants)
            prod_t = _get_connectivity_tuple(adj_end, participants)
            if react_t == prod_t:
                continue
            if not _passes_valence(numbers, participants, react_t):
                continue
            if not _passes_valence(numbers, participants, prod_t):
                continue

            check_end = min(t_count, end_idx + int(cfg["reversion_check_frames"]))
            reverted = False
            if check_end > end_idx + 10:
                for t_check in range(end_idx, check_end, 10):
                    if (
                        _get_connectivity_tuple(adjacency[t_check], participants)
                        == react_t
                    ):
                        reverted = True
                        break
            if reverted:
                continue

            reactions.append(
                {
                    "start_idx": int(start_idx),
                    "end_idx": int(end_idx),
                    "participants": participants,
                    "reactant_connectivity": _get_connectivity_list(
                        adj_start, participants
                    ),
                    "product_connectivity": _get_connectivity_list(
                        adj_end, participants
                    ),
                    "comments": f"ManualV2_{cfg['name']} frame~{frame_idx}",
                    "_source": cfg["name"],
                }
            )

    return reactions, adjacency


def parse_md_trajectory(
    positions: np.ndarray, numbers: np.ndarray
) -> List[Dict[str, Any]]:
    positions = np.asarray(positions, dtype=np.float32)
    numbers = np.asarray(numbers, dtype=np.int32)
    t_count, _, _ = positions.shape
    if t_count < 30:
        return []

    all_candidates: List[Dict[str, Any]] = []
    adjacency_by_source: Dict[str, List[np.ndarray]] = {}
    for cfg in _CONFIGS:
        reactions, adjacency = _run_config(positions, numbers, cfg)
        adjacency_by_source[cfg["name"]] = adjacency
        all_candidates.extend(reactions)

    if not all_candidates:
        return []

    deduped = _dedupe_reactions(all_candidates, frame_tol=45)

    accepted: List[Dict[str, Any]] = []
    for i, cand in enumerate(deduped):
        source = str(cand.get("_source", "bal"))
        adjacency = adjacency_by_source.get(
            source, adjacency_by_source[_CONFIGS[0]["name"]]
        )
        score = _score_candidate(cand, deduped, i, numbers=numbers, adjacency=adjacency)
        if score >= _ACCEPT_SCORE:
            accepted.append(cand)

    final = _dedupe_reactions(accepted, frame_tol=60)

    # Strip internal fields before returning to evaluator.
    for r in final:
        if "_source" in r:
            del r["_source"]
    return final
