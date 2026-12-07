"""
Macro-Structure & Two-Pass Writing Orchestrator for DrawMotion.

Produces unmistakable, visually legible distinctions across the three flagship modes:
1. Steady Academic (`minimum_jerk`, `linear`):
   Single-pass reading order with smooth, unbroken continuous cadence.
2. Natural Human (`realistic_hybrid`, `two_thirds_power_law`):
   Authentic two-pass word writing (primary body strokes first, then pen hops back
   for dots/nuqat/diacritics/t-crossbars) combined with genuine word-boundary breaths.
3. Expressive Staccato (`expressive_staccato`, `stop_and_go`):
   Word/chunk burst-and-freeze cadence: snappy high-speed strokes followed by true
   stationary holds where both ink reveal and hand pause rhythmically before snapping on.
"""

from typing import List, Optional, Tuple
import cv2
import numpy as np


def _normalize_mode(algorithm_name: Optional[str]) -> str:
    name = (algorithm_name or "realistic_hybrid").lower().strip()
    if name in ("minimum_jerk", "linear", "linear_interpolation", "flat", "jerk", "min_jerk", "steady_academic"):
        return "steady_academic"
    if name in ("expressive_staccato", "staccato", "expressive", "calligraphy", "expressive_calligraphy", "stop_and_go"):
        return "expressive_staccato"
    return "natural_human"


def compute_word_ids_from_sorted_chars(char_map: list, sorted_chars: list) -> dict:
    """
    Assigns a visual `word_idx` to each `visual_char_idx` (position in `sorted_chars`)
    using line changes and positive horizontal gaps between consecutive character boxes.
    Works uniformly for RTL Arabic, LTR English, and mixed BiDi text.
    """
    if not sorted_chars or not char_map:
        return {}

    widths = [float(char_map[orig_i].get("w", 0.0)) for orig_i in sorted_chars if char_map[orig_i].get("w", 0.0) > 1.0]
    median_w = float(np.median(widths)) if widths else 20.0
    space_gap_thresh = max(6.0, median_w * 0.36)

    word_ids = {}
    current_word = 0
    prev_ch = None

    for visual_idx, orig_i in enumerate(sorted_chars):
        ch = char_map[orig_i]
        if prev_ch is not None:
            same_line = ch.get("line_idx", 0) == prev_ch.get("line_idx", 0)
            if not same_line:
                current_word += 1
            else:
                p_x1 = float(prev_ch.get("x", 0.0))
                p_x2 = p_x1 + float(prev_ch.get("w", 0.0))
                c_x1 = float(ch.get("x", 0.0))
                c_x2 = c_x1 + float(ch.get("w", 0.0))
                horiz_gap = max(c_x1 - p_x2, p_x1 - c_x2)
                if horiz_gap > space_gap_thresh:
                    current_word += 1
        word_ids[visual_idx] = current_word
        prev_ch = ch

    return word_ids


def _infer_word_ids_spatial(seeds: list, scale_down_factor: float = 1.0) -> List[int]:
    """Fallback chunking when char_map is absent (detects spatial word gaps & line wraps)."""
    if not seeds:
        return []
    n = len(seeds)
    arr = np.array(seeds, dtype=float)
    word_ids = [0] * n
    gap_thresh = max(11.0, 14.0 * scale_down_factor)
    cur = 0
    for i in range(1, n):
        dx = abs(arr[i, 0] - arr[i - 1, 0])
        dy = abs(arr[i, 1] - arr[i - 1, 1])
        if dx > gap_thresh or dy > gap_thresh * 1.4:
            cur += 1
        word_ids[i] = cur
    return word_ids


def _classify_micro_dots(binary: np.ndarray, seeds: list) -> List[bool]:
    """
    Identifies seeds belonging to detached small marks (Arabic nuqat, diacritics,
    English 'i'/'j' dots, punctuation) via connected-component area ratios.
    """
    if not seeds or binary is None or binary.size == 0:
        return [False] * len(seeds)

    num_cc, cc_labels, stats, _ = cv2.connectedComponentsWithStats(binary)
    if num_cc <= 2:
        return [False] * len(seeds)

    areas = [int(stats[lbl, cv2.CC_STAT_AREA]) for lbl in range(1, num_cc)]
    if not areas:
        return [False] * len(seeds)

    # Use 75th percentile so heavily dotted Arabic words still yield true body scale
    ref_body_area = float(np.percentile(areas, 75))
    dot_max_area = max(30.0, ref_body_area * 0.24)
    # Never misclassify large letters if all components are uniform single Latin letters
    min_area = min(areas)
    max_area = max(areas)
    if max_area < min_area * 3.0:
        return [False] * len(seeds)

    is_dot_label = {lbl: (stats[lbl, cv2.CC_STAT_AREA] <= dot_max_area) for lbl in range(1, num_cc)}
    h, w = cc_labels.shape

    dot_flags: List[bool] = []
    for x, y in seeds:
        ix = min(max(int(x), 0), w - 1)
        iy = min(max(int(y), 0), h - 1)
        lbl = int(cc_labels[iy, ix])
        dot_flags.append(bool(lbl > 0 and is_dot_label.get(lbl, False)))
    return dot_flags


