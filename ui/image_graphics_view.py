import logging

import numpy as np
from PyQt6.QtCore import QPointF, Qt, pyqtSignal
from PyQt6.QtGui import QImage, QPainter, QPixmap
from PyQt6.QtWidgets import QGraphicsPixmapItem, QGraphicsScene, QGraphicsView

from model.zoom_model import ZoomModel
from services.image_utils import MASK_COLOR, mask_to_rgba_numpy

logger = logging.getLogger("Chromatify")


class ImageGraphicsView(QGraphicsView):
    image_clicked = pyqtSignal(QPointF, bool)
    mask_change_requested = pyqtSignal(int)
    def __init__(self, parent=None):
        super().__init__(parent)

        # Set up scene and pixmap item
        self._scene = QGraphicsScene(self)
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self.setScene(self._scene)
        self._zoom_model: ZoomModel | None = None
 
        self._interaction_enabled = True

        self._mask = None
        self._mask_item = None


        # Configure view
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(Qt.GlobalColor.black)

        # TODO - add logic to switch between drag modes?
        #self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)


    def set_pixmap(self, pixmap: QPixmap):
        self._scene.clear()
        self._pixmap_item = self._scene.addPixmap(pixmap)
        # Have to use BoundingRectShape here to ensure the entire pixmap is visible. Selection will change the zoom behaviour otherwise
        self._pixmap_item.setShapeMode(QGraphicsPixmapItem.ShapeMode.BoundingRectShape)
        self._scene.setSceneRect(self._pixmap_item.boundingRect())
        self._mask_item = None
        self._mask = None


    def set_zoom_model(self, zoom_model: ZoomModel):
        self._zoom_model = zoom_model
        self._zoom_model.zoomChanged.connect(self._apply_zoom)


    def set_interaction_enabled(self, enabled: bool):
        self._interaction_enabled = enabled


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


    def has_mask(self) -> bool:
        return self._mask is not None

    def set_mask_overlay(self, mask: np.ndarray) -> None:
        self._mask = mask
        self._render_mask_overlay()


    def _render_mask_overlay(self) -> None:
        if self._pixmap_item is None or self._mask is None:
            return

        # Convert numpy array to QPixmap
        rgba = mask_to_rgba_numpy(self._mask, MASK_COLOR)
        height, width, _ = rgba.shape
        image = QImage(rgba.data, width, height, width * 4, QImage.Format.Format_RGBA8888)
        mask_pixmap = QPixmap.fromImage(image.copy())

        # Add to scene
        if self._mask_item is None:
            self._mask_item = self._scene.addPixmap(mask_pixmap)
            self._mask_item.setZValue(1)
        else:
            self._mask_item.setPixmap(mask_pixmap)


    def clear_mask_overlay(self) -> None:
        if self._mask_item is None:
            self._mask = None
            return
        self._scene.removeItem(self._mask_item)
        self._mask_item = None
        self._mask = None



    def mousePressEvent(self, event) -> None:
        if self._interaction_enabled and self._pixmap_item is not None:

            left_button_pressed = event.button() == Qt.MouseButton.LeftButton

            # Map mouse position to scene position
            scene_pos = self.mapToScene(event.position().toPoint())
            # Map scene position to item position
            item_pos = self._pixmap_item.mapFromScene(scene_pos)
            # Check if item position is within pixmap item
            if self._pixmap_item.contains(item_pos):
                self.image_clicked.emit(item_pos, left_button_pressed)
                event.accept()
                return

        super().mousePressEvent(event)



    def wheelEvent(self, event) -> None:

        if not self._interaction_enabled or self._pixmap_item is None or self._zoom_model is None:
            super().wheelEvent(event)
            return

        delta_y = event.angleDelta().y()
        direction = 1 if delta_y > 0 else -1

        # If Ctrl is pressed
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



    @property
    def scene(self) -> QGraphicsScene:
        return self._scene

    @property
    def pixmap_item(self) -> QGraphicsPixmapItem | None:
        return self._pixmap_item



