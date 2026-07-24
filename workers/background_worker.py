from PyQt6.QtCore import QObject, pyqtSignal


class BackgroundWorker(QObject):
    """
    Base class for background workers
    """
    finished = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self):
        super().__init__()

