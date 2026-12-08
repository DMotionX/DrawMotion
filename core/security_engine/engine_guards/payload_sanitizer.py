# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Payload & Path Sanitization Guards for Writing and Motion Engines.

Protects against untrusted project payloads containing:
- Directory traversal (`..`, `/`, `\\`), null bytes, or reserved device filenames
- Memory exhaustion / DoS via oversized QImage allocations or absurd font sizes
- Non-finite (`NaN`, `Inf`) or type-confused values in `motion_settings` and `char_map`
"""

import hashlib
import math
import os
import re
from typing import Any, Dict, List, Tuple

from core.security_engine.scanner_interface import SecurityEngine


MAX_TEXT_IMAGE_DIM = 8192
_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_-]+")
_SAFE_TOKEN_RE = re.compile(r"[^A-Za-z0-9_ &-]+")


def sanitize_numeric(
    value: Any,
    default: float,
    min_val: float,
    max_val: float,
) -> float:
    """Validates a numeric payload, guarding against bools, non-numbers, NaN, and Inf."""
    if isinstance(value, bool) or value is None:
        return default
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return max(min_val, min(max_val, num))


def sanitize_cache_id(raw_id: Any, default: str = "item") -> str:
    """
    Neutralizes path-traversal, separators, null bytes, and Windows reserved device
    names before building text cache filenames under `assets/write_to_image/`.
    """
    sec = SecurityEngine.get_instance()
    if not isinstance(raw_id, str) or not raw_id.strip():
        return default

    if "\0" in raw_id or ".." in raw_id or "/" in raw_id or "\\" in raw_id:
        digest = hashlib.sha256(raw_id.encode("utf-8", errors="replace")).hexdigest()[:12]
        return f"{default}_{digest}"

    cleaned = _SAFE_ID_RE.sub("_", sec.sanitize_file_name(raw_id, default=default)).strip("_.")
    upper_base = cleaned.upper().split(".")[0]
    if not cleaned or upper_base in SecurityEngine.RESERVED_NAMES:
        digest = hashlib.sha256(raw_id.encode("utf-8", errors="replace")).hexdigest()[:12]
        return f"{default}_{digest}"

    return cleaned[:96]


def build_safe_cache_paths(save_dir: str, raw_id: Any) -> Tuple[str, str, str]:
    """
    Constructs validated `(base_png_path, display_png_path, charmap_json_path)` strictly
    confined inside `save_dir` via `SecurityEngine.is_safe_path`.
    """
    sec = SecurityEngine.get_instance()
    safe_dir = os.path.abspath(os.path.normpath(save_dir))
    safe_id = sanitize_cache_id(raw_id)

    base_png = os.path.abspath(os.path.join(safe_dir, f"text_{safe_id}.png"))
    display_png = os.path.abspath(os.path.join(safe_dir, f"text_{safe_id}_display.png"))
    charmap_json = os.path.abspath(os.path.join(safe_dir, f"text_{safe_id}_charmap.json"))

    for target in (base_png, display_png, charmap_json):
        if not sec.is_safe_path(target, base_dir=safe_dir):
            raise ValueError(f"Blocked unsafe text cache path outside '{safe_dir}': {target}")

    return base_png, display_png, charmap_json


def clamp_text_image_dimensions(
    width: Any,
    height: Any,
    max_dim: int = MAX_TEXT_IMAGE_DIM,
) -> Tuple[int, int]:
    """
    Enforces the 8192x8192 pixel ceiling for QImage allocations to prevent OOM DoS
    while preserving aspect ratio when extreme sizes are scaled down.
    """
    w = max(1, int(round(sanitize_numeric(width, 64.0, 1.0, float(max_dim * 16)))))
    h = max(1, int(round(sanitize_numeric(height, 64.0, 1.0, float(max_dim * 16)))))

    if w <= max_dim and h <= max_dim:
        return w, h

    ratio = min(max_dim / float(w), max_dim / float(h))
    return max(1, int(w * ratio)), max(1, int(h * ratio))


def clamp_engine_params(raw_data: Any) -> Dict[str, Any]:
    """
    Returns a sanitized copy of item serialization/render parameters with strict bounds
    on font_size, duration, scale, coordinates, opacity, and string tokens.
    """
    data = dict(raw_data) if isinstance(raw_data, dict) else {}

    data["font_size"] = int(round(sanitize_numeric(data.get("font_size", 24), 24.0, 4.0, 400.0)))
    data["scale"] = sanitize_numeric(data.get("scale", 1.0), 1.0, 0.05, 50.0)
    data["scale_w"] = sanitize_numeric(data.get("scale_w", data["scale"]), 1.0, 0.05, 50.0)
    data["scale_h"] = sanitize_numeric(data.get("scale_h", data["scale"]), 1.0, 0.05, 50.0)
    data["anim_duration"] = sanitize_numeric(data.get("anim_duration", 2.0), 2.0, 0.1, 300.0)
    data["duration"] = sanitize_numeric(data.get("duration", data["anim_duration"]), 2.0, 0.1, 300.0)
    data["anim_delay"] = sanitize_numeric(data.get("anim_delay", 0.0), 0.0, 0.0, 300.0)
    data["opacity"] = sanitize_numeric(data.get("opacity", 1.0), 1.0, 0.0, 1.0)
    data["rotation"] = sanitize_numeric(data.get("rotation", 0.0), 0.0, -3600.0, 3600.0)
    data["x"] = sanitize_numeric(data.get("x", 0.0), 0.0, -100000.0, 100000.0)
    data["y"] = sanitize_numeric(data.get("y", 0.0), 0.0, -100000.0, 100000.0)
    data["pos_x"] = sanitize_numeric(data.get("pos_x", data["x"]), 0.0, -100000.0, 100000.0)
    data["pos_y"] = sanitize_numeric(data.get("pos_y", data["y"]), 0.0, -100000.0, 100000.0)
    data["width"] = sanitize_numeric(data.get("width", 0.0), 0.0, 0.0, float(MAX_TEXT_IMAGE_DIM))
    data["height"] = sanitize_numeric(data.get("height", 0.0), 0.0, 0.0, float(MAX_TEXT_IMAGE_DIM))
    data["writing_hand_size"] = sanitize_numeric(data.get("writing_hand_size", 1.0), 1.0, 0.1, 5.0)
    data["sfx_volume"] = int(round(sanitize_numeric(data.get("sfx_volume", 100), 100.0, 0.0, 200.0)))

    raw_family = data.get("font_family", "Arial")
    if isinstance(raw_family, str) and raw_family.strip():
        clean_family = "".join(ch for ch in raw_family if ch >= " " and ch != "\0").strip()[:120]
        data["font_family"] = clean_family or "Arial"
    else:
        data["font_family"] = "Arial"

    raw_align = str(data.get("text_align", "auto")).lower().strip()
    data["text_align"] = raw_align if raw_align in ("auto", "left", "center", "right") else "auto"

    raw_mode = str(data.get("entrance_mode", "draw")).lower().strip()
    data["entrance_mode"] = raw_mode if raw_mode in ("draw", "motion") else "draw"

    raw_img_path = data.get("image_path", "")
    if isinstance(raw_img_path, str) and "\0" not in raw_img_path:
        data["image_path"] = raw_img_path
    else:
        data["image_path"] = ""

    return data


def sanitize_motion_settings(raw_settings: Any) -> Dict[str, Any]:
    """
    Validates and normalizes imported `motion_settings` dictionaries to protect
    `MotionSolver` and `MotionEngine` against type confusion or NaN/Inf values.
    """
    src = raw_settings if isinstance(raw_settings, dict) else {}

    def _safe_str(val: Any, default: str, max_len: int = 48) -> str:
        if not isinstance(val, str):
            return default
        cleaned = _SAFE_TOKEN_RE.sub("", val.strip().lower())[:max_len]
        return cleaned or default

    return {
        "style": _safe_str(src.get("style"), "hand_drag", 64),
        "direction": _safe_str(src.get("direction"), "left", 32),
        "easing": _safe_str(src.get("easing"), "smooth", 32),
        "duration": sanitize_numeric(src.get("duration", 1.5), 1.5, 0.3, 60.0),
        "sfx": _safe_str(src.get("sfx"), "none", 32),
    }


def sanitize_char_map(raw_map: Any, max_entries: int = 50000) -> List[Dict[str, Any]]:
    """
    Validates `_charmap.json` payload entries so corrupt/malicious bounding boxes
    cannot trigger NaN coordinates, negative dimensions, or memory exhaustion.
    """
    if not isinstance(raw_map, list):
        return []

    sanitized: List[Dict[str, Any]] = []
    for entry in raw_map[:max_entries]:
        if not isinstance(entry, dict):
            continue
        x = sanitize_numeric(entry.get("x"), float("nan"), -50000.0, 50000.0)
        y = sanitize_numeric(entry.get("y"), float("nan"), -50000.0, 50000.0)
        w = sanitize_numeric(entry.get("w"), float("nan"), 0.0, 50000.0)
        h = sanitize_numeric(entry.get("h"), float("nan"), 0.0, 50000.0)
        if not all(math.isfinite(v) for v in (x, y, w, h)) or w <= 0.0 or h <= 0.0:
            continue

        char_val = entry.get("char", "")
        char_str = str(char_val)[:4] if char_val is not None else ""
        line_idx = int(round(sanitize_numeric(entry.get("line_idx", 0), 0.0, 0.0, 10000.0)))

        sanitized.append({
            "char": char_str,
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "line_idx": line_idx,
        })

    return sanitized
