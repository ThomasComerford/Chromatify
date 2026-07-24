import logging

import numpy as np
from PyQt6.QtCore import QPointF, pyqtSignal

from model.segmentation import Sam2SegmentationResult
from services.image_utils import np_array_from_qpointf_list
from services.segmentation import Sam2Segmenter, sort_segmentation_results_by_score
from workers.background_worker import BackgroundWorker

logger = logging.getLogger(__name__)


class SegmentationWorker(BackgroundWorker):
    """
    Worker to perform the segmentation
    """
    segmentation_done = pyqtSignal(object)

    def __init__(self, 
        segmenter: Sam2Segmenter,
        image_rgb: np.ndarray,
        click_positions: list[QPointF],
        click_labels: list[int],
        previous_logits: np.ndarray | None = None
    ):
        super().__init__()
        self.segmenter = segmenter
        self.image_rgb = image_rgb
        self.click_positions = click_positions
        self.click_labels = click_labels
        self.previous_logits = previous_logits

    def perform_segmentation(self):
        try:
            self.segmenter.set_image(self.image_rgb)
            point_coords = np_array_from_qpointf_list(self.click_positions)
            masks, scores, logits = self.segmenter.predict_from_points(point_coords, self.click_labels, self.previous_logits)

            masks, scores, logits = sort_segmentation_results_by_score(masks, scores, logits)

            logger.debug(f"Segmentation result: scores={scores}")
            logger.debug(f"Segmentation result: masks size={masks.shape}")
            segmentation_result = Sam2SegmentationResult(
                masks=masks,
                scores=scores,
                logits=logits,
                click_positions=self.click_positions,
                click_labels=self.click_labels,
                active_mask_index=0
            )

            self.segmentation_done.emit(segmentation_result)

        except Exception as e:
            self.failed.emit(str(e))
        finally:
            # Always allow the thread to quit so the UI will unblock
            self.finished.emit()

