from PyQt6.QtWidgets import QSlider
from PyQt6.QtCore import Qt

class ResettableSlider(QSlider):
    """
    Want to be able to reset a slider by double clicking on it
    """
    def __init__(self, default_value=0, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.default_value = default_value

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setValue(self.default_value)
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)
