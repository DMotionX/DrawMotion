import numpy as np
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QColor, QFont

from components.write_to_image.models import WriteToImageModel
from components.write_to_image.graphics_item import WriteToImageGraphicsItem
from components.write_to_image.kinematics_profile import (
    resolve_writing_algorithm,
    sync_writing_algorithm,
)
from components.inspector import InspectorPanel


def _create_sample_text_png(path_str: str):
    img = QImage(180, 60, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setPen(QColor(0, 0, 0, 255))
    painter.setFont(QFont("Arial", 24))
    painter.drawText(10, 42, "Test")
    painter.end()
    img.save(path_str, "PNG")


def test_resolver_prevents_default_shadowing():
    # Case 1: Only algorithm_style overridden
    m1 = WriteToImageModel(id="m1", name="Text", algorithm_style="linear")
    assert resolve_writing_algorithm(m1) == "linear"
    assert m1.writing_algorithm == "linear"

    # Case 2: Only writing_algorithm overridden
    m2 = WriteToImageModel(id="m2", name="Text", writing_algorithm="minimum_jerk")
    assert resolve_writing_algorithm(m2) == "minimum_jerk"
    assert m2.algorithm_style == "minimum_jerk"

    # Case 3: Dynamic mutation from default -> custom -> back to default via algorithm_style only
    m3 = WriteToImageModel(id="m3", name="Text")
    assert resolve_writing_algorithm(m3) == "realistic_hybrid"

    m3.algorithm_style = "stop_and_go"
    assert resolve_writing_algorithm(m3) == "stop_and_go"
    assert m3.writing_algorithm == "stop_and_go"

    m3.algorithm_style = "realistic_hybrid"
    assert resolve_writing_algorithm(m3) == "realistic_hybrid"
    assert m3.writing_algorithm == "realistic_hybrid"


def test_inspector_updates_algorithm_without_png_rerender(qtbot, tmp_path):
    png_path = str(tmp_path / "sample_text.png")
    _create_sample_text_png(png_path)

    model = WriteToImageModel(
        id="wti_a1",
        name="Text",
        text="Test",
        image_path=png_path,
    )
    item = WriteToImageGraphicsItem(model)
    inspector = InspectorPanel()
    qtbot.addWidget(inspector)

    inspector.on_item_selected(item)
    assert inspector.algo_combo.currentText() == "Natural Human"

    # Spy on generate_time_map and render_text_to_image
    called_algos = []
    from components.write_to_image import time_map_generator as tmg

    orig_gtm = tmg.generate_time_map

    def spy_gtm(*args, **kwargs):
        called_algos.append(kwargs.get("algorithm"))
        return orig_gtm(*args, **kwargs)

    with patch("components.write_to_image.graphics_item.generate_time_map", side_effect=spy_gtm):
        with patch("components.write_to_image.image_renderer.render_text_to_image") as mock_render:
            inspector.algo_combo.setCurrentText("Steady Academic")
            assert model.algorithm_style == "minimum_jerk"
            assert model.writing_algorithm == "minimum_jerk"
            assert called_algos[-1] == "minimum_jerk"
            mock_render.assert_not_called()

            inspector.algo_combo.setCurrentText("Natural Human")
            assert model.algorithm_style == "realistic_hybrid"
            assert model.writing_algorithm == "realistic_hybrid"
            assert called_algos[-1] == "realistic_hybrid"
            mock_render.assert_not_called()

    assert isinstance(item._time_map, np.ndarray)
    assert item._time_map.dtype == np.uint8


def test_from_dict_syncs_legacy_algorithm_style(tmp_path):
    png_path = str(tmp_path / "legacy_text.png")
    _create_sample_text_png(png_path)

    legacy_data = {
        "id": "legacy_1",
        "name": "Legacy",
        "text": "Test",
        "image_path": png_path,
        "algorithm_style": "two_thirds_power_law",
    }
    restored = WriteToImageGraphicsItem.from_dict(legacy_data)
    assert restored.model.algorithm_style == "two_thirds_power_law"
    assert restored.model.writing_algorithm == "two_thirds_power_law"
    assert resolve_writing_algorithm(restored.model) == "two_thirds_power_law"
