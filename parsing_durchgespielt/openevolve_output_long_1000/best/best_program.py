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

_BOND_SCALE_FORM = 1.03
_BOND_SCALE_BREAK = 1.33

_PAIR_OVERRIDES: Dict[Tuple[int, int], Tuple[float, float]] = {
    (Z_O, Z_S): (1.18, 1.55),
    (Z_S, Z_O): (1.18, 1.55),
    (Z_O, Z_O): (1.25, 1.55),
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

_WARMUP_FRAMES = 0
_SMOOTHING_WINDOW = 7
_MIN_PERSIST_FRAMES = 38
_REVERSION_CHECK_FRAMES = 130

_PRE_WINDOW = 18
_POST_WINDOW = 22
_MIN_PARTICIPANT_ATOMS = 2

_MAX_DEGREE: Dict[int, int] = {
    Z_H: 1,
    Z_C: 4,
    Z_O: 2,
    Z_S: 6,
}


def _covalent_radius(z: int) -> float:
    return _COVALENT_RADII.get(int(z), _DEFAULT_RADIUS)


def _compute_raw_adjacency(positions: np.ndarray, numbers: np.ndarray) -> np.ndarray:
    t_count, n_count, _ = positions.shape

    radii = np.array([_covalent_radius(int(z)) for z in numbers], dtype=np.float32)
    sum_radii = radii[:, None] + radii[None, :]
    thresh_form = sum_radii * _BOND_SCALE_FORM
    thresh_break = sum_radii * _BOND_SCALE_BREAK

    for (z1, z2), (sf, sb) in _PAIR_OVERRIDES.items():
        mask = (numbers == z1)[:, None] & (numbers == z2)[None, :]
        if np.any(mask):
            thresh_form[mask] = sum_radii[mask] * sf
            thresh_break[mask] = sum_radii[mask] * sb

    adj_series = np.zeros((t_count, n_count, n_count), dtype=bool)

    pos0 = positions[0]
    dist0 = np.linalg.norm(pos0[:, None, :] - pos0[None, :, :], axis=-1)
    adj_series[0] = (dist0 < thresh_form) & (dist0 > 0)

    for t in range(1, t_count):
        d = np.linalg.norm(positions[t, :, None] - positions[t, None, :], axis=-1)
        adj_series[t] = (adj_series[t - 1] & (d < thresh_break)) | (
            (~adj_series[t - 1]) & (d < thresh_form) & (d > 0)
        )

    return adj_series


def _apply_temporal_smoothing(adj_series: np.ndarray) -> List[np.ndarray]:
    t_count, _, _ = adj_series.shape
    if t_count < _SMOOTHING_WINDOW:
        return [adj_series[t] for t in range(t_count)]

    adj_float = adj_series.astype(np.float32)
    cumsum = np.cumsum(adj_float, axis=0)
    smoothed_counts = np.zeros_like(adj_float)
    w = _SMOOTHING_WINDOW

    smoothed_counts[:w] = cumsum[:w]
    smoothed_counts[w:] = cumsum[w:] - cumsum[:-w]

    divisors = np.arange(1, t_count + 1, dtype=np.float32)
    divisors[w:] = w
    means = smoothed_counts / divisors[:, None, None]
    adj_smoothed = means > 0.5
    return [adj_smoothed[t] for t in range(t_count)]


def _apply_temporal_smoothing_with_window(
    adj_series: np.ndarray, window: int
) -> List[np.ndarray]:
    t_count, _, _ = adj_series.shape
    if t_count < window:
        return [adj_series[t] for t in range(t_count)]
    adj_float = adj_series.astype(np.float32)
    cumsum = np.cumsum(adj_float, axis=0)
    smoothed_counts = np.zeros_like(adj_float)
    smoothed_counts[:window] = cumsum[:window]
    smoothed_counts[window:] = cumsum[window:] - cumsum[:-window]
    divisors = np.arange(1, t_count + 1, dtype=np.float32)
    divisors[window:] = window
    means = smoothed_counts / divisors[:, None, None]
    adj_smoothed = means > 0.5
    return [adj_smoothed[t] for t in range(t_count)]


def _detect_persistent_bond_events(adjacency: List[np.ndarray]) -> List[Dict[str, Any]]:
    t_count = len(adjacency)
    if t_count < 2:
        return []

    n_count = adjacency[0].shape[0]
    events: List[Dict[str, Any]] = []
    adj_stack = np.stack(adjacency, axis=0)

    for i in range(n_count):
        for j in range(i + 1, n_count):
            series = adj_stack[:, i, j]
            changes = np.where(series[:-1] != series[1:])[0] + 1

            for t_change in changes:
                if t_change < _WARMUP_FRAMES:
                    continue
                new_state = bool(series[t_change])
                end_check = min(t_count, t_change + _MIN_PERSIST_FRAMES)
                if end_check - t_change < _MIN_PERSIST_FRAMES:
                    continue
                if np.all(series[t_change:end_check] == new_state):
                    events.append(
                        {
                            "frame": int(t_change),
                            "pair": (i, j),
                            "kind": "form" if new_state else "break",
                        }
                    )
    return events


def _detect_persistent_bond_events_with_min_persist(
    adjacency: List[np.ndarray], min_persist_frames: int
) -> List[Dict[str, Any]]:
    t_count = len(adjacency)
    if t_count < 2:
        return []

    n_count = adjacency[0].shape[0]
    events: List[Dict[str, Any]] = []
    adj_stack = np.stack(adjacency, axis=0)

    for i in range(n_count):
        for j in range(i + 1, n_count):
            series = adj_stack[:, i, j]
            changes = np.where(series[:-1] != series[1:])[0] + 1

            # Detect reactions occurring at the very start of the trajectory
            check_init = min(t_count - 1, min_persist_frames)
            if series[0] != series[check_init]:
                t_changes = np.concatenate(([0], changes))
            else:
                t_changes = changes

            for t_change in t_changes:
                if t_change < _WARMUP_FRAMES:
                    continue
                new_state = bool(series[t_change])
                end_check = min(t_count, t_change + min_persist_frames)
                if end_check - t_change < min_persist_frames:
                    continue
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
    events: List[Dict[str, Any]], tolerance: int = 30
) -> List[Tuple[int, List[Dict[str, Any]]]]:
    if not events:
        return []

    events = sorted(events, key=lambda x: x["frame"])
    grouped: List[Tuple[int, List[Dict[str, Any]]]] = []
    current_group = [events[0]]

    for i in range(1, len(events)):
        ev = events[i]
        if ev["frame"] - current_group[-1]["frame"] <= tolerance:
            current_group.append(ev)
        else:
            avg_frame = int(np.mean([e["frame"] for e in current_group]))
            grouped.append((avg_frame, current_group))
            current_group = [ev]

    avg_frame = int(np.mean([e["frame"] for e in current_group]))
    grouped.append((avg_frame, current_group))
    return grouped


