import numpy as np
from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
)

from model.zoom_model import ZoomModel
from services.image_utils import render_overlaid_masks_as_rgba

MOVE_THRESHOLD_PIXELS = 4


class ImageGraphicsView(QGraphicsView):
    image_clicked = pyqtSignal(QPointF, Qt.MouseButton, Qt.KeyboardModifier)
    mask_change_requested = pyqtSignal(int)
    rect_selection_done = pyqtSignal(QRectF)

    def __init__(self, parent=None):
        super().__init__(parent)

        # Set up scene and pixmap item
        self._scene = QGraphicsScene(self)
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self.setScene(self._scene)
        self._zoom_model: ZoomModel | None = None
        self._mask_overlay_item = None

        # Rectangular selections
        self._rect_selection_active = False
        self._rect_selection_start_pos = QPointF(0, 0)
        self._rect_selection_current = QPointF(0, 0)
        self._rect_selection_item = None

        # Configure view
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(Qt.GlobalColor.black)

        self._panning = False
        self._pan_start_pos = QPoint(0, 0)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)

    def set_pixmap(self, pixmap: QPixmap) -> None:
        if self._pixmap_item is None:
            self._pixmap_item = self._scene.addPixmap(pixmap)
            # Have to use BoundingRectShape here to ensure the entire pixmap is visible. Selection will change the zoom behaviour otherwise
            self._pixmap_item.setShapeMode(QGraphicsPixmapItem.ShapeMode.BoundingRectShape)
        else:
            self._pixmap_item.setPixmap(pixmap)

        self._scene.setSceneRect(self._pixmap_item.boundingRect())

        # Clear overlays that clear() used to remove for free
        self.clear_mask_overlays()
        if self._rect_selection_item is not None:
            self._scene.removeItem(self._rect_selection_item)
            self._rect_selection_item = None
        self._rect_selection_active = False

        if self._zoom_model is not None:
            self._apply_zoom(self._zoom_model.effective_scale())

    def set_zoom_model(self, zoom_model: ZoomModel):
        self._zoom_model = zoom_model
        self._zoom_model.zoomChanged.connect(self._apply_zoom)

    def _apply_zoom(self, scale: float) -> None:
        if self._pixmap_item is None:
            return
        if self._zoom_model.anchored_to_fit:
            self.fit_image()
        else:
            self.resetTransform()
            self.scale(scale, scale)

    def fit_image(self) -> None:
        if self._pixmap_item is None:
            return
        self.resetTransform()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def set_mask_overlays(self, mask_layers: list[tuple[np.ndarray, tuple[int, int, int, int]]]) -> None:
        if self._pixmap_item is None:
            return

        if not mask_layers:
            self.clear_mask_overlays()
            return

        width = self._pixmap_item.pixmap().width()
        height = self._pixmap_item.pixmap().height()
        rgba = render_overlaid_masks_as_rgba(mask_layers, height, width)

        image = QImage(rgba.data, width, height, width * 4, QImage.Format.Format_RGBA8888)
        mask_pixmap = QPixmap.fromImage(image.copy())

        # Add to scene
        if self._mask_overlay_item is None:
            self._mask_overlay_item = self._scene.addPixmap(mask_pixmap)
            self._mask_overlay_item.setZValue(1)
        else:
            self._mask_overlay_item.setPixmap(mask_pixmap)

    def clear_mask_overlays(self) -> None:
        if self._mask_overlay_item is not None:
            self._scene.removeItem(self._mask_overlay_item)
            self._mask_overlay_item = None

    def mousePressEvent(self, event) -> None:
        if self._pixmap_item is None:
            super().mousePressEvent(event)
            return

        # Shift+Right Click is used when refining a selection, so only pan if shift is not held down
        if self._right_click_no_shift(event):
            self._panning = True
            self._pan_moved = False
            self._pan_start_pos = event.position().toPoint()
            self._pan_press_pos = self._pan_start_pos
            event.accept()
            return

        item_pos, clamped_pos = self._get_clamped_mouse_position(event)
        if self._pixmap_item.contains(item_pos):
            if self._left_click_with_ctrl(event):
                self._rect_selection_active = True
                self._rect_selection_start_pos = clamped_pos
                self._rect_selection_current = self._rect_selection_start_pos
                self._rect_selection_item = self._add_rect_selection_item(
                    self._scene, QRectF(self._rect_selection_start_pos, 
                    self._rect_selection_start_pos)
                    )
                self._rect_selection_item.setZValue(2)
                event.accept()
                return
            else:
                self.image_clicked.emit(item_pos, event.button(), event.modifiers())

    def mouseReleaseEvent(self, event) -> None:
        # On right click, if panning is active, emit the image clicked event if it was not considered a pan motion
        if event.button() == Qt.MouseButton.RightButton and self._panning:
            was_click = not self._pan_moved
            self._panning = False
            if was_click and self._pixmap_item is not None:
                # Map coordinates and emit event
                scene_pos = self.mapToScene(event.position().toPoint())
                item_pos = self._pixmap_item.mapFromScene(scene_pos)
                if self._pixmap_item.contains(item_pos):
                    self.image_clicked.emit(item_pos, event.button(), event.modifiers())
            event.accept()
            return

        # On left click, if a rectangle selection is active, emit the rect event if the distance is above threshold
        if event.button() == Qt.MouseButton.LeftButton and self._rect_selection_active:
            item_pos, clamped_pos = self._get_clamped_mouse_position(event)
            move_distance = (clamped_pos - self._rect_selection_start_pos).manhattanLength()
            self._rect_selection_active = False
            self._scene.removeItem(self._rect_selection_item)
            self._rect_selection_item = None
            if move_distance > MOVE_THRESHOLD_PIXELS:
                self.rect_selection_done.emit(QRectF(self._rect_selection_start_pos, self._rect_selection_current).normalized())
            event.accept()
            return


    def mouseMoveEvent(self, event) -> None:
        # Update scrollbars if panning is active
        if self._panning:
            delta = event.position().toPoint() - self._pan_start_pos
            if abs(delta.x()) > 0 or abs(delta.y()) > 0:
                # Use manhattan length to measure how far the mouse moved
                if (event.position().toPoint() - self._pan_press_pos).manhattanLength() > MOVE_THRESHOLD_PIXELS:
                    self._pan_moved = True
                # Update scroll bars
                self._pan_start_pos = event.position().toPoint()
                self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
                self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
            return

        # On left click, if a rectangle selection is active, update the selection
        if self._rect_selection_active:
            _, clamped_pos = self._get_clamped_mouse_position(event)
            move_distance = (clamped_pos - self._rect_selection_start_pos).manhattanLength()
            if move_distance > MOVE_THRESHOLD_PIXELS:
                self._rect_selection_current = clamped_pos
                self._rect_selection_item.setRect(
                    QRectF(self._rect_selection_start_pos, self._rect_selection_current).normalized()
                    )
                event.accept()
                return

        super().mouseMoveEvent(event)

    def wheelEvent(self, event) -> None:
        if self._pixmap_item is None or self._zoom_model is None:
            super().wheelEvent(event)
            return

        delta_y = event.angleDelta().y()
        direction = 1 if delta_y > 0 else -1

        # If Ctrl is pressed, switch to the next mask
        if event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.mask_change_requested.emit(direction)
            event.accept()
            return
        else:
            if delta_y == 0:
                super().wheelEvent(event)
                return

            # Ask the zoom model to step the zoom
            self._zoom_model.step(direction)
            event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Tell the zoom model about the new viewport size
        if self._zoom_model:
            vp = self.viewport()
            self._zoom_model.set_viewport_size(vp.width(), vp.height())

    def _right_click_no_shift(self, event) -> bool:
        return event.button() == Qt.MouseButton.RightButton and not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier)

    def _left_click_with_ctrl(self, event) -> bool:
        return event.button() == Qt.MouseButton.LeftButton and event.modifiers() & Qt.KeyboardModifier.ControlModifier

    def _get_clamped_mouse_position(self, event: QMouseEvent) -> tuple[QPointF, QPointF]:
        # Map mouse position to scene position
        scene_pos = self.mapToScene(event.position().toPoint())
        # Map scene position to item position
        item_pos = self._pixmap_item.mapFromScene(scene_pos)
        return item_pos, self._clamp_to_pixmap(item_pos, self._pixmap_item.pixmap())

    def _clamp_to_pixmap(self, point: QPointF, pixmap: QPixmap) -> QPointF:
        return QPointF(
            max(0.0, min(point.x(), float(pixmap.width() - 1))),
            max(0.0, min(point.y(), float(pixmap.height() - 1))),
        )

    def _add_rect_selection_item(self, scene: QGraphicsScene, rect: QRectF) -> QGraphicsRectItem:
        pen = QPen(Qt.GlobalColor.white)
        pen.setStyle(Qt.PenStyle.DashLine)
        brush = QBrush(QColor(255, 255, 255, 40))
        return scene.addRect(rect, pen, brush)

    @property
    def pixmap_item(self) -> QGraphicsPixmapItem | None:
        return self._pixmap_item


