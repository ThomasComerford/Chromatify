from PyQt6.QtCore import QPointF, pyqtSignal

from services.segmentation import Sam2Segmenter
from services.segmentation import sort_segmentation_results_by_score

from model.segmentation import Sam2SegmentationResult
from workers.background_worker import BackgroundWorker

import numpy as np
import logging

logger = logging.getLogger(__name__)


class SegmentationWorker(BackgroundWorker):
    segmentation_done = pyqtSignal(object)

    def __init__(self, 
        segmenter: Sam2Segmenter,
        image_rgb: np.ndarray,
        click_position: QPointF,
        left_button_pressed: bool
    ):
        super().__init__()
        self.segmenter = segmenter
        self.image_rgb = image_rgb
        self.click_position = click_position
        self.left_button_pressed = left_button_pressed

    def perform_segmentation(self):
        try:
            self.segmenter.set_image(self.image_rgb)
            point_label = 1 if self.left_button_pressed else 0
            masks, scores, logits = self.segmenter.predict_from_points([[self.click_position.x(), self.click_position.y()]], [point_label])

            #masks, scores, logits = sort_segmentation_results_by_score(masks, scores, logits)
            highest_scoring_mask_index = int(np.argmax(scores))

            logger.debug(f"Segmentation result: scores={scores}")
            logger.debug(f"Segmentation result: masks size={masks.shape}")
            segmentation_result = Sam2SegmentationResult(
                click_position=self.click_position,
                masks=masks,
                scores=scores,
                logits=logits,
                active_mask_index=highest_scoring_mask_index
            )

            self.segmentation_done.emit(segmentation_result)

        except Exception as e:
            self.failed.emit(str(e))
        finally:
            # Always allow the thread to quit so the UI will unblock
            self.finished.emit()

