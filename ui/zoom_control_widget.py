from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSlider, QWidget

from model.zoom_model import ZoomModel


class ZoomControlWidget(QWidget):
    """
    Label and slider to control the zoom level of the image
    """
    def __init__(self, model: ZoomModel):
        super().__init__()
        self.model = model

        # Create the label
        self.zoom_label = QLabel("—")
        self.zoom_label.setMinimumWidth(56)
        self.zoom_label.setEnabled(False)
        self.zoom_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter
        )

        # Create the slider
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setSingleStep(1)
        self.zoom_slider.setPageStep(1)
        self.zoom_slider.setEnabled(False)
        self.zoom_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.zoom_slider.setTickInterval(1)
        self.zoom_slider.setRange(0, 2)
        self.zoom_slider.valueChanged.connect(model.set_index)

        # Create a horizontal layout
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.zoom_label)
        layout.addWidget(self.zoom_slider, stretch=1)

        # Connect the stateChanged signal to the _sync_from_model method
        model.stateChanged.connect(self._sync_from_model)

    def _sync_from_model(self) -> None:
        count = self.model.stop_count
        if not count:
            self.zoom_label.setText("—")
            return

        self.zoom_label.setText(self.model.magnification_text())
        with QSignalBlocker(self.zoom_slider):
            self.zoom_slider.setRange(0, count - 1)
            self.zoom_slider.setValue(self.model.index)

    def set_enabled(self, enabled: bool) -> None:
        self.zoom_slider.setEnabled(enabled)
        self.zoom_label.setEnabled(enabled)
