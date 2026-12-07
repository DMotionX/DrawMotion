"""Unit verification tests for Step S-1: Engine Payload Sanitizer guards."""

import math
import os
from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainterPath

from components.write_to_image.graphics_item import WriteToImageGraphicsItem
from core.motion_engine.motion_engine import MotionEngine
from core.security_engine.engine_guards import (
    MAX_TEXT_IMAGE_DIM,
    build_safe_cache_paths,
    clamp_engine_params,
    clamp_text_image_dimensions,
    sanitize_cache_id,
    sanitize_char_map,
    sanitize_motion_settings,
)
from graphics.animated_stroke_item import AnimatedStrokeItem


def test_sanitize_cache_id_and_safe_paths(tmp_path):
    assert sanitize_cache_id("wti_12345") == "wti_12345"

    for evil in ("../../Windows/System32/pwn", "..\\evil", "bad\0id", "CON", "PRN", ""):
        clean = sanitize_cache_id(evil)
        assert ".." not in clean
        assert "/" not in clean
        assert "\\" not in clean
        assert "\0" not in clean
        assert clean.upper() not in ("CON", "PRN")

        base_p, disp_p, map_p = build_safe_cache_paths(str(tmp_path), evil)
        base_abs = os.path.abspath(str(tmp_path))
        for p in (base_p, disp_p, map_p):
            assert os.path.commonpath([base_abs, p]) == base_abs


def test_clamp_engine_params_and_image_dimensions():
    w, h = clamp_text_image_dimensions(24000, 12000)
    assert w == MAX_TEXT_IMAGE_DIM
    assert h == 4096

    w2, h2 = clamp_text_image_dimensions(float("nan"), -50)
    assert w2 >= 1 and h2 >= 1

    safe = clamp_engine_params({
        "font_size": 500000,
        "scale": float("inf"),
        "anim_duration": -99.0,
        "opacity": float("nan"),
        "image_path": "evil\0.png",
        "entrance_mode": "invalid_mode",
    })
    assert safe["font_size"] == 400
    assert safe["scale"] == 1.0
    assert safe["anim_duration"] == 0.1
    assert safe["opacity"] == 1.0
    assert safe["image_path"] == ""
    assert safe["entrance_mode"] == "draw"


def test_sanitize_motion_settings_and_char_map():
    clean_motion = sanitize_motion_settings({
        "style": "spring_snap",
        "direction": 12345,
        "duration": float("nan"),
        "easing": None,
        "sfx": "pop",
    })
    assert clean_motion == {
        "style": "spring_snap",
        "direction": "left",
        "easing": "smooth",
        "duration": 1.5,
        "sfx": "pop",
    }

    assert sanitize_motion_settings("corrupt_string")["style"] == "hand_drag"

    cleaned_cm = sanitize_char_map([
        {"char": "A", "x": 10.0, "y": 20.0, "w": 12.0, "h": 18.0, "line_idx": 0},
        {"char": "B", "x": float("nan"), "y": 20.0, "w": 12.0, "h": 18.0},
        {"char": "C", "x": True, "y": 10.0, "w": 10.0, "h": 10.0},
        "invalid_row",
        {"char": "D", "x": 5.0, "y": 5.0, "w": -4.0, "h": 10.0},
    ])
    assert len(cleaned_cm) == 1
    assert cleaned_cm[0]["char"] == "A"


def test_from_dict_and_motion_engine_resist_corrupt_payloads():
    item = WriteToImageGraphicsItem.from_dict({
        "id": "../../evil",
        "text": "Safe",
        "font_size": 999999,
        "scale": float("nan"),
        "anim_duration": float("inf"),
        "motion_settings": ["not", "a", "dict"],
    })
    assert item.model.font_size == 400
    assert math.isfinite(item.scale())
    assert item.anim_duration == 2.0
    assert item.motion_settings["style"] == "hand_drag"

    path = QPainterPath()
    path.addRect(0, 0, 100, 100)
    stroke = AnimatedStrokeItem(path)
    stroke.motion_settings = {"style": "spring_snap", "duration": float("nan"), "easing": 99}
    sol = MotionEngine.apply_motion_frame(
        stroke,
        None,
        time_sec=float("nan"),
        start_time=0.0,
        action_duration=1.5,
        artboard_rect=QRectF(0, 0, 1920, 1080),
    )
    assert math.isfinite(sol["item_pos"].x())
    assert math.isfinite(sol["item_scale_mult"])
