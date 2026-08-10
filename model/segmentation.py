import numpy as np
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtWidgets import QListWidget, QListWidgetItem

from services.colour_pool import ColourPool
from services.image_utils import (
    calculate_mask_bounding_box_coords,
    calculate_mask_bounding_box_size,
)


class Sam2SegmentationResult:
    """
    Model for segmentation results from the SAM2 model
    """
    def __init__(self, 
        masks: np.ndarray, 
        scores: np.ndarray, 
        logits: np.ndarray, 
        click_positions: list[QPointF], 
        click_labels: list[int],
        active_mask_index: int
        ):
        self.masks = masks
        self.scores = scores
        self.logits = logits
        self.click_positions = click_positions
        self.click_labels = click_labels
        self.active_mask_index = active_mask_index
        self._refine_in_progress = False

    def change_active_mask_index(self, direction: int):
        new_index = self.active_mask_index - direction
        if new_index < 0:
            new_index = len(self.masks) - 1
        if new_index >= len(self.masks):
            new_index = 0

        self.active_mask_index = new_index
        return self.active_mask_index

    def get_description(self) -> str:
        if self.masks is None or len(self.masks) == 0 or self.active_mask_index is None:
            return ""

        mask = self.masks[self.active_mask_index]
        width, height = calculate_mask_bounding_box_size(mask)

        if width is None or height is None:
            return ""

        score = self.scores[self.active_mask_index]
        return f"Mask {self.active_mask_index + 1}/{len(self.masks)} - {width} x {height} px - score: {score:.2f}"

    def refine(self, new_result: 'Sam2SegmentationResult'):
        self.logits = new_result.logits
        self.masks = new_result.masks
        self.scores = new_result.scores
        self.active_mask_index = new_result.active_mask_index
        self.refine_in_progress = False

    @property
    def refine_in_progress(self) -> bool:
        return self._refine_in_progress

    @refine_in_progress.setter
    def refine_in_progress(self, value: bool):
        self._refine_in_progress = value



class SelectionListEntry:
    """
    Model for selection list entries in the UI
    """
    def __init__(self, 
        id: int, 
        mask: np.ndarray, 
        score: float,
        source_mask_index: int,
        source_mask_count: int,
        overlay_colour: tuple[int, int, int],
        reference_selection: bool = False
        ):
        self.id = id
        self.mask = mask
        self.score = score
        self.source_mask_index = source_mask_index
        self.source_mask_count = source_mask_count
        self.overlay_colour = overlay_colour
        self.list_item = None
        self.feather_radius = 0
        self.reference_selection = reference_selection

    @classmethod
    def from_segmentation_result(cls, segmentation_result: Sam2SegmentationResult, id: int):
        return cls(
            id=id,
            mask = segmentation_result.masks[segmentation_result.active_mask_index],
            score = segmentation_result.scores[segmentation_result.active_mask_index],
            source_mask_index = segmentation_result.active_mask_index,
            source_mask_count = len(segmentation_result.masks),
            overlay_colour = ColourPool.get_colour()
        )

    @classmethod
    def from_rect(cls, mask: np.ndarray, id: int):
        return cls(
            id = id,
            mask = mask,
            score = 0.0,
            source_mask_index = 0,
            source_mask_count = 0,
            reference_selection = True,
            overlay_colour = ColourPool.get_colour()
        )

    def add_to_list(self, list: QListWidget):
        item = QListWidgetItem(self.generate_name())

        # Link the widget item to  this selection list entry
        item.setData(Qt.ItemDataRole.UserRole, self)
        list.addItem(item)
        self.list_item = item

    def refresh_name(self):
        if self.list_item is None:
            return

        self.list_item.setText(self.generate_name())

    def generate_name(self) -> str:
        if self.reference_selection:
            x_min, y_min, x_max, y_max = calculate_mask_bounding_box_coords(self.mask)
            width = x_max - x_min + 1
            height = y_max - y_min + 1
            return f"Reference selection [{width} x {height} px]"
        else:
            return f"Mask #{self.id:02d}: {self.source_mask_index + 1}/{self.source_mask_count} - score: {self.score:.2f} - feather: {self.feather_radius:2}px"

