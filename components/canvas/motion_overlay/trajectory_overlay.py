# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Isolated Visual Motion Trajectory Overlay for CanvasWorkspace.

Displays a non-interactive, non-serialized vector preview path and arrowhead
for any selected canvas item configured in `entrance_mode == "motion"`.
Never stored inside `user_items`, `SmartScheduler`, `.drawmotion`, or exports.
"""

import math
from typing import List, Optional
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsItem, QGraphicsObject

from core.motion_engine.motion_solver import MotionSolver


_STROKE_COLOR = QColor("#3FA36D")
_STROKE_GLOW = QColor(63, 163, 109, 65)


class MotionTrajectoryOverlay(QGraphicsObject):
    """Canvas-only guide overlay visualizing selected item motion entrance paths."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = QPainterPath()
        self._arrow_poly = QPolygonF()
        self._start_pt: Optional[QPointF] = None
        self._end_pt: Optional[QPointF] = None
        self._bounding_rect = QRectF()
        self._has_guide = False

        self.setZValue(9000)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsFocusable, False)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.hide()

    def boundingRect(self) -> QRectF:
        return self._bounding_rect

    def clear_guide(self):
        self.prepareGeometryChange()
        self._path = QPainterPath()
        self._arrow_poly = QPolygonF()
        self._start_pt = None
        self._end_pt = None
        self._bounding_rect = QRectF()
        self._has_guide = False
        self.hide()
        self.update()

    def sync_to_item(
        self,
        item,
        artboard_rect: Optional[QRectF] = None,
        is_blocked: bool = False,
    ):
        """Updates overlay path to track `item`'s configured motion trajectory."""
        if is_blocked or item is None:
            self.clear_guide()
            return

        if getattr(item, "entrance_mode", "draw") != "motion":
            self.clear_guide()
            return

        try:
            br = item.boundingRect()
            scale = float(item.scale())
            item_pos = QPointF(item.pos())
        except RuntimeError:
            self.clear_guide()
            return

        w = br.width() * scale
        h = br.height() * scale
        center_offset = QPointF(w * 0.5, h * 0.5)

        parent_board = item.parentItem() if hasattr(item, "parentItem") else None
        if artboard_rect is None:
            if parent_board is not None and hasattr(parent_board, "rect"):
                local_rect = parent_board.rect()
            else:
                local_rect = QRectF(0, 0, 1920, 1080)
        else:
            local_rect = QRectF(artboard_rect)

        def to_scene(pt: QPointF) -> QPointF:
            if parent_board is not None:
                return parent_board.mapToScene(pt)
            return pt

        settings = getattr(item, "motion_settings", {}) or {}
        style = str(settings.get("style", "hand_drag"))
        direction = str(settings.get("direction", "left"))
        easing = str(settings.get("easing", "smooth"))
        try:
            duration = max(0.4, float(settings.get("duration", 1.5)))
        except (TypeError, ValueError):
            duration = 1.5

        num_samples = 24
        pts: List[QPointF] = []
        for idx in range(num_samples):
            t_val = (idx / float(num_samples - 1)) * duration
            sol = MotionSolver.solve_frame(
                time_in_item=t_val,
                motion_duration=duration,
                motion_style=style,
                direction=direction,
                easing=easing,
                target_pos=item_pos,
                item_rect=br,
                item_scale=scale,
                artboard_rect=local_rect,
            )
            pos = sol["item_pos"]
            s_mult = float(sol.get("item_scale_mult", 1.0))
            local_center = QPointF(
                pos.x() + w * s_mult * 0.5,
                pos.y() + h * s_mult * 0.5,
            )
            pts.append(to_scene(local_center))

        target_scene_center = to_scene(QPointF(item_pos.x() + center_offset.x(), item_pos.y() + center_offset.y()))

        # Clip distant off-artboard segments slightly past the artboard border for crisp preview readability
        expanded_board = local_rect.adjusted(-90.0, -90.0, 90.0, 90.0)
        if parent_board is not None:
            expanded_scene = parent_board.mapRectToScene(expanded_board)
        else:
            expanded_scene = expanded_board

        filtered_pts = [p for p in pts if expanded_scene.contains(p)]
        if len(filtered_pts) < 2:
            filtered_pts = pts

        start_pt = filtered_pts[0]
        end_pt = target_scene_center
        travel_len = math.hypot(end_pt.x() - start_pt.x(), end_pt.y() - start_pt.y())

        self.prepareGeometryChange()
        path = QPainterPath()
        arrow_poly = QPolygonF()

        if travel_len >= 12.0:
            path.moveTo(filtered_pts[0])
            for pt in filtered_pts[1:-1]:
                path.lineTo(pt)
            path.lineTo(end_pt)

            # Build arrowhead aligned to final incoming tangent
            prev_pt = filtered_pts[-2] if math.hypot(end_pt.x() - filtered_pts[-2].x(), end_pt.y() - filtered_pts[-2].y()) > 4.0 else start_pt
            ang = math.atan2(end_pt.y() - prev_pt.y(), end_pt.x() - prev_pt.x())
            head_len = 15.0
            wing = 0.48
            p1 = QPointF(end_pt.x() - head_len * math.cos(ang - wing), end_pt.y() - head_len * math.sin(ang - wing))
            p2 = QPointF(end_pt.x() - head_len * math.cos(ang + wing), end_pt.y() - head_len * math.sin(ang + wing))
            arrow_poly = QPolygonF([end_pt, p1, p2])
            self._start_pt = start_pt
        else:
            # Centered animation indicator (e.g., elastic_pop, flip_3d, stationary zoom)
            radius = max(32.0, min(85.0, min(w, h) * 0.35))
            path.addEllipse(end_pt, radius, radius)
            self._start_pt = None

        self._path = path
        self._arrow_poly = arrow_poly
        self._end_pt = end_pt
        self._has_guide = True
        self._bounding_rect = path.boundingRect().united(arrow_poly.boundingRect()).adjusted(-24.0, -24.0, 24.0, 24.0)
        self.show()
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        if not self._has_guide or self._path.isEmpty():
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Soft halo under dashed path for high contrast against any background color
        glow_pen = QPen(_STROKE_GLOW, 6.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(glow_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self._path)

        # Crisp dashed vector trajectory
        dash_pen = QPen(_STROKE_COLOR, 2.5, Qt.PenStyle.DashLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        dash_pen.setDashPattern([6.0, 4.0])
        painter.setPen(dash_pen)
        painter.drawPath(self._path)

        painter.setPen(QPen(Qt.GlobalColor.white, 1.5))
        painter.setBrush(QBrush(_STROKE_COLOR))

        if self._start_pt is not None:
            painter.drawEllipse(self._start_pt, 5.5, 5.5)

        if not self._arrow_poly.isEmpty():
            painter.drawPolygon(self._arrow_poly)
        elif self._end_pt is not None:
            painter.drawEllipse(self._end_pt, 4.5, 4.5)

        painter.restore()
