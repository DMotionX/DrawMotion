"""
Expressive Staccato Handwriting Algorithm (Ballistic Rapid Rhythm).

Grounded in:
- Plamondon & Guerfali (1998) Delta-Lognormal (Delta-Lambda) synergy theory:
  agonistic/antagonistic neural commands produce snappy, high-peak ballistic
  stroke impulses with sharp braking at stroke termination.
- Wing (1978) Motor-Planning Chunking:
  explicit motor-programming dwell pauses between segmented letter/word chunks.
"""

import numpy as np
from ..base_algorithm import BaseWritingAlgorithm
from ...kinematics_profile.pause_scaler import detect_strokes, apply_proportional_pauses


def _delta_lognormal_impulse(stroke_len: int) -> np.ndarray:
    """
    Approximates a brisk Delta-Lognormal ballistic velocity pulse per stroke:
    explosive early peak near u ~ 0.28 followed by crisp terminal snap-braking.
    """
    if stroke_len <= 1:
        return np.ones(stroke_len, dtype=float)

    u = np.linspace(0.04, 0.98, stroke_len)
    # Sharp early peak ratio relative to stroke span
    raw = (u ** 1.1) * ((1.02 - u) ** 2.8)
    peak = float(np.max(raw))
    norm = raw / peak if peak > 1e-8 else np.ones(stroke_len, dtype=float)
    # High dynamic contrast: snaps through the core of each stroke at up to ~4.5x speed
    return 0.45 + 4.05 * norm


class ExpressiveStaccatoAlgorithm(BaseWritingAlgorithm):
    """
    Ballistic Delta-Lognormal + Motor-Chunking Kinematic Model.
    - High-energy rapid glyph bursts separated by clear rhythmic planning pauses.
    - Designed for animated titles, emphasis callouts, and lively explainer text.
    """

    @property
    def style(self) -> str:
        return "expressive_staccato"

    def generate_times(self, seeds: list, is_rtl: bool) -> np.ndarray:
        if not seeds:
            return np.array([], dtype=float)

        N = len(seeds)
        if N == 1:
            return np.array([0.0], dtype=float)
        if N == 2:
            return np.array([0.0, 1.0], dtype=float)

        seeds_arr = np.array(seeds, dtype=float)

        # 1. Partition tightly at letter/syllable/word jumps (5.5px threshold)
        strokes, dists = detect_strokes(seeds_arr, jump_threshold=5.5)

        dt_full = np.zeros(N, dtype=float)

        # 2. Fast Delta-Lognormal ballistic execution within each stroke chunk
        for stroke_idx, (s_start, s_end) in enumerate(strokes):
            stroke_len = s_end - s_start
            stroke_pts = seeds_arr[s_start:s_end]

            if stroke_len <= 2:
                # Crisp rapid tap for dots and accents
                dt_full[s_start:s_end] = 0.05
            else:
                v_impulse = _delta_lognormal_impulse(stroke_len)
                s_step_dists = np.sqrt(np.sum((stroke_pts[1:] - stroke_pts[:-1]) ** 2, axis=1))
                s_step_dists = np.concatenate(([1.0], s_step_dists))
                dt_full[s_start:s_end] = s_step_dists / np.clip(v_impulse, 0.35, 4.5)

        # 3. Wing (1978) motor-planning pauses:
        # Allocate 35% of pause budget to airborne jump and 65% to pre-stroke anchor hold
        # on the 1px contact step so the hand genuinely holds/stops before each ballistic burst.
        apply_proportional_pauses(dt_full, strokes, dists, pause_budget_ratio=0.11, base_gap_weight=8.0)

        anchor_indices = [s_start + 1 for s_start, s_end in strokes[1:] if (s_end - s_start) > 2]
        if anchor_indices:
            ink_sum = float(np.sum(dt_full))
            anchor_budget = ink_sum * (0.21 / 0.79)
            per_anchor = anchor_budget / len(anchor_indices)
            for idx in anchor_indices:
                dt_full[idx] += per_anchor

        # 4. Cumulative integration and [0.0, 1.0] normalization
        times = np.cumsum(dt_full)
        t_span = times[-1] - times[0]
        if t_span > 1e-7:
            times = (times - times[0]) / t_span
        else:
            times = np.linspace(0.0, 1.0, N)

        return times
