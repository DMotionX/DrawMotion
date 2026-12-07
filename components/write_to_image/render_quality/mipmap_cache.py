"""
Crisp Area-Filtered Display Mipmap Pyramid & High-Precision Time-Map Reveal LUT.

Fixes three visual artifacts during live handwriting playback:
1. Eliminates zoom-out blurriness (`1.25x` undersampling & fractional DPR Qt
   compositing) by using exact 2:1 `2.5x` `cv2.INTER_AREA` preview textures and
   compositing at 1:1 physical pixels before assigning DPR.
2. Replaces coarse 255-step `uint8` mask chunks with 65,534-step `uint16` temporal
   resolution so ink flows continuously beneath the pen tip without stepping.
3. Replaces wide Voronoi opacity feathering (which dimmed whole stroke slices) with
   a sharp full-opacity reveal wavefront and 1px AA-halo dilation on mip time maps
   so stroke edges never clip until `progress == 1.0`.
"""

import math
from typing import Dict, Optional, Tuple
import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QPixmap


_LUT_IDX_U8 = np.arange(256, dtype=np.float32)
_LUT_IDX_U16 = np.arange(65536, dtype=np.float32)
_KERNEL_3X3 = np.ones((3, 3), dtype=np.uint8)


def build_feathered_reveal_mask(time_map: np.ndarray, progress: float) -> np.ndarray:
    """
    Produces a crisp 8-bit alpha reveal mask [0..255] for either `uint16`
    (0..65534 foreground, 65535 background) or `uint8` (0..254 foreground,
    255 background) time maps while keeping revealed ink at full 100% opacity.
    """
    p = max(0.0, min(1.0, float(progress)))
    if p <= 0.0:
        return np.zeros(time_map.shape, dtype=np.uint8)
    if p >= 1.0:
        return np.full(time_map.shape, 255, dtype=np.uint8)

    if time_map.dtype == np.uint16:
        thresh = p * 65534.0
        feather = 24.0
        lut = np.clip(
            (thresh + feather - _LUT_IDX_U16) * (255.0 / (2.0 * feather)),
            0.0,
            255.0,
        ).astype(np.uint8)
        lut[65535] = 0
        return lut[time_map]

    thresh = p * 254.0
    feather = 0.6
    lut = np.clip(
        (thresh + feather - _LUT_IDX_U8) * (255.0 / (2.0 * feather)),
        0.0,
        255.0,
    ).astype(np.uint8)
    lut[255] = 0
    return lut[time_map]


def _downsample_time_map(base_time_map: Optional[np.ndarray], target_w: int, target_h: int) -> Optional[np.ndarray]:
    """
    Downsamples a `uint8` or `uint16` time map while propagating valid stroke
    timestamps 1px outward into adjacent background pixels so `cv2.INTER_AREA`
    anti-aliased stroke edges in mip images are never clipped during animation.
    """
    if base_time_map is None or base_time_map.size == 0:
        return None

    bg_val = 65535 if base_time_map.dtype == np.uint16 else 255
    eroded = cv2.erode(base_time_map, _KERNEL_3X3, iterations=1)
    padded = np.where(base_time_map == bg_val, eroded, base_time_map)
    return np.ascontiguousarray(
        cv2.resize(padded, (target_w, target_h), interpolation=cv2.INTER_NEAREST)
    )


