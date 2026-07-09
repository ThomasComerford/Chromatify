from PyQt6.QtWidgets import QWidget
from PyQt6.QtWidgets import QVBoxLayout
from PyQt6.QtWidgets import QSplitter
from PyQt6.QtCore import Qt


from ui.image_graphics_view import ImageGraphicsView


from control_panel import ControlPanel


class ImageEditor(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.main_view = ImageGraphicsView()

        self.control_panel = ControlPanel()

        # Make central splitter, and add components
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.main_view)
        self.splitter.addWidget(self.control_panel)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([700, 280])
        self.splitter.setChildrenCollapsible(False)

        # Set up layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.splitter)



