from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QPixmap

from services.colouriser import Colouriser
from workers.background_worker import BackgroundWorker


class ColouriseWorker(BackgroundWorker):
    """
    Worker for colourising an image
    """
    colourise_done = pyqtSignal(object)

    def __init__(self, colouriser: Colouriser, pixmap: QPixmap, **kwargs):
        super().__init__()
        self.colouriser = colouriser
        self.pixmap = pixmap
        self.kwargs = kwargs

    def run(self):
        try:
            result = self.colouriser.colourise(self.pixmap, **self.kwargs)
            self.colourise_done.emit(result)
        except Exception as e:
            self.failed.emit(str(e))
        finally:
            self.finished.emit()