class TextDisplayPyramid:
    """
    Cached multi-resolution display pyramid (`QPixmap`, `QImage`, `time_map`)
    matched by painter world scale so logical boundingRect stays invariant.
    """

    def __init__(self, base_pixmap: QPixmap, base_time_map: Optional[np.ndarray] = None):
        self._levels: Dict[str, Tuple[QPixmap, QImage, Optional[np.ndarray], float]] = {}
        self._unscaled_imgs: Dict[int, QImage] = {}
        self._build(base_pixmap, base_time_map)

    def _register_unscaled(self, img: QImage):
        img_1x = img.copy()
        img_1x.setDevicePixelRatio(1.0)
        self._unscaled_imgs[id(img)] = img_1x

    def get_unscaled_image(self, render_img: QImage) -> QImage:
        """Returns cached 1:1 physical pixel copy (`dpr=1.0`) for crisp compositing."""
        cached = self._unscaled_imgs.get(id(render_img))
        if cached is not None:
            return cached
        fallback = render_img.copy()
        fallback.setDevicePixelRatio(1.0)
        return fallback

    def _build(self, base_pixmap: QPixmap, base_time_map: Optional[np.ndarray]):
        if base_pixmap is None or base_pixmap.isNull():
            return

        base_dpr = max(1.0, float(base_pixmap.devicePixelRatio()))
        base_img = base_pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        base_img.setDevicePixelRatio(base_dpr)

        orig_w = base_img.width()
        orig_h = base_img.height()
        logical_w = orig_w / base_dpr

        self._levels["high"] = (base_pixmap, base_img, base_time_map, base_dpr)
        self._register_unscaled(base_img)

        if orig_w < 120 or orig_h < 40 or logical_w <= 1.0:
            return

        # Extract base ARGB32 bytes cleanly once for crisp 2:1 (2.5x) INTER_AREA mip generation
        ptr = base_img.constBits()
        stride = base_img.bytesPerLine()
        raw = np.frombuffer(ptr, dtype=np.uint8).reshape((orig_h, stride))
        rgba_src = np.ascontiguousarray(raw[:, : orig_w * 4].reshape((orig_h, orig_w, 4)))

        target_dpr = 2.5
        if base_dpr > target_dpr + 0.35:
            scale_ratio = target_dpr / base_dpr
            mip_w = max(16, int(round(orig_w * scale_ratio)))
            mip_h = max(16, int(round(orig_h * scale_ratio)))

            mip_arr = np.ascontiguousarray(
                cv2.resize(rgba_src, (mip_w, mip_h), interpolation=cv2.INTER_AREA)
            )
            mip_bytes = mip_arr.tobytes()
            mip_img = QImage(
                mip_bytes,
                mip_w,
                mip_h,
                mip_w * 4,
                QImage.Format.Format_ARGB32_Premultiplied,
            ).copy()
            exact_dpr = float(mip_w) / float(logical_w)
            mip_img.setDevicePixelRatio(exact_dpr)

            mip_pix = QPixmap.fromImage(mip_img)
            mip_pix.setDevicePixelRatio(exact_dpr)

            mip_tm = _downsample_time_map(base_time_map, mip_w, mip_h)

            self._levels["mid"] = (mip_pix, mip_img, mip_tm, exact_dpr)
            self._register_unscaled(mip_img)

    def update_time_map(self, base_time_map: Optional[np.ndarray]):
        """Rebuilds mip level time maps cleanly when algorithm changes without rebuilding RGBA textures."""
        if "high" not in self._levels:
            return
        high_pix, high_img, _, high_dpr = self._levels["high"]
        self._levels["high"] = (high_pix, high_img, base_time_map, high_dpr)

        if "mid" in self._levels:
            pix, img, _, dpr = self._levels["mid"]
            mip_tm = _downsample_time_map(base_time_map, img.width(), img.height())
            self._levels["mid"] = (pix, img, mip_tm, dpr)

    def select_level(self, painter: Optional[QPainter] = None) -> Optional[Tuple[QPixmap, QImage, Optional[np.ndarray], float]]:
        """
        Selects optimal mip level matching painter's screen transform scale:
        - Zoomed in / HD-4K Export (`world_scale >= 2.2`): Full 5x original
        - Standard workspace preview (`world_scale < 2.2`): Sharp 2.5x exact-ratio AREA mipmap
        """
        if not self._levels:
            return None

        world_scale = 1.5
        if painter is not None:
            try:
                m = painter.worldTransform()
                world_scale = math.hypot(float(m.m11()), float(m.m12()))
            except Exception:
                world_scale = 1.5

        if world_scale < 2.20 and "mid" in self._levels:
            return self._levels["mid"]
        return self._levels.get("high")