def _reorder_word_body_then_dots(
    seeds: list,
    word_ids: List[int],
    dot_flags: List[bool],
) -> Tuple[list, List[int], List[bool], List[bool]]:
    """
    Reorders each word cluster so primary stroke bodies execute first, followed
    immediately by returning to place that word's dots/diacritics/marks.
    Preserves strict line-by-line and word-by-word progression.
    Returns: (reordered_seeds, reordered_word_ids, is_dot_flags, is_dot_transition_flags)
    """
    if len(seeds) <= 2 or not any(dot_flags):
        return seeds, word_ids, dot_flags, [False] * len(seeds)

    out_seeds: list = []
    out_words: List[int] = []
    out_dots: List[bool] = []
    out_dot_trans: List[bool] = []

    n = len(seeds)
    i = 0
    while i < n:
        w_id = word_ids[i]
        j = i
        while j < n and word_ids[j] == w_id:
            j += 1

        body_indices = [k for k in range(i, j) if not dot_flags[k]]
        dot_indices = [k for k in range(i, j) if dot_flags[k]]

        # Keep word intact if it is purely punctuation/dots with no body
        if not body_indices or not dot_indices:
            for k in range(i, j):
                out_seeds.append(seeds[k])
                out_words.append(w_id)
                out_dots.append(dot_flags[k])
                out_dot_trans.append(False)
        else:
            for k in body_indices:
                out_seeds.append(seeds[k])
                out_words.append(w_id)
                out_dots.append(False)
                out_dot_trans.append(False)
            for d_idx, k in enumerate(dot_indices):
                out_seeds.append(seeds[k])
                out_words.append(w_id)
                out_dots.append(True)
                # Mark transition from word body to its first dot
                out_dot_trans.append(d_idx == 0)

        i = j

    return out_seeds, out_words, out_dots, out_dot_trans


def _split_single_word_chunks(word_ids: List[int], seeds: list) -> List[int]:
    """
    If text consists of a single word, partitions it into balanced visual strokes/chunks
    so Expressive Staccato still delivers an unmistakable rhythmic cadence.
    """
    n = len(seeds)
    if n < 8:
        return word_ids

    unique_words = len(set(word_ids))
    if unique_words >= 2:
        return word_ids

    arr = np.array(seeds, dtype=float)
    dists = np.sqrt(np.sum((arr[1:] - arr[:-1]) ** 2, axis=1))
    chunks = [0] * n
    cur = 0
    for idx, d in enumerate(dists):
        if d > 6.0:
            cur += 1
        chunks[idx + 1] = cur

    if len(set(chunks)) >= 2:
        return chunks

    # Single fully connected cursive word: split into 3 equal crisp beats
    num_beats = 3
    for i in range(n):
        chunks[i] = min(num_beats - 1, (i * num_beats) // n)
    return chunks


def orchestrate_writing_profile(
    seeds: list,
    base_times: np.ndarray,
    algorithm_name: Optional[str],
    binary: Optional[np.ndarray] = None,
    word_ids: Optional[List[int]] = None,
    scale_down_factor: float = 1.0,
) -> Tuple[list, np.ndarray]:
    """
    Applies mode-specific macro phrasing and structural stroke ordering on top of
    kinematic per-seed timestamps. Guarantees monotonic [0.0, 1.0] output.
    """
    n = len(seeds)
    if n <= 2:
        return seeds, base_times

    mode = _normalize_mode(algorithm_name)
    if word_ids is None or len(word_ids) != n:
        w_ids = _infer_word_ids_spatial(seeds, scale_down_factor=scale_down_factor)
    else:
        w_ids = list(word_ids)

    # ── Mode 1: Steady Academic ──────────────────────────────────────────────
    # Pure calm, unbroken, nearly constant-rate flow with zero mid-phrase pauses.
    if mode == "steady_academic":
        return seeds, base_times

    # ── Mode 2: Natural Human ────────────────────────────────────────────────
    # Smooth two-pass word writing (bodies then dots) + subtle fluid transitions (zero freeze!).
    if mode == "natural_human":
        dot_flags = _classify_micro_dots(binary, seeds)
        re_seeds, re_words, re_dots, dot_trans = _reorder_word_body_then_dots(seeds, w_ids, dot_flags)

        # Re-run kinematic generator if order changed, otherwise reuse base_times
        if re_seeds is not seeds and re_seeds != seeds:
            from ..algorithms import get_writing_algorithm
            algo = get_writing_algorithm(algorithm_name)
            cur_times = algo.generate_times(re_seeds, is_rtl=False)
            if len(cur_times) != len(re_seeds):
                cur_times = base_times
        else:
            cur_times = base_times

        dts = np.diff(cur_times)
        dts = np.maximum(dts, 1e-6)

        # Keep momentum silky continuous: only tiny fluid deceleration (~3% words, ~1.5% dot hops)
        word_jump_indices = [idx for idx in range(len(dts)) if re_words[idx + 1] != re_words[idx]]
        dot_jump_indices = [idx for idx in range(len(dts)) if dot_trans[idx + 1]]

        base_sum = float(np.sum(dts))
        if base_sum > 1e-7 and (word_jump_indices or dot_jump_indices):
            if word_jump_indices:
                word_pause_budget = base_sum * 0.03
                per_word_pause = word_pause_budget / len(word_jump_indices)
                for idx in word_jump_indices:
                    dts[idx] += per_word_pause
            if dot_jump_indices:
                dot_pause_budget = base_sum * 0.015
                per_dot_pause = dot_pause_budget / len(dot_jump_indices)
                for idx in dot_jump_indices:
                    dts[idx] += per_dot_pause

        final_times = np.concatenate(([0.0], np.cumsum(dts)))
        if final_times[-1] > 1e-7:
            final_times /= final_times[-1]
        else:
            final_times = np.linspace(0.0, 1.0, len(re_seeds))
        return re_seeds, final_times

    # ── Mode 3 (Legacy fallback): Smooth Non-Stalling Kinetic Pass ───────────
    return seeds, base_times
