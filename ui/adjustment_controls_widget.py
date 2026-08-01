from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from services.image_utils import icon_to_label
from ui.resettable_slider import ResettableSlider

DEFAULT_TINT_VALUE = 0
DEFAULT_SATURATION_VALUE = 100
DEFAULT_CONTRAST_VALUE = 0

class AdjustmentControlsWidget(QWidget):
    """
    Widget for adjusting the colour temperature, saturation, and contrast of an image
    """
    tint_changed = pyqtSignal(int)
    saturation_changed = pyqtSignal(int)
    contrast_changed = pyqtSignal(int)
    adjustment_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        adjustments_group = QGroupBox("Adjustments")

        # Colour temperature
        self.tint_icon = icon_to_label(QIcon("assets/icons/tint.png"))
        self.tint_icon.setToolTip("Colour temperature")
        self.tint_icon.setEnabled(False)
        self.tint_slider = ResettableSlider(default_value=0, orientation=Qt.Orientation.Horizontal)
        self.tint_slider.setRange(-30, 30)
        self.tint_slider.setValue(0)
        self.tint_slider.setToolTip("Colour temperature")
        self.tint_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.tint_slider.setTickInterval(5)
        self.tint_slider.setEnabled(False)
        self.tint_slider.valueChanged.connect(self._on_tint_changed)
        self.tint_value_label = QLabel("0")
        self.tint_value_label.setEnabled(False)
        self.tint_value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tint_value_label.setFixedWidth(28)

        # Saturation
        self.saturation_icon = icon_to_label(QIcon("assets/icons/saturation.png"))
        self.saturation_icon.setToolTip("Saturation")
        self.saturation_icon.setEnabled(False)
        self.saturation_slider = ResettableSlider(default_value=100, orientation=Qt.Orientation.Horizontal)
        self.saturation_slider.setRange(0, 200)
        self.saturation_slider.setValue(100)
        self.saturation_slider.setToolTip("Saturation")
        self.saturation_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.saturation_slider.setTickInterval(25)
        self.saturation_slider.setEnabled(False)
        self.saturation_slider.valueChanged.connect(self._on_saturation_changed)
        self.saturation_value_label = QLabel("100")
        self.saturation_value_label.setEnabled(False)
        self.saturation_value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.saturation_value_label.setFixedWidth(28)

        # Contrast
        self.contrast_icon = icon_to_label(QIcon("assets/icons/contrast.png"))
        self.contrast_icon.setToolTip("Contrast")
        self.contrast_icon.setEnabled(False)
        self.contrast_slider = ResettableSlider(default_value=0, orientation=Qt.Orientation.Horizontal)
        self.contrast_slider.setRange(-50, 50)
        self.contrast_slider.setValue(0)
        self.contrast_slider.setToolTip("Contrast")
        self.contrast_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.contrast_slider.setTickInterval(25)
        self.contrast_slider.setEnabled(False)
        self.contrast_slider.valueChanged.connect(self._on_contrast_changed)
        self.contrast_value_label = QLabel("0")
        self.contrast_value_label.setEnabled(False)
        self.contrast_value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.contrast_value_label.setFixedWidth(28)
        
        adjustments_group.setLayout(QVBoxLayout())
        
        tint_layout = QHBoxLayout()
        tint_layout.addWidget(self.tint_icon)
        tint_layout.addWidget(self.tint_slider, stretch=1)
        tint_layout.addWidget(self.tint_value_label)
        saturation_layout = QHBoxLayout()
        saturation_layout.addWidget(self.saturation_icon)
        saturation_layout.addWidget(self.saturation_slider, stretch=1)
        saturation_layout.addWidget(self.saturation_value_label)
        contrast_layout = QHBoxLayout()
        contrast_layout.addWidget(self.contrast_icon)
        contrast_layout.addWidget(self.contrast_slider, stretch=1)
        contrast_layout.addWidget(self.contrast_value_label)
        adjustments_group.layout().addLayout(tint_layout)
        adjustments_group.layout().addLayout(saturation_layout)
        adjustments_group.layout().addLayout(contrast_layout)
        layout.addWidget(adjustments_group)


    def _on_tint_changed(self, value: int) -> None:
        self.tint_value_label.setText(str(value))
        self.tint_changed.emit(value)
        self.adjustment_changed.emit()

    def _on_saturation_changed(self, value: int) -> None:
        self.saturation_value_label.setText(str(value))
        self.saturation_changed.emit(value)
        self.adjustment_changed.emit()

    def _on_contrast_changed(self, value: int) -> None:
        self.contrast_value_label.setText(str(value))
        self.contrast_changed.emit(value)
        self.adjustment_changed.emit()

    def get_adjustment_values(self) -> dict:
        return {
            "tint": self.tint_slider.value(),
            "saturation": self.saturation_slider.value(),
            "contrast": self.contrast_slider.value(),
        }

    def set_enabled(self, enabled: bool) -> None:
        self.tint_icon.setEnabled(enabled)
        self.tint_slider.setEnabled(enabled)
        self.tint_value_label.setEnabled(enabled)
        self.saturation_icon.setEnabled(enabled)
        self.saturation_slider.setEnabled(enabled)
        self.saturation_value_label.setEnabled(enabled)
        self.contrast_icon.setEnabled(enabled)
        self.contrast_slider.setEnabled(enabled)
        self.contrast_value_label.setEnabled(enabled)

