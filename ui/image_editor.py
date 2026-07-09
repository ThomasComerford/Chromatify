from PyQt6.QtWidgets import QWidget
from PyQt6.QtWidgets import QVBoxLayout
from PyQt6.QtWidgets import QSplitter
from PyQt6.QtCore import Qt


from ui.image_graphics_view import ImageGraphicsView


from control_panel import ControlPanel


class ImageEditor(QWidget):
    def __init__(self, control_panel_width: int, parent=None):
        super().__init__(parent)

        self.control_panel_width = control_panel_width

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
        self.splitter.splitterMoved.connect(self._on_splitter_moved)

        # Set up layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.splitter)


    def set_control_panel_width(self):
        total_width = self.splitter.width()

        if total_width <= 0:
            return

        width = min(self.control_panel_width, total_width - self.control_panel.minimumWidth())
        width = max(width, self.control_panel.minimumWidth())
        self.control_panel_width = width
        self.splitter.setSizes([total_width - width, width])

    def _on_splitter_moved(self, _pos: int, _index: int) -> None:
        sizes = self.splitter.sizes()
        if len(sizes) >= 2:
            self.control_panel_width = sizes[1]




