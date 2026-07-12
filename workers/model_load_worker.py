from PyQt6.QtCore import QObject, pyqtSignal
import time


class ModelLoadWorker(QObject):
    model_loaded = pyqtSignal(object)
    finished = pyqtSignal()
    failed = pyqtSignal(str)


    def __init__(self, model_path: str):
        super().__init__()
        self.model_path = model_path

    def load_model(self):
        try:
            segmenter = None
            for i in range(5):
                time.sleep(1)
                print(f"Loading model... {i}")
            self.model_loaded.emit(segmenter)
        except Exception as e:
            self.failed.emit(str(e))
            return
        
        self.finished.emit()


