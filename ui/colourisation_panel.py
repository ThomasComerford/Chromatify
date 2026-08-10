import logging

import numpy as np
from PIL import Image, ImageEnhance
from PyQt6.QtCore import QRect, Qt, QThread, QTimer
from PyQt6.QtGui import QPainter, QPixmap
from PyQt6.QtWidgets import QDialog

from model.image_layer import ImageLayer, ImageLayerType
from model.job_state import JobState, JobStatusEnum
from services.context_calculator import ImageContextCalculator
from services.image_utils import (
    apply_mask_as_alpha,
    calculate_mask_bounding_box_coords,
    pil_to_qpixmap,
)
from services.status_server import job_status_store
from ui.adjustment_controls_widget import (
    DEFAULT_CONTRAST_VALUE,
    DEFAULT_SATURATION_VALUE,
    DEFAULT_TINT_VALUE,
    AdjustmentControlsWidget,
)
from ui.busy_overlay import BusyOverlay
from ui.image_graphics_view import ImageGraphicsView
from workers.colourise_worker import ColouriseWorker

logger = logging.getLogger("Chromatify")

TINT_STRENGTH = 40.0

class ColourisationPanel(QDialog):
    """
    Base class for colourisation panels
    """

    def __init__(self, parent, pixmap: QPixmap, selection: np.ndarray | None = None):
        super().__init__(parent)
        self.pixmap = pixmap.copy()
        self.colourised_pixmap = None
        self.selection = selection

        self.context_calculator = None
        self.current_context_percent = 0
        self.last_context_percent = 0
        self.zoom_model = None
        self.busy_overlay = BusyOverlay(self)
        self._job_state: JobState | None = None
        self._colourise_thread: QThread | None = None
        self._colourise_worker: ColouriseWorker | None = None
        self._status_timer: QTimer | None = None

        self.adjustment_controls_widget = AdjustmentControlsWidget()
        self.adjustment_controls_widget.adjustment_changed.connect(self._on_adjustment_changed)

        if selection is not None:
            selection_rect = self._build_selection_rect(selection)
            if selection_rect is not None:
                self.context_calculator = ImageContextCalculator(pixmap, selection_rect)
                self.current_context_percent = self.context_calculator.initial_context_increase()

        self._image_view = ImageGraphicsView()
        self._image_view.set_pixmap(self.get_pixmap())
        self._image_view.fit_image()

    def _save_new_layer(self, layer_name: str) -> None:
        if self.get_colourised_pixmap() is None:
            logger.error("Nothing to save")
            return

        colourised_pixmap = self.get_colourised_pixmap()
        source_pixmap = None

        if self.context_calculator is not None:
            #  Create blank pixmap
            pixmap_with_mask = QPixmap(self.pixmap.width(), self.pixmap.height())
            pixmap_with_mask.fill(Qt.GlobalColor.transparent)

            # Use expanded_rect to get QRect
            mask_location = self.context_calculator.expanded_rect(self.current_context_percent)

            # Check that mask_location matches the size of the colourised pixmap
            if mask_location.width() != colourised_pixmap.width() or mask_location.height() != colourised_pixmap.height():
                raise ValueError(f"Mask location size mismatch - mask location: {mask_location.width()}x{mask_location.height()}, colourised pixmap: {colourised_pixmap.width()}x{colourised_pixmap.height()}")

            # draw colourised_pixmap onto blank pixmap at the QRect
            painter = QPainter(pixmap_with_mask)
            painter.drawPixmap(mask_location, colourised_pixmap)
            painter.end()

            source_pixmap = apply_mask_as_alpha(pixmap_with_mask, self.selection)
        else:
            source_pixmap = colourised_pixmap

        # Create new image layer
        layer_type = ImageLayerType.COLOURISED_LAYER if self.selection is None else ImageLayerType.COLOURISED_SELECTION
        layer = ImageLayer(layer_name, source_pixmap, layer_type)
        self.parent.image_layers.append(layer)
        self.parent.current_layer = layer

        # Add new image layer to layer tree
        self.parent.rebuild_layer_tree()
        self.parent.update_layer_effect_controls()

        # Select the new layer in the layer tree
        self.parent.image_editor.control_panel.layer_tree.setCurrentItem(layer.tree_item)

        # Close the panel
        self.close()

        # Display the new layer
        self.parent.display_current_layer()

    @property
    def image_view(self) -> ImageGraphicsView:
        return self._image_view

    @property
    def job_state(self):
        return self._job_state

    def _build_selection_rect(self, selection: np.ndarray) -> QRect:
        coords = calculate_mask_bounding_box_coords(selection)
        if coords is None:
            return None
        min_x, min_y, max_x, max_y = coords
        return QRect(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)

    def get_pixmap(self) -> QPixmap:
        if self.context_calculator is not None:
            return self.context_calculator.pixmap_at(self.current_context_percent)
        else:
            return self.pixmap

    def get_colourised_pixmap(self) -> QPixmap | None:
        if self.colourised_pixmap is None:
            return None
        return self._apply_adjustments(self.colourised_pixmap, self._get_adjustments())

    def set_colourised_pixmap(self, pixmap: QPixmap) -> None:
        self.colourised_pixmap = pixmap

    def update_job_state(self):
        self._job_state = job_status_store.get()

    def reset_job_state(self):
        job_status_store.update(status=JobStatusEnum.PENDING, progress=0, message=None, start_time=None, end_time=None)
        self.update_job_state()

    def _get_adjustments(self) -> dict | None:
        return self.adjustment_controls_widget.get_adjustment_values()

    def _apply_adjustments(self, pixmap: QPixmap, adjustments: dict) -> QPixmap:
        if adjustments is None:
            return pixmap

        tint = adjustments.get("tint", DEFAULT_TINT_VALUE)
        saturation = adjustments.get("saturation", DEFAULT_SATURATION_VALUE)
        contrast = adjustments.get("contrast", DEFAULT_CONTRAST_VALUE)
        
        # Return original pixmap if no adjustments are made
        if tint == DEFAULT_TINT_VALUE and saturation == DEFAULT_SATURATION_VALUE and contrast == DEFAULT_CONTRAST_VALUE:
            return pixmap

        # convert pixmap to Image
        image = Image.fromqpixmap(pixmap).convert("RGB")

        if tint != DEFAULT_TINT_VALUE:
            image = self._apply_tint(image, tint)

        if saturation != DEFAULT_SATURATION_VALUE:
            image = ImageEnhance.Color(image).enhance(saturation / 100.0)

        if contrast != DEFAULT_CONTRAST_VALUE:
            image = ImageEnhance.Contrast(image).enhance((contrast + 100) / 100.0)

        return pil_to_qpixmap(image)

    def _apply_tint(self, image: Image.Image, tint: int) -> Image.Image:
        """
        Basic tint algorithm
        Adjust red and green channels to increase tint, adjust blue channel to decrease tint
        """
        rgb = np.asarray(image, dtype=np.float32)

        magnitude = tint / 100.0
        strength = TINT_STRENGTH

        rgb[..., 0] += magnitude * strength
        rgb[..., 1] += magnitude * (strength * 0.5)
        rgb[..., 2] -= magnitude * strength

        # Clip values to 0-255 and convert to uint8
        rgb = np.clip(rgb, 0, 255).astype(np.uint8)
        return Image.fromarray(rgb)

    def _on_adjustment_changed(self) -> None:
        if self.colourised_pixmap is None:
            return

        self.image_view.set_pixmap(self.get_colourised_pixmap())

    def _on_context_slider_changed(self, value: int) -> None:
        if self.context_calculator is not None:
            self.current_context_percent = value
            self.image_view.set_pixmap(self.get_pixmap())
            self.set_colourised_pixmap(None)
            if self.zoom_model is None:
                self.image_view.fit_image()
            else:
                self.zoom_model.reset()
                self.zoom_model.set_image_size(self.get_pixmap().width(), self.get_pixmap().height())
                self.zoom_model.set_viewport_size(self.image_view.viewport().width(), self.image_view.viewport().height())

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.zoom_model is None:
            self.image_view.fit_image()
        else:
            self.zoom_model.reset()
            self.zoom_model.set_image_size(self.get_pixmap().width(), self.get_pixmap().height())
            self.zoom_model.set_viewport_size(self.image_view.viewport().width(), self.image_view.viewport().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.zoom_model is None:
            self.image_view.fit_image()
