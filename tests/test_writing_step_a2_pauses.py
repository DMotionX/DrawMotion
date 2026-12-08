import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QColor, QFont

from components.write_to_image.algorithms import get_writing_algorithm
from components.write_to_image.time_map_generator import generate_time_map, qimage_to_mask


def _build_multiword_seeds(words=4, pts_per_word=500):
    """Creates a realistic multi-word path with 2,000+ total points to expose scale invariance."""
    seeds = []
    jump_indices = []
    x_offset = 0
    for w_idx in range(words):
        if w_idx > 0:
            jump_indices.append(len(seeds))
        for i in range(pts_per_word):
            seeds.append((x_offset + i, 20))
        x_offset += pts_per_word + 25  # 25px gap > 8.0 jump threshold
    return seeds, jump_indices


def test_proportional_pauses_remain_consistent_on_large_texts():
    seeds, jumps = _build_multiword_seeds(words=4, pts_per_word=500)

    t_jerk = get_writing_algorithm("minimum_jerk").generate_times(seeds, is_rtl=False)
    t_hybrid = get_writing_algorithm("realistic_hybrid").generate_times(seeds, is_rtl=False)
    t_stop = get_writing_algorithm("stop_and_go").generate_times(seeds, is_rtl=False)

    pause_jerk = sum(float(t_jerk[j] - t_jerk[j - 1]) for j in jumps)
    pause_hybrid = sum(float(t_hybrid[j] - t_hybrid[j - 1]) for j in jumps)
    pause_stop = sum(float(t_stop[j] - t_stop[j - 1]) for j in jumps)

    # Smooth continuous pause ratios (no jerky mechanical freezes)
    assert 0.01 <= pause_jerk <= 0.04
    assert 0.04 <= pause_hybrid <= 0.09
    assert 0.23 <= pause_stop <= 0.34
    assert pause_stop > pause_hybrid * 2.5
    assert pause_hybrid > pause_jerk * 2.0


def test_chord_curvature_creates_authentic_corner_deceleration():
    # Straight stem (60 pts) + tight semicircular loop (24 pts)
    straight = [(i * 2.0, 20.0) for i in range(60)]
    theta = np.linspace(0, np.pi * 1.5, 24)
    loop = [(120.0 + 4.0 * np.cos(a), 24.0 + 4.0 * np.sin(a)) for a in theta]
    seeds = straight + loop

    algo = get_writing_algorithm("two_thirds_power_law")
    times = algo.generate_times(seeds, is_rtl=False)
    assert times[0] == 0.0
    assert times[-1] == 1.0
    assert np.all(np.diff(times) >= -1e-7)

    # Average per-pixel time in tight curve vs straight stem
    straight_dists = np.hypot(np.diff([p[0] for p in straight[10:50]]), np.diff([p[1] for p in straight[10:50]]))
    straight_dt = np.diff(times[10:50])
    v_straight = np.mean(straight_dists / np.maximum(straight_dt, 1e-9))

    loop_dists = np.hypot(np.diff([p[0] for p in seeds[63:80]]), np.diff([p[1] for p in seeds[63:80]]))
    loop_dt = np.diff(times[63:80])
    v_loop = np.mean(loop_dists / np.maximum(loop_dt, 1e-9))

    assert v_straight > v_loop * 2.2, f"Expected >2.2x straight-vs-curve contrast, got {v_straight / v_loop:.2f}x"


def test_sigma_lognormal_asymmetry_vs_symmetric_minimum_jerk():
    # Single continuous straight stroke of 100 uniform pixels
    seeds = [(i * 2.0, 30.0) for i in range(100)]

    t_mj = get_writing_algorithm("minimum_jerk").generate_times(seeds, is_rtl=False)
    t_rh = get_writing_algorithm("realistic_hybrid").generate_times(seeds, is_rtl=False)

    # Symmetric Minimum-Jerk spends equal time in first half and second half
    mj_first_half = t_mj[50] - t_mj[0]
    mj_second_half = t_mj[99] - t_mj[50]
    assert abs(mj_first_half - mj_second_half) < 0.04

    # Plamondon Sigma-Lognormal accelerates early and spends longer tail decelerating
    rh_first_half = t_rh[50] - t_rh[0]
    rh_second_half = t_rh[99] - t_rh[50]
    assert rh_first_half < rh_second_half, "Sigma-Lognormal must peak early with longer deceleration tail"


def test_time_map_generator_outputs_distinct_uint8_maps(qapp):
    img = QImage(280, 80, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setPen(QColor(0, 0, 0, 255))
    painter.setFont(QFont("Arial", 26))
    painter.drawText(10, 52, "Hello World")
    painter.end()

    mask = qimage_to_mask(img) > 0
    assert np.any(mask)

    tm_linear = generate_time_map(img, is_rtl=False, algorithm="linear")
    tm_hybrid = generate_time_map(img, is_rtl=False, algorithm="realistic_hybrid")
    tm_stop = generate_time_map(img, is_rtl=False, algorithm="stop_and_go")

    for tm in (tm_linear, tm_hybrid, tm_stop):
        assert tm.dtype == np.uint8

    # Must differ materially across actual foreground ink pixels
    fg_diff_lh = np.mean(np.abs(tm_linear[mask].astype(int) - tm_hybrid[mask].astype(int)))
    fg_diff_hs = np.mean(np.abs(tm_hybrid[mask].astype(int) - tm_stop[mask].astype(int)))
    assert fg_diff_lh > 4.0
    assert fg_diff_hs > 4.0