def _expand_participants(adj: np.ndarray, seeds: List[int]) -> List[int]:
    visited = set(seeds)
    stack = list(seeds)
    while stack:
        node = stack.pop()
        for n in np.where(adj[node])[0]:
            if n not in visited:
                visited.add(int(n))
                stack.append(int(n))
    return sorted(visited)


def _get_connectivity_list(adj: np.ndarray, participants: List[int]) -> List[List[int]]:
    conns: List[List[int]] = []
    p_sorted = sorted(participants)
    for i_idx, i in enumerate(p_sorted):
        for j in p_sorted[i_idx + 1 :]:
            if adj[i, j]:
                conns.append([int(i), int(j)])
    return conns


def _get_connectivity_tuple(
    adj: np.ndarray, participants: List[int]
) -> Tuple[Tuple[int, int], ...]:
    out: List[Tuple[int, int]] = []
    p_sorted = sorted(participants)
    for i_idx, i in enumerate(p_sorted):
        for j in p_sorted[i_idx + 1 :]:
            if adj[i, j]:
                out.append((int(i), int(j)))
    return tuple(out)


def _passes_valence(
    numbers: np.ndarray, participants: List[int], conn: Tuple[Tuple[int, int], ...]
) -> bool:
    degree: Dict[int, int] = {}
    for u, v in conn:
        degree[u] = degree.get(u, 0) + 1
        degree[v] = degree.get(v, 0) + 1
    for atom in participants:
        z = int(numbers[atom])
        max_d = _MAX_DEGREE.get(z)
        if max_d is not None and degree.get(atom, 0) > max_d:
            return False
    return True


def _jaccard(a: List[int], b: List[int]) -> float:
    sa, sb = set(a), set(b)
    u = sa | sb
    if not u:
        return 1.0
    return len(sa & sb) / len(u)


