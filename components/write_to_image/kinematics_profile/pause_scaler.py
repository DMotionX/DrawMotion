"""
Proportional Pause Scaling and Curvature/Lognormal Kinematics Utilities.

Grounds DrawMotion's writing profiles in published motor-control theory:
- Proportional inter-stroke pauses preserve true rhythm across any text length
  (fixing fixed micro-constants like +0.08 being drowned out by 1000+ pixels).
- Multi-point chord Menger curvature enables authentic Viviani & Terzuolo (1982)
  Two-Thirds Power Law contrast on discrete rasterized skeletons.
- Asymmetric lognormal velocity envelope models Plamondon (1995) Sigma-Lognormal
  ballistic attack and smooth deceleration tails.
"""

from typing import List, Tuple
import numpy as np


def detect_strokes(seeds_arr: np.ndarray, jump_threshold: float = 8.0) -> Tuple[List[Tuple[int, int]], np.ndarray]:
    """
    Partitions ordered skeleton points into continuous strokes based on spatial
    airborne jump distance between consecutive points.
    Returns (strokes_list_of_slices, consecutive_euclidean_distances).
    """
    n = len(seeds_arr)
    if n <= 1:
        return ([(0, n)] if n == 1 else []), np.array([], dtype=float)

    dists = np.sqrt(np.sum((seeds_arr[1:] - seeds_arr[:-1]) ** 2, axis=1))
    jump_indices = np.where(dists > jump_threshold)[0]

    strokes: List[Tuple[int, int]] = []
    start_idx = 0
    for j_idx in jump_indices:
        strokes.append((start_idx, int(j_idx) + 1))
        start_idx = int(j_idx) + 1
    strokes.append((start_idx, n))
    return strokes, dists


def compute_chord_curvature(stroke_pts: np.ndarray, chord_window: int = 4) -> np.ndarray:
    """
    Computes discrete Menger curvature across a multi-point chord window to suppress
    1-pixel raster staircase artifacts while preserving genuine corners and loops.
    Returns strictly positive curvature array of shape (len(stroke_pts),).
    """
    m = len(stroke_pts)
    if m < 3:
        return np.full(m, 0.05, dtype=float)

    w = max(1, min(chord_window, (m - 1) // 2))
    kappas = np.full(m, 0.02, dtype=float)

    for i in range(m):
        i_prev = max(0, i - w)
        i_next = min(m - 1, i + w)
        if i_prev == i or i_next == i or i_prev == i_next:
            # Boundary fallback using nearest valid neighbors
            i_prev = max(0, i - 1)
            i_next = min(m - 1, i + 1)
            if i_prev == i or i_next == i:
                continue

        p1 = stroke_pts[i_prev]
        p2 = stroke_pts[i]
        p3 = stroke_pts[i_next]

        a = float(np.hypot(p2[0] - p1[0], p2[1] - p1[1]))
        b = float(np.hypot(p3[0] - p2[0], p3[1] - p2[1]))
        c = float(np.hypot(p3[0] - p1[0], p3[1] - p1[1]))
        denom = a * b * c
        if denom > 1e-5:
            # Twice the triangle area via 2D cross product
            area2 = abs((p2[0] - p1[0]) * (p3[1] - p1[1]) - (p2[1] - p1[1]) * (p3[0] - p1[0]))
            kappas[i] = (2.0 * area2) / denom

    # Light smoothing only across immediate neighbors to prevent sharp step spikes
    if m >= 5:
        kernel = np.array([0.2, 0.6, 0.2], dtype=float)
        padded = np.pad(kappas, 1, mode="edge")
        kappas = np.convolve(padded, kernel, mode="valid")

    return np.clip(kappas, 0.005, 2.5)


def lognormal_asymmetric_envelope(stroke_len: int, peak_pos: float = 0.34, min_floor: float = 0.35) -> np.ndarray:
    """
    Plamondon (1995) asymmetric Sigma-Lognormal-inspired speed envelope:
    rapid early ballistic acceleration peaking near `peak_pos` followed by a
    gradual deceleration tail toward stroke completion.
    """
    if stroke_len <= 1:
        return np.ones(stroke_len, dtype=float)

    u = np.linspace(0.05, 1.0, stroke_len)
    # Skewed beta-like lognormal pulse peaking near u ~ peak_pos
    alpha = 1.6
    beta = alpha * (1.0 - peak_pos) / max(0.1, peak_pos)
    raw = (u ** alpha) * ((1.08 - u) ** beta)
    max_val = float(np.max(raw))
    if max_val > 1e-8:
        norm = raw / max_val
    else:
        norm = np.ones(stroke_len, dtype=float)

    return min_floor + (1.0 - min_floor) * norm


def apply_proportional_pauses(
    dt_full: np.ndarray,
    strokes: List[Tuple[int, int]],
    dists: np.ndarray,
    pause_budget_ratio: float = 0.12,
    base_gap_weight: float = 6.0,
) -> np.ndarray:
    """
    Allocates a true scale-invariant fraction (`pause_budget_ratio`) of total duration
    to airborne pen-lift transitions between disjoint strokes/words.

    Since `T_pause = T_ink * ratio / (1 - ratio)`, pauses remain visually consistent
    regardless of whether the text has 50 skeleton pixels or 5,000 skeleton pixels.
    """
    num_strokes = len(strokes)
    if num_strokes <= 1 or pause_budget_ratio <= 0.0:
        return dt_full

    ratio = min(0.45, max(0.0, float(pause_budget_ratio)))
    total_ink_time = float(np.sum(dt_full))
    if total_ink_time <= 1e-7:
        return dt_full

    total_pause_budget = total_ink_time * (ratio / (1.0 - ratio))

    jump_indices = [s_start for s_start, _ in strokes[1:]]
    raw_weights = np.array(
        [float(dists[idx - 1]) + base_gap_weight for idx in jump_indices],
        dtype=float,
    )
    weight_sum = float(np.sum(raw_weights))
    if weight_sum <= 1e-7:
        per_jump = total_pause_budget / len(jump_indices)
        for idx in jump_indices:
            dt_full[idx] += per_jump
    else:
        allocated = total_pause_budget * (raw_weights / weight_sum)
        for idx, pause_val in zip(jump_indices, allocated):
            dt_full[idx] += float(pause_val)

    return dt_full
