from PyQt6.QtWidgets import QGraphicsView
from PyQt6.QtWidgets import QGraphicsScene

from PyQt6.QtGui import QPainter
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QGraphicsPixmapItem
from PyQt6.QtCore import Qt

import logging

from model.zoom_model import ZoomModel


logger = logging.getLogger("Chromatify")


class ImageGraphicsView(QGraphicsView):
    def __init__(self, parent=None):
        super().__init__(parent)

        # Set up scene and pixmap item
        self._scene = QGraphicsScene(self)
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self.setScene(self._scene)
        self._zoom_model: ZoomModel | None = None
 
        self._interaction_enabled = True



        # Configure view
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(Qt.GlobalColor.black)

    def set_pixmap(self, pixmap: QPixmap):
        self._scene.clear()
        self._pixmap_item = self._scene.addPixmap(pixmap)
        self._scene.setSceneRect(self._pixmap_item.boundingRect())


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
        self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)



    def wheelEvent(self, event) -> None:
        if not self._interaction_enabled or self._pixmap_item is None or self._zoom_model is None:
            super().wheelEvent(event)
            return

        delta_y = event.angleDelta().y()
        if delta_y == 0:
            super().wheelEvent(event)
            return

        direction = 1 if delta_y > 0 else -1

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



