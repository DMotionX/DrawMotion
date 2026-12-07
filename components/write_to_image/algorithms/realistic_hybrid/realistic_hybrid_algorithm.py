"""
Realistic Hybrid Handwriting Algorithm.
Integrates the Two-Thirds Power Law, Minimum-Jerk kinematic motor control,
and stroke segmentation for authentic human handwriting dynamics.
"""

import numpy as np
from ..base_algorithm import BaseWritingAlgorithm
from ...kinematics_profile.pause_scaler import (
    detect_strokes,
    compute_chord_curvature,
    lognormal_asymmetric_envelope,
    apply_proportional_pauses,
)


def _gaussian_smooth_1d(arr: np.ndarray, sigma: float = 1.8) -> np.ndarray:
    """Applies edge-padded 1D Gaussian smoothing to filter discrete rasterization noise."""
    if len(arr) < 3:
        return arr.copy()
    radius = int(np.ceil(2.5 * sigma))
    if radius * 2 + 1 > len(arr):
        radius = max(1, (len(arr) - 1) // 2)
    x = np.arange(-radius, radius + 1)
    kernel = np.exp(-0.5 * (x / sigma) ** 2)
    kernel /= np.sum(kernel)
    pad_left = np.full(radius, arr[0])
    pad_right = np.full(radius, arr[-1])
    padded = np.concatenate([pad_left, arr, pad_right])
    return np.convolve(padded, kernel, mode='valid')


class RealisticHybridAlgorithm(BaseWritingAlgorithm):
    """
    Biological Motor Control Kinematic Model.
    - Two-Thirds Power Law: Slows dynamically at sharp turns, loops, and dots; accelerates on straight stems.
    - Minimum-Jerk Velocity Envelope: Natural bell-shaped acceleration and deceleration per stroke.
    - Ballistic Inter-Stroke Jumps: Rapid pen transitions between letters/words with micro-pauses at dots.
    """

    @property
    def style(self) -> str:
        return "realistic_hybrid"

    def generate_times(self, seeds: list, is_rtl: bool) -> np.ndarray:
        if not seeds:
            return np.array([], dtype=float)

        N = len(seeds)
        if N == 1:
            return np.array([0.0], dtype=float)
        if N == 2:
            return np.array([0.0, 1.0], dtype=float)

        seeds_arr = np.array(seeds, dtype=float)

        # 1. Detect stroke boundaries based on spatial jump distance (airborne pen lifts)
        strokes, dists = detect_strokes(seeds_arr, jump_threshold=8.0)

        # 2. Compute time increments (dt) combining 2/3 Power Law + Plamondon Sigma-Lognormal
        dt_full = np.zeros(N, dtype=float)

        for stroke_idx, (s_start, s_end) in enumerate(strokes):
            stroke_len = s_end - s_start
            stroke_pts = seeds_arr[s_start:s_end]

            if stroke_len <= 2:
                # Isolated dot or micro-accent (Tashkeel / Nuqat)
                dt_full[s_start:s_end] = 0.08
            else:
                kappa = compute_chord_curvature(stroke_pts, chord_window=4)
                # Two-Thirds Power Law: V ~ kappa^(-1/3)
                v_curv = np.clip(kappa ** (-1.0 / 3.0), 0.35, 3.4)

                # Plamondon (1995) asymmetric Sigma-Lognormal velocity envelope
                v_sigma = lognormal_asymmetric_envelope(stroke_len, peak_pos=0.36, min_floor=0.45)

                v_raw = np.clip(v_curv * v_sigma, 0.35, 3.2)
                v_total = _gaussian_smooth_1d(v_raw, sigma=1.0)
                v_total = np.clip(v_total, 0.35, 3.2)

                # Segment distances along the stroke
                s_dists = np.sqrt(np.sum((stroke_pts[1:] - stroke_pts[:-1]) ** 2, axis=1))
                s_dists = np.concatenate(([1.0], s_dists))
                dt_full[s_start:s_end] = s_dists / v_total

        # Subtle silky natural breathing (~5.5%, never stalling/freezing the hand)
        apply_proportional_pauses(dt_full, strokes, dists, pause_budget_ratio=0.055)

        # 3. Cumulative integration and normalization to [0.0, 1.0]
        times = np.cumsum(dt_full)
        t_span = times[-1] - times[0]
        if t_span > 1e-7:
            times = (times - times[0]) / t_span
        else:
            times = np.linspace(0.0, 1.0, N)

        return times
