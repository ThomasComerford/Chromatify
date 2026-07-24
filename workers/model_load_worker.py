from PyQt6.QtCore import pyqtSignal

from services.segmentation import Sam2Segmenter, get_model_cfg_for_checkpoint
from workers.background_worker import BackgroundWorker


class ModelLoadWorker(BackgroundWorker):
    """
    Worker to load the model for the segmentation
    """
    model_loaded = pyqtSignal(object)

    def __init__(self, checkpoint: str, device: str = "cuda"):
        super().__init__()
        self.checkpoint = checkpoint
        self.device = device

    def load_model(self):
        try:
            model_cfg = get_model_cfg_for_checkpoint(self.checkpoint)
            segmenter = Sam2Segmenter(
                model_cfg,
                self.checkpoint,
                device=self.device,
            )
            self.model_loaded.emit(segmenter)
        except Exception as e:
            self.failed.emit(str(e))
        finally:
            # Always allow the thread to quit so the UI will unblock
            self.finished.emit()

        



