from __future__ import annotations

from typing import Any, Dict, List, Tuple, Optional
import numpy as np
from ase.data import atomic_numbers

# ───────────────────  ATOMIC NUMBERS (From ASE)  ──────────────────────
Z_H, Z_C, Z_N, Z_O, Z_F, Z_P, Z_S, Z_Cl = (
    atomic_numbers[s] for s in ['H', 'C', 'N', 'O', 'F', 'P', 'S', 'Cl']
)

# We keep custom radii here to handle specific MD conditions (e.g. Hypervalent S)
_COVALENT_RADII: Dict[int, float] = {
    Z_H: 0.31,
    Z_C: 0.76,
    Z_N: 0.71,
    Z_O: 0.66,
    Z_F: 0.57,
    Z_P: 1.07,
    Z_S: 1.10, # Reverted to 1.10 to improve precision
    Z_Cl: 1.02,
}
_DEFAULT_RADIUS = 0.75

# 1. THRESHOLDS
# Form: 1.05 (Relaxed to ensure formation detection).
# Break: 1.35 (Stronger hysteresis to prevent noise breaks).
_BOND_SCALE_FORM = 1.05
_BOND_SCALE_BREAK = 1.35

# 2. PAIR OVERRIDES
_PAIR_OVERRIDES: Dict[Tuple[int, int], Tuple[float, float]] = {
    # S-O: Adduct bond is long (2.0-2.5A). Form 1.20 (~2.11A), Break 1.60 (~2.81A).
    (Z_O, Z_S): (1.20, 1.60), (Z_S, Z_O): (1.20, 1.60),
    # O-O: Catch OOOH/H2O2 (Form 1.15). Stable Break (1.55).
    (Z_O, Z_O): (1.15, 1.55),
    # S-S: Standard loose
    (Z_S, Z_S): (1.15, 1.60),
    # H-O: Allow vibration (Break 1.50)
    (Z_H, Z_O): (1.10, 1.50), (Z_O, Z_H): (1.10, 1.50),
    # C-H: Tighter formation (1.10) to avoid noise, loose break (1.50) to keep methyls.
    (Z_C, Z_H): (1.10, 1.50), (Z_H, Z_C): (1.10, 1.50),
    # C-S: Backbone stability
    (Z_C, Z_S): (1.10, 1.50), (Z_S, Z_C): (1.10, 1.50),
    # C-O: Ensure oxidation products are caught
    (Z_C, Z_O): (1.15, 1.50), (Z_O, Z_C): (1.15, 1.50),
}

# 3. TIMING & FILTERS
_WARMUP_FRAMES = 0          # Must be 0 to catch reactions at start
_SMOOTHING_WINDOW = 11      # Optimal for 100-500 frame trajectories
_MIN_PERSIST_FRAMES = 45    # High persistence to eliminate hallucinations
_REVERSION_CHECK_FRAMES = 300 # Stronger reversion check for temporary adducts

_PRE_WINDOW = 15
_POST_WINDOW = 15
_MIN_PARTICIPANT_ATOMS = 2


def _covalent_radius(z: int) -> float:
    return _COVALENT_RADII.get(int(z), _DEFAULT_RADIUS)


def _compute_raw_adjacency(
    positions: np.ndarray,
    numbers: np.ndarray,
) -> np.ndarray:
    """
    Compute raw boolean adjacency matrix series.
    """
    T, N, _ = positions.shape
    
    radii = np.array([_covalent_radius(int(z)) for z in numbers], dtype=np.float32)
    sum_radii = radii[:, None] + radii[None, :]
    
    thresh_form = sum_radii * _BOND_SCALE_FORM
    thresh_break = sum_radii * _BOND_SCALE_BREAK
    
    for (z1, z2), (sf, sb) in _PAIR_OVERRIDES.items():
        mask = (numbers == z1)[:, None] & (numbers == z2)[None, :]
        if np.any(mask):
            thresh_form[mask] = sum_radii[mask] * sf
            thresh_break[mask] = sum_radii[mask] * sb
            
    adj_series = np.zeros((T, N, N), dtype=bool)
    
    # Initial frame
    pos0 = positions[0]
    dist0 = np.linalg.norm(pos0[:, None, :] - pos0[None, :, :], axis=-1)
    adj_series[0] = (dist0 < thresh_form) & (dist0 > 0)
    
    # Loop
    for t in range(1, T):
        d = np.linalg.norm(positions[t, :, None] - positions[t, None, :], axis=-1)
        adj_series[t] = (adj_series[t-1] & (d < thresh_break)) | ((~adj_series[t-1]) & (d < thresh_form) & (d > 0))

    return adj_series


