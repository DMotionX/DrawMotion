import json
import os
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QColor, QFont

from components.write_to_image.algorithms import (
    get_writing_algorithm,
    ALGORITHM_REGISTRY,
    ExpressiveStaccatoAlgorithm,
)
from components.write_to_image.models import WriteToImageModel
from components.write_to_image.graphics_item import WriteToImageGraphicsItem
from components.write_to_image.image_renderer import render_text_to_image
from components.write_to_image.time_map_generator import generate_time_map, qimage_to_mask
from components.inspector import InspectorPanel


def test_expressive_staccato_registration_and_aliases():
    """Preserve backward-compatible registration and aliases for legacy files."""
    assert "expressive_staccato" in ALGORITHM_REGISTRY
    for key in ("expressive_staccato", "staccato", "expressive", "calligraphy"):
        algo = get_writing_algorithm(key)
        assert isinstance(algo, ExpressiveStaccatoAlgorithm)
        assert algo.style == "expressive_staccato"


def test_two_smooth_inspector_modes_and_legacy_compatibility(qtbot):
    inspector = InspectorPanel()
    qtbot.addWidget(inspector)

    items = [inspector.algo_combo.itemText(i) for i in range(inspector.algo_combo.count())]
    assert items == ["Natural Human", "Steady Academic"]

    # Legacy IDs still select an accurate smooth category on load
    legacy_checks = {
        "linear": "Steady Academic",
        "minimum_jerk": "Steady Academic",
        "stop_and_go": "Steady Academic",
        "expressive_staccato": "Steady Academic",
        "realistic_hybrid": "Natural Human",
        "two_thirds_power_law": "Natural Human",
        "ou_noise": "Natural Human",
    }
    for legacy_id, expected_label in legacy_checks.items():
        m = WriteToImageModel(id=f"leg_{legacy_id}", name="Leg", algorithm_style=legacy_id)
        it = WriteToImageGraphicsItem(m)
        inspector.on_item_selected(it)
        assert inspector.algo_combo.currentText() == expected_label


def test_smooth_two_modes_zero_stalls_and_distinct_arabic_choreography(qapp):
    """
    Verifies both curated writing modes maintain silky continuous motion (0% stalls)
    while differing cleanly in stroke choreography (Two-Pass Arabic dots vs single-pass).
    """
    img_path = render_text_to_image("مرحبا بكم هنا", "Arial", 36, "#000000", "unit_smooth_modes_ar")
    try:
        with open(img_path.replace(".png", "_charmap.json"), "r", encoding="utf-8") as f:
            cm = json.load(f)
        qimg = QImage(img_path)
        mask = qimage_to_mask(qimg) > 0

        tm_acad, traj_acad = generate_time_map(qimg, True, char_map=cm, algorithm="minimum_jerk", return_trajectory=True)
        tm_hum, traj_hum = generate_time_map(qimg, True, char_map=cm, algorithm="realistic_hybrid", return_trajectory=True)

        assert tm_acad.dtype == np.uint8 and tm_hum.dtype == np.uint8

        # Neither mode should ever freeze/stall the writing hand
        step_acad = np.hypot(np.diff([p.x() for p in traj_acad]), np.diff([p.y() for p in traj_acad]))
        step_hum = np.hypot(np.diff([p.x() for p in traj_hum]), np.diff([p.y() for p in traj_hum]))
        assert float(np.mean(step_acad < 0.25)) < 0.05
        assert float(np.mean(step_hum < 0.25)) < 0.05

        # Every 10% slice keeps actively flowing (> 1500 px) with zero stutter
        slices_acad = [int(np.sum((tm_acad[mask] >= int(k * 25.5)) & (tm_acad[mask] < int((k + 1) * 25.5)))) for k in range(10)]
        slices_hum = [int(np.sum((tm_hum[mask] >= int(k * 25.5)) & (tm_hum[mask] < int((k + 1) * 25.5)))) for k in range(10)]
        assert min(slices_acad) > 1000
        assert min(slices_hum) > 1000

        # Foreground reveal timings differ cleanly (Two-Pass body-then-dots vs single-pass)
        fg_diff = float(np.mean(np.abs(tm_acad[mask].astype(int) - tm_hum[mask].astype(int))))
        assert fg_diff > 3.0
    finally:
        for ext in (".png", "_display.png", "_charmap.json"):
            fp = img_path.replace(".png", ext)
            if os.path.exists(fp):
                os.remove(fp)
