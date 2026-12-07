"""Tests for Step B-1: Damped Harmonic Spring Easing core and MotionSolver/Inspector binding."""

import math
from PySide6.QtCore import QPointF, QRectF

from components.inspector import InspectorPanel
from core.motion_engine.motion_solver import MotionSolver
from core.motion_engine.spring_physics import damped_spring_ease


def test_damped_spring_exact_endpoints_and_regimes():
    # Underdamped default regime: exact endpoints + crisp overshoot > 1.0
    assert damped_spring_ease(0.0) == 0.0
    assert damped_spring_ease(1.0) == 1.0
    assert damped_spring_ease(-0.5) == 0.0
    assert damped_spring_ease(2.0) == 1.0

    samples = [damped_spring_ease(i / 50.0) for i in range(51)]
    assert max(samples) > 1.05
    assert samples[-1] == 1.0

    # Critically damped (zeta = 1.0 => damping = 2*sqrt(k*m))
    k = 100.0
    c_crit = 2.0 * math.sqrt(k)
    crit_samples = [damped_spring_ease(i / 40.0, stiffness=k, damping=c_crit, mass=1.0) for i in range(41)]
    assert crit_samples[0] == 0.0
    assert crit_samples[-1] == 1.0
    assert max(crit_samples) <= 1.0001
    assert all(crit_samples[i] <= crit_samples[i + 1] + 1e-9 for i in range(40))

    # Overdamped (zeta > 1.0) stays monotonic without overshoot
    over_samples = [damped_spring_ease(i / 40.0, stiffness=100.0, damping=30.0, mass=1.0) for i in range(41)]
    assert over_samples[0] == 0.0
    assert over_samples[-1] == 1.0
    assert max(over_samples) <= 1.0001
    assert all(over_samples[i] <= over_samples[i + 1] + 1e-9 for i in range(40))


def test_damped_spring_safety_guards_against_invalid_inputs():
    assert damped_spring_ease(float("nan")) == 0.0
    assert damped_spring_ease(float("inf")) == 1.0
    assert damped_spring_ease(float("-inf")) == 0.0
    val = damped_spring_ease(0.5, stiffness=-50.0, damping=0.0, mass=-1.0)
    assert math.isfinite(val)


def test_motion_solver_resolves_spring_without_breaking_elastic():
    fn_spring = MotionSolver.get_easing_func("spring")
    fn_elastic = MotionSolver.get_easing_func("elastic")
    assert fn_spring is MotionSolver.ease_spring
    assert fn_elastic is MotionSolver.ease_elastic
    assert fn_spring(0.0) == 0.0
    assert fn_spring(1.0) == 1.0

    artboard = QRectF(0, 0, 1920, 1080)
    item_rect = QRectF(0, 0, 200, 150)
    target = QPointF(600, 400)
    for style in ("hand_drag", "hand_push", "slide", "gravity_drop", "elastic_pop", "flip_3d", "cinematic_zoom", "arc_glide"):
        sol_end = MotionSolver.solve_frame(
            time_in_item=2.0,
            motion_duration=1.5,
            motion_style=style,
            direction="left",
            easing="spring",
            target_pos=target,
            item_rect=item_rect,
            item_scale=1.0,
            artboard_rect=artboard,
        )
        assert sol_end["item_pos"] == target
        assert abs(sol_end["item_scale_mult"] - 1.0) < 1e-3
        assert abs(sol_end["item_opacity"] - 1.0) < 1e-3


def test_inspector_panel_exposes_damped_spring_option(qtbot):
    inspector = InspectorPanel()
    qtbot.addWidget(inspector)
    idx = inspector.motion_easing_cb.findData("spring")
    assert idx >= 0
    assert "spring" in inspector.motion_easing_cb.itemText(idx).lower()