def _dedupe_reactions(
    reactions: List[Dict[str, Any]], frame_tol: int = 60
) -> List[Dict[str, Any]]:
    if not reactions:
        return reactions
    reactions = sorted(
        reactions, key=lambda r: (r["start_idx"], len(r["participants"]))
    )
    kept: List[Dict[str, Any]] = []
    for r in reactions:
        is_dup = False
        r_re = tuple(tuple(x) for x in r["reactant_connectivity"])
        r_pr = tuple(tuple(x) for x in r["product_connectivity"])
        for k in kept:
            k_re = tuple(tuple(x) for x in k["reactant_connectivity"])
            k_pr = tuple(tuple(x) for x in k["product_connectivity"])
            if abs(int(r["start_idx"]) - int(k["start_idx"])) > frame_tol:
                continue
            if (
                r_re == k_re
                and r_pr == k_pr
                # If connectivity is identical, it's the same event regardless of spectator fluctuations
                and _jaccard(r["participants"], k["participants"]) >= 0.1
            ):
                is_dup = True
                break
        if not is_dup:
            kept.append(r)
    return kept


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


def _is_small_oh_artifact(reaction: Dict[str, Any], numbers: np.ndarray) -> bool:
    participants = list(map(int, reaction.get("participants", [])))
    if not (2 <= len(participants) <= 8):
        return False
    return all(int(numbers[a]) in (Z_H, Z_O) for a in participants)


def _is_single_bond_break(reaction: Dict[str, Any]) -> bool:
    reactant, product = _connectivity_sets(reaction)
    return len(reactant - product) == 1 and len(product - reactant) == 0


def _is_single_bond_form(reaction: Dict[str, Any]) -> bool:
    reactant, product = _connectivity_sets(reaction)
    return len(product - reactant) == 1 and len(reactant - product) == 0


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


def _post_bond_run_length(
    adjacency: List[np.ndarray], bond: Tuple[int, int], frame: int
) -> int:
    u, v = int(bond[0]), int(bond[1])
    t = max(0, int(frame))
    t_count = len(adjacency)
    run = 0
    while t < t_count and bool(adjacency[t][u, v]):
        run += 1
        t += 1
    return run


def _collect_reactions_from_adjacency(
    adjacency: List[np.ndarray],
    numbers: np.ndarray,
    min_persist_frames: int,
    group_tolerance: int,
    reversion_check_frames: int,
    comments_prefix: str,
) -> List[Dict[str, Any]]:
    t_count = len(adjacency)
    raw_events = _group_events_by_frame(
        _detect_persistent_bond_events_with_min_persist(
            adjacency, min_persist_frames=min_persist_frames
        ),
        tolerance=group_tolerance,
    )
    reactions: List[Dict[str, Any]] = []
    for frame_idx, group in raw_events:
        all_seeds = set()
        active_pairs = set()
        for ev in group:
            i, j = ev["pair"]
            all_seeds.add(i)
            all_seeds.add(j)
            active_pairs.add((i, j))

        start_idx = max(0, frame_idx - _PRE_WINDOW)
        end_idx = min(t_count - 1, frame_idx + _POST_WINDOW)
        adj_start = adjacency[start_idx]
        adj_end = adjacency[end_idx]
        # Use union to ensure all atoms involved in either state are grouped
        adj_expand = adj_start | adj_end

        unprocessed_seeds = set(all_seeds)
        while unprocessed_seeds:
            seed = next(iter(unprocessed_seeds))
            participants = _expand_participants(adj_expand, [int(seed)])
            unprocessed_seeds -= unprocessed_seeds.intersection(set(participants))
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

            check_end = min(t_count, end_idx + reversion_check_frames)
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
                    "start_idx": start_idx,
                    "end_idx": end_idx,
                    "participants": participants,
                    "reactant_connectivity": _get_connectivity_list(
                        adj_start, participants
                    ),
                    "product_connectivity": _get_connectivity_list(
                        adj_end, participants
                    ),
                    "comments": f"{comments_prefix} frame ~{frame_idx}",
                }
            )
    return reactions


def _is_sulfur_recovery_candidate(
    reaction: Dict[str, Any], numbers: np.ndarray
) -> bool:
    parts = list(map(int, reaction.get("participants", [])))
    # DMS network: DMS(9), DMSO(10), DMSO2(11), radicals and clusters up to ~22.
    if not (8 <= len(parts) <= 22):
        return False
    has_s = any(int(numbers[a]) == Z_S for a in parts)
    has_c = any(int(numbers[a]) == Z_C for a in parts)
    if not (has_s and has_c):
        return False
    reactant, product = _connectivity_sets(reaction)
    added = product - reactant
    removed = reactant - product
    # Limit complexity of the recovered event to maintain precision
    if not (1 <= len(added) + len(removed) <= 6):
        return False
    # DMS backbone: S-C bonds are stable; breaks are almost always hallucinations
    for u, v in removed:
        if {int(numbers[u]), int(numbers[v])} == {Z_S, Z_C}:
            return False
    # Change must involve the sulfur or carbon organic backbone
    changed = added | removed
    return any(
        int(numbers[u]) in (Z_S, Z_C) or int(numbers[v]) in (Z_S, Z_C)
        for u, v in changed
    )


