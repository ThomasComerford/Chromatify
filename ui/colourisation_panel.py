import logging

import numpy as np
from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QPainter, QPixmap
from PyQt6.QtWidgets import QDialog

from model.image_layer import ImageLayer, ImageLayerType
from services.context_calculator import ImageContextCalculator
from services.image_utils import apply_mask_as_alpha, calculate_mask_bounding_box_coords
from ui.image_graphics_view import ImageGraphicsView

logger = logging.getLogger("Chromatify")

class ColourisationPanel(QDialog):

    def __init__(self, parent, pixmap: QPixmap, selection: np.ndarray | None = None):
        super().__init__(parent)
        self.pixmap = pixmap.copy()
        self.selection = selection

        self.context_calculator = None
        self.current_context_percent = 0
        self.last_context_percent = 0
        self.zoom_model = None

        if selection is not None:
            selection_rect = self._build_selection_rect(selection)
            if selection_rect is not None:
                self.context_calculator = ImageContextCalculator(pixmap, selection_rect)
                self.current_context_percent = self.context_calculator.initial_context_increase()

        self._image_view = ImageGraphicsView()
        self._image_view.set_pixmap(self._get_pixmap())
        self._image_view.fit_image()

    def _save_new_layer(self, layer_name: str) -> None:
        if self.last_result_pixmap is None:
            logger.error("Nothing to save")
            return

        source_pixmap = None

        if self.context_calculator is not None:
            #  Create blank pixmap
            pixmap_with_mask = QPixmap(self.pixmap.width(), self.pixmap.height())
            pixmap_with_mask.fill(Qt.GlobalColor.transparent)

            # Use expanded_rect to get QRect
            mask_location = self.context_calculator.expanded_rect(self.current_context_percent)

            # Check that mask_location matches the size of the last result pixmap
            if mask_location.width() != self.last_result_pixmap.width() or mask_location.height() != self.last_result_pixmap.height():
                raise ValueError(f"Mask location size mismatch - mask location: {mask_location.width()}x{mask_location.height()}, last result pixmap: {self.last_result_pixmap.width()}x{self.last_result_pixmap.height()}")

            # draw last_result_pixmap onto blank pixmap at the QRect
            painter = QPainter(pixmap_with_mask)
            painter.drawPixmap(mask_location, self.last_result_pixmap)
            painter.end()

            source_pixmap = apply_mask_as_alpha(pixmap_with_mask, self.selection)
        else:
            source_pixmap = self.last_result_pixmap

        # Create new image layer
        layer_type = ImageLayerType.COLOURISED_LAYER if self.selection is None else ImageLayerType.COLOURISED_SELECTION
        layer = ImageLayer(layer_name, source_pixmap, layer_type)
        self.parent.image_layers.append(layer)
        self.parent.current_layer = layer

        # Add new image layer to layer tree
        self.parent._rebuild_layer_tree()

        # Select the new layer in the layer tree
        self.parent.image_editor.control_panel.layer_tree.setCurrentItem(layer.tree_item)

        # Close the panel
        self.close()

        # Display the new layer
        self.parent.display_current_layer()

    @property
    def image_view(self) -> ImageGraphicsView:
        return self._image_view

    def _build_selection_rect(self, selection: np.ndarray) -> QRect:
        coords = calculate_mask_bounding_box_coords(selection)
        if coords is None:
            return None
        min_x, min_y, max_x, max_y = coords
        return QRect(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)

    def _get_pixmap(self) -> QPixmap:
        if self.context_calculator is not None:
            return self.context_calculator.pixmap_at(self.current_context_percent)
        else:
            return self.pixmap

    def _on_context_slider_changed(self, value: int) -> None:
        if self.context_calculator is not None:
            self.current_context_percent = value
            self.image_view.set_pixmap(self._get_pixmap())
            if self.zoom_model is None:
                self.image_view.fit_image()
            else:
                self.zoom_model.reset()
                self.zoom_model.set_image_size(self._get_pixmap().width(), self._get_pixmap().height())
                self.zoom_model.set_viewport_size(self.image_view.viewport().width(), self.image_view.viewport().height())

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.zoom_model is None:
            self.image_view.fit_image()
        else:
            self.zoom_model.reset()
            self.zoom_model.set_image_size(self._get_pixmap().width(), self._get_pixmap().height())
            self.zoom_model.set_viewport_size(self.image_view.viewport().width(), self.image_view.viewport().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.zoom_model is None:
            self.image_view.fit_image()
