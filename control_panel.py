from PyQt6.QtWidgets import QWidget
from PyQt6.QtWidgets import QVBoxLayout
from PyQt6.QtWidgets import QHBoxLayout
from PyQt6.QtWidgets import QPushButton
from PyQt6.QtCore import pyqtSignal

from ui.image_graphics_view import ImageGraphicsView


class ControlPanel(QWidget):
    open_requested = pyqtSignal()
    save_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setMinimumWidth(200)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        self.thumbnail_view = ImageGraphicsView()


        layout.addWidget(self.thumbnail_view)

        button_row = QHBoxLayout()
        button_row.setSpacing(8)

        self.open_button = QPushButton("Open")
        self.open_button.clicked.connect(self.open_requested.emit)
        button_row.addWidget(self.open_button)

        self.save_button = QPushButton("Save")
        self.save_button.clicked.connect(self.save_requested.emit)
        button_row.addWidget(self.save_button)

        layout.addLayout(button_row)