def _reaction_nearby(
    candidate: Dict[str, Any], existing: List[Dict[str, Any]], frame_tol: int = 80
) -> bool:
    c_re, c_pr = _connectivity_sets(candidate)
    for r in existing:
        if abs(int(candidate["start_idx"]) - int(r["start_idx"])) > frame_tol:
            continue
        r_re, r_pr = _connectivity_sets(r)
        if (
            c_re == r_re
            and c_pr == r_pr
            and _jaccard(candidate["participants"], r["participants"]) >= 0.8
        ):
            return True
    return False


def _apply_contextual_filters(
    reactions: List[Dict[str, Any]],
    numbers: np.ndarray,
    adjacency: List[np.ndarray],
    min_prior_bond_frames: int = 110,
) -> List[Dict[str, Any]]:
    if not reactions:
        return reactions

    kept: List[Dict[str, Any]] = []

    for reaction in reactions:
        if not _is_small_oh_artifact(reaction, numbers):
            kept.append(reaction)
            continue

        reactant, product = _connectivity_sets(reaction)
        removed = reactant - product
        added = product - reactant
        valid = True

        # O/H events must have significant history if breaking
        if removed:
            for b in removed:
                if (
                    _prior_bond_run_length(adjacency, b, int(reaction["start_idx"]))
                    < min_prior_bond_frames
                ):
                    valid = False
                    break
        # O/H events must be stable after forming
        if valid and added:
            for b in added:
                if _post_bond_run_length(adjacency, b, int(reaction["end_idx"])) < 65:
                    valid = False
                    break

        if valid:
            kept.append(reaction)

    return kept


def parse_md_trajectory(
    positions: np.ndarray, numbers: np.ndarray
) -> List[Dict[str, Any]]:
    positions = np.asarray(positions, dtype=np.float32)
    numbers = np.asarray(numbers, dtype=np.int32)
    t_count, _, _ = positions.shape

    if t_count < _MIN_PERSIST_FRAMES:
        return []

    raw_adj = _compute_raw_adjacency(positions, numbers)
    adjacency = _apply_temporal_smoothing(raw_adj)

    primary_reactions = _collect_reactions_from_adjacency(
        adjacency=adjacency,
        numbers=numbers,
        min_persist_frames=_MIN_PERSIST_FRAMES,
        group_tolerance=30,
        reversion_check_frames=_REVERSION_CHECK_FRAMES,
        comments_prefix="ManualOpt",
    )
    deduped_primary = _dedupe_reactions(primary_reactions, frame_tol=60)
    filtered_primary = _apply_contextual_filters(
        deduped_primary,
        numbers=numbers,
        adjacency=adjacency,
        min_prior_bond_frames=110,
    )

    # Recovery branch: permissive settings, then strict sulfur-specific acceptance.
    recovery_adjacency = _apply_temporal_smoothing_with_window(raw_adj, window=9)
    recovery_candidates = _collect_reactions_from_adjacency(
        adjacency=recovery_adjacency,
        numbers=numbers,
        min_persist_frames=32,
        group_tolerance=35,
        reversion_check_frames=180,
        comments_prefix="ManualRecovery",
    )
    accepted_recovery: List[Dict[str, Any]] = []
    for cand in recovery_candidates:
        if not _is_sulfur_recovery_candidate(cand, numbers):
            continue
        if _reaction_nearby(cand, filtered_primary, frame_tol=90):
            continue

        reactant, product = _connectivity_sets(cand)
        removed_bonds = reactant - product
        added_bonds = product - reactant

        valid_persistence = True
        for bond in removed_bonds:
            if (
                _prior_bond_run_length(recovery_adjacency, bond, int(cand["start_idx"]))
                < 35
            ):
                valid_persistence = False
                break
        if not valid_persistence:
            continue

        for bond in added_bonds:
            z1, z2 = sorted([int(numbers[bond[0]]), int(numbers[bond[1]])])
            # S-O additions are common transient artifacts; require higher stability but allow for real chemistry
            req_stability = 70 if (z1 == Z_O and z2 == Z_S) else 40
            if (
                _post_bond_run_length(recovery_adjacency, bond, int(cand["start_idx"]))
                < req_stability
            ):
                valid_persistence = False
                break
        if not valid_persistence:
            continue

        accepted_recovery.append(cand)

    merged = filtered_primary + accepted_recovery
    return _dedupe_reactions(merged, frame_tol=60)
