"""Tests for isolated Writing Engine render quality improvements."""

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QStyleOptionGraphicsItem

from components.write_to_image.graphics_item import WriteToImageGraphicsItem
from components.write_to_image.hand_catalog import DEFAULT_HAND_TYPE, DEFAULT_STYLE_ID
from components.write_to_image.hand_manager import WritingHandItem
from components.write_to_image.models import WriteToImageModel
from components.write_to_image.render_quality import (
    TextDisplayPyramid,
    build_feathered_reveal_mask,
)
from components.write_to_image.time_map_generator import generate_time_map


def _create_hires_text_png(path_str: str, width: int = 1200, height: int = 400):
    img = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setPen(QColor(20, 20, 20, 255))
    painter.setFont(QFont("Arial", 96))
    painter.drawText(60, 240, "Crisp Text Test")
    painter.end()
    img.save(path_str, "PNG")


def test_writing_hand_uses_smooth_transformation_and_900px_texture(qtbot):
    hand = WritingHandItem()
    assert hand.transformationMode() == Qt.TransformationMode.SmoothTransformation
    assert WritingHandItem.BASE_RENDER_WIDTH == 900

    hand.set_hand(DEFAULT_HAND_TYPE, DEFAULT_STYLE_ID)
    assert hand.pixmap().width() == 900
    assert hand.transformationMode() == Qt.TransformationMode.SmoothTransformation

    model = WriteToImageModel(id="wti_hand_scale", name="Text", text="Hello")
    item = WriteToImageGraphicsItem(model)
    hand.update_item_scale(item)
    rendered_width = hand.get_rendered_scene_width()
    assert 350.0 <= rendered_width <= 520.0
    assert rendered_width == hand.pixmap().width() * hand.scale()


def test_feathered_reveal_mask_smooths_wavefront_and_protects_background():
    # uint8 legacy compatibility
    time_map = np.full((10, 10), 255, dtype=np.uint8)
    time_map[2:8, 2:8] = np.linspace(0, 250, 36, dtype=np.uint8).reshape((6, 6))

    mask = build_feathered_reveal_mask(time_map, 0.5)
    assert mask.dtype == np.uint8
    assert mask.shape == time_map.shape
    assert np.all(mask[time_map == 255] == 0)
    assert np.any(mask == 255)

    # uint16 high-precision reveal keeps completed ink solid (255) & bg transparent (0)
    tm_hi = np.full((10, 10), 65535, dtype=np.uint16)
    tm_hi[2:8, 2:8] = np.linspace(0, 65534, 36, dtype=np.uint16).reshape((6, 6))
    mask_hi = build_feathered_reveal_mask(tm_hi, 0.5)
    assert mask_hi.dtype == np.uint8
    assert np.all(mask_hi[tm_hi == 65535] == 0)
    assert np.all(mask_hi[tm_hi <= 32000] == 255)
    assert np.all(mask_hi[(tm_hi > 33500) & (tm_hi < 65535)] == 0)


def test_text_display_pyramid_builds_levels_and_selects_by_zoom(tmp_path):
    png_path = str(tmp_path / "hires_text.png")
    _create_hires_text_png(png_path, width=1000, height=350)

    pix = QPixmap(png_path)
    pix.setDevicePixelRatio(5.0)
    tm = np.full((350, 1000), 65535, dtype=np.uint16)
    tm[100:250, 100:900] = 1000

    pyramid = TextDisplayPyramid(pix, tm)
    assert "high" in pyramid._levels
    assert "mid" in pyramid._levels
    assert "low" not in pyramid._levels
    assert abs(pyramid._levels["mid"][3] - 2.5) < 0.05

    target = QImage(300, 120, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(target)

    painter.setTransform(QTransform.fromScale(0.6, 0.6))
    low_zoom_lvl = pyramid.select_level(painter)
    assert low_zoom_lvl[0] is pyramid._levels["mid"][0]

    painter.setTransform(QTransform.fromScale(1.6, 1.6))
    mid_lvl = pyramid.select_level(painter)
    assert mid_lvl[0] is pyramid._levels["mid"][0]

    painter.setTransform(QTransform.fromScale(3.0, 3.0))
    high_lvl = pyramid.select_level(painter)
    assert high_lvl[0] is pyramid._levels["high"][0]
    painter.end()

    # Cached 1:1 unscaled image prevents fractional DPR compositing blur
    assert pyramid.get_unscaled_image(mid_lvl[1]).devicePixelRatio() == 1.0

    # Logical size must remain consistent across mip levels
    mid_logical_w = mid_lvl[0].width() / mid_lvl[3]
    high_logical_w = high_lvl[0].width() / high_lvl[3]
    assert abs(mid_logical_w - high_logical_w) < 0.05

    # Updating time_map updates all levels synchronously with 1px halo protection
    new_tm = np.full((350, 1000), 65535, dtype=np.uint16)
    new_tm[150:160, 200:210] = 32768
    pyramid.update_time_map(new_tm)
    assert pyramid._levels["mid"][2] is not None
    assert pyramid._levels["mid"][2].dtype == np.uint16
    assert pyramid._levels["mid"][2].shape == (
        pyramid._levels["mid"][1].height(),
        pyramid._levels["mid"][1].width(),
    )


def test_write_to_image_paint_across_zoom_levels_and_progress(qtbot, tmp_path):
    png_path = str(tmp_path / "paint_test.png")
    _create_hires_text_png(png_path, width=900, height=300)

    model = WriteToImageModel(
        id="wti_paint_quality",
        name="Text",
        text="Crisp Text Test",
        image_path=png_path,
    )
    item = WriteToImageGraphicsItem(model)
    assert item._time_map_hi is not None
    assert item._time_map_hi.dtype == np.uint16
    assert len(np.unique(item._time_map_hi[item._time_map_hi < 65535])) > 255

    opt = QStyleOptionGraphicsItem()

    for zoom_scale in (0.6, 1.6, 3.0):
        for progress, expect_ink in ((0.0, False), (0.5, True), (1.0, True)):
            item.set_progress(progress)
            canvas = QImage(300, 120, QImage.Format.Format_ARGB32_Premultiplied)
            canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(canvas)
            painter.setTransform(QTransform.fromScale(zoom_scale, zoom_scale))
            item.paint(painter, opt, None)
            painter.end()

            buf = np.frombuffer(canvas.constBits(), dtype=np.uint8).reshape((120, 300, 4))
            has_ink = bool(np.any(buf[:, :, 3] > 0))
            assert has_ink is expect_ink


def test_time_map_generator_supports_tall_1600px_skeletonization():
    img = QImage(600, 1800, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setPen(QColor(0, 0, 0, 255))
    painter.setFont(QFont("Arial", 48))
    painter.drawText(80, 200, "Line One")
    painter.drawText(80, 950, "Line Two")
    painter.drawText(80, 1600, "Line Three")
    painter.end()

    tm = generate_time_map(img, is_rtl=False)
    assert tm.dtype == np.uint8
    assert tm.shape == (1800, 600)
    assert np.any(tm < 255)