def _apply_temporal_smoothing(adj_series: np.ndarray) -> List[np.ndarray]:
    """Majority vote smoothing."""
    T, N, _ = adj_series.shape
    if T < _SMOOTHING_WINDOW:
        return [adj_series[t] for t in range(T)]

    adj_float = adj_series.astype(np.float32)
    cumsum = np.cumsum(adj_float, axis=0)
    smoothed_counts = np.zeros_like(adj_float)
    w = _SMOOTHING_WINDOW
    
    smoothed_counts[:w] = cumsum[:w]
    smoothed_counts[w:] = cumsum[w:] - cumsum[:-w]
    
    divisors = np.arange(1, T + 1, dtype=np.float32)
    divisors[w:] = w
    divisors = divisors[:, None, None]
    
    means = smoothed_counts / divisors
    adj_smoothed = (means > 0.5)
    
    return [adj_smoothed[t] for t in range(T)]


def _detect_persistent_bond_events(
    adjacency: List[np.ndarray],
) -> List[Dict[str, Any]]:
    """Find bond changes that stick."""
    T = len(adjacency)
    if T < 2: return []

    N = adjacency[0].shape[0]
    events = []
    adj_stack = np.stack(adjacency, axis=0)

    for i in range(N):
        for j in range(i + 1, N):
            series = adj_stack[:, i, j]
            changes = np.where(series[:-1] != series[1:])[0] + 1
            
            for t_change in changes:
                # Warmup Filter: Ignore anything in the first N frames
                if t_change < _WARMUP_FRAMES:
                    continue

                new_state = series[t_change]
                end_check = min(T, t_change + _MIN_PERSIST_FRAMES)
                
                if end_check - t_change < _MIN_PERSIST_FRAMES:
                    continue

                window = series[t_change:end_check]
                if np.all(window == new_state):
                    kind = "form" if new_state else "break"
                    events.append({"frame": int(t_change), "pair": (i, j), "kind": kind})
    return events


def _group_events_by_frame(
    events: List[Dict[str, Any]],
    tolerance: int = 20
) -> List[Tuple[int, List[Dict[str, Any]]]]:
    """Group events."""
    if not events: return []
    events = sorted(events, key=lambda x: x["frame"])
    grouped = []
    current_group = [events[0]]
    
    for i in range(1, len(events)):
        ev = events[i]
        prev_ev = current_group[-1]
        if ev["frame"] - prev_ev["frame"] <= tolerance:
            current_group.append(ev)
        else:
            avg_frame = int(np.mean([e["frame"] for e in current_group]))
            grouped.append((avg_frame, current_group))
            current_group = [ev]
            
    if current_group:
        avg_frame = int(np.mean([e["frame"] for e in current_group]))
        grouped.append((avg_frame, current_group))
    return grouped


def _expand_participants(adj: np.ndarray, seeds: List[int]) -> List[int]:
    if not seeds: return []
    visited = set(seeds)
    stack = list(seeds)
    while stack:
        node = stack.pop()
        neighbors = np.where(adj[node])[0]
        for n in neighbors:
            if n not in visited:
                visited.add(n)
                stack.append(n)
    return sorted(list(visited))


def _get_connectivity_list(adj: np.ndarray, participants: List[int]) -> List[List[int]]:
    conns = []
    p_sorted = sorted(participants)
    for i_idx, i in enumerate(p_sorted):
        for j in p_sorted[i_idx+1:]:
            if adj[i, j]:
                conns.append([int(i), int(j)])
    return conns

