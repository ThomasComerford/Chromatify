from PyQt6.QtWidgets import QListWidget, QListWidgetItem
from PyQt6.QtCore import QPointF
from PyQt6.QtCore import Qt

import numpy as np

from services.image_utils import calculate_mask_bounding_box_size


class Sam2SegmentationResult:
    def __init__(self, 
        click_position: QPointF, 
        masks: np.ndarray, 
        scores: np.ndarray, 
        logits: np.ndarray, 
        active_mask_index: int
        ):
        self.click_position = click_position
        self.masks = masks
        self.scores = scores
        self.logits = logits
        self.active_mask_index = active_mask_index


    def change_active_mask_index(self, direction: int):
        new_index = self.active_mask_index + direction
        if new_index < 0:
            new_index = len(self.masks) - 1
        if new_index >= len(self.masks):
            new_index = 0

        self.active_mask_index = new_index
        return self.active_mask_index

    def get_description(self) -> str:
        mask = self.masks[self.active_mask_index]
        width, height = calculate_mask_bounding_box_size(mask)
        score = self.scores[self.active_mask_index]
        return f"Mask {self.active_mask_index + 1}/{len(self.masks)} - {width} x {height} px - score: {score:.2f}"


class SelectionListEntry:
    def __init__(self, 
        id: int, 
        mask: np.ndarray, 
        score: float,
        source_mask_index: int,
        source_mask_count: int,
        ):
        self.id = id
        self.mask = mask
        self.score = score
        self.source_mask_index = source_mask_index
        self.source_mask_count = source_mask_count

    @classmethod
    def from_segmentation_result(cls, segmentation_result: Sam2SegmentationResult, id: int):
        return cls(
            id=id,
            mask=segmentation_result.masks[segmentation_result.active_mask_index],
            score=segmentation_result.scores[segmentation_result.active_mask_index],
            source_mask_index=segmentation_result.active_mask_index,
            source_mask_count=len(segmentation_result.masks),
        )


    def add_to_list(self, list: QListWidget):
        item = QListWidgetItem(self.generate_name())

        # Link the widget item to  this selection list entry
        item.setData(Qt.ItemDataRole.UserRole, self)

        list.addItem(item)


    def generate_name(self) -> str:
        return f"Mask #{self.id:02d}: {self.source_mask_index + 1}/{self.source_mask_count} (score: {self.score:.2f})"