def _get_connectivity_tuple(adj: np.ndarray, participants: List[int]) -> Tuple[Tuple[int, int], ...]:
    conns = []
    p_sorted = sorted(participants)
    for i_idx, i in enumerate(p_sorted):
        for j in p_sorted[i_idx+1:]:
            if adj[i, j]:
                conns.append((int(i), int(j)))
    return tuple(conns)


def parse_md_trajectory(
    positions: np.ndarray,
    numbers: np.ndarray,
) -> List[Dict[str, Any]]:
    """
    Parsing V18: The Bouncer (Warmup, Heavy Smoothing, Strict Checks).
    """
    positions = np.asarray(positions, dtype=np.float32)
    numbers = np.asarray(numbers, dtype=np.int32)
    T, N, _ = positions.shape

    if T < _MIN_PERSIST_FRAMES:
        return []

    # 1. Adjacency & Smoothing
    raw_adj = _compute_raw_adjacency(positions, numbers)
    adjacency = _apply_temporal_smoothing(raw_adj)

    # 2. Persistent Changes (with Warmup filter)
    raw_events = _detect_persistent_bond_events(adjacency)
    if not raw_events:
        return []

    # 3. Grouping (Tolerance 30 to catch cascades like DMS+OH+OH)
    grouped_events = _group_events_by_frame(raw_events, tolerance=30)

    reactions = []

    for frame_idx, group in grouped_events:
        all_seeds = set()
        active_pairs = set()
        for ev in group:
            all_seeds.add(ev["pair"][0])
            all_seeds.add(ev["pair"][1])
            active_pairs.add(ev["pair"])
            
        start_idx = max(0, frame_idx - _PRE_WINDOW)
        end_idx = min(T - 1, frame_idx + _POST_WINDOW)
        
        adj_start = adjacency[start_idx]
        adj_end = adjacency[end_idx]
        
        # Improved Participant Expansion:
        # Use stable bonds (present in both) + active event bonds.
        # This avoids walking down transient bonds that aren't part of the reaction.
        adj_stable = adj_start & adj_end
        adj_expand = adj_stable.copy()
        for (i, j) in active_pairs:
            adj_expand[i, j] = adj_expand[j, i] = True
        
        # Split disjoint events (spatially separated reactions in same time window)
        unprocessed_seeds = set(all_seeds)
        
        while unprocessed_seeds:
            seed = next(iter(unprocessed_seeds))
            participants = _expand_participants(adj_expand, [seed])
            
            # Remove processed seeds
            seeds_in_component = unprocessed_seeds.intersection(set(participants))
            unprocessed_seeds -= seeds_in_component
            
            if len(participants) < _MIN_PARTICIPANT_ATOMS:
                continue
                
            recon_t = _get_connectivity_tuple(adj_start, participants)
            procon_t = _get_connectivity_tuple(adj_end, participants)
            
            if recon_t == procon_t:
                continue
                
            # 4. Reversion Filter (Anti-Bounce)
            check_start = end_idx
            check_end = min(T, end_idx + _REVERSION_CHECK_FRAMES)
            
            is_reversion = False
            if check_end > check_start + 10:
                # Check with stride 10 to filter bounces without being too sensitive to noise
                for t_check in range(check_start, check_end, 10):
                    adj_now = adjacency[t_check]
                    curr_con_t = _get_connectivity_tuple(adj_now, participants)
                    if curr_con_t == recon_t:
                        is_reversion = True
                        break
            
            if is_reversion:
                continue

            reactions.append({
                "start_idx": start_idx,
                "end_idx": end_idx,
                "participants": participants,
                "reactant_connectivity": _get_connectivity_list(adj_start, participants),
                "product_connectivity": _get_connectivity_list(adj_end, participants),
                "comments": f"V19_SplitDisjoint at frame ~{frame_idx}"
            })

    return reactions
