from logging import getLogger

import numpy as np
from PyQt6.QtCore import QPoint, QSettings, QSize, Qt
from PyQt6.QtGui import QCloseEvent, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from model.zoom_model import ZoomModel
from services.ddcolor_colouriser import DDColorColouriser
from ui.colourisation_panel import ColourisationPanel
from ui.zoom_control_widget import ZoomControlWidget

logger = getLogger("Chromatify")


class DDColorPanel(ColourisationPanel):

    def __init__(
        self,
        parent,
        settings: QSettings,
        pixmap: QPixmap,
        ddcolor_colouriser: DDColorColouriser,
        image_path: str,
        selection: np.ndarray | None = None,
    ):
        super().__init__(parent, pixmap, selection)
        self.parent = parent
        self.settings = settings
        self.image_path = image_path
        self.ddcolor_colouriser = ddcolor_colouriser

        self.setWindowTitle("DDColor")

        window_size = self.settings.value("ddcolor_size", QSize(900, 600))
        position = self.settings.value("ddcolor_position", QPoint(200, 200))
        self.resize(window_size)
        self.move(position)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(self.image_view, stretch=1)

        controls = QVBoxLayout()
        controls.setSpacing(8)

        controls_widget = QWidget()
        controls_widget.setFixedWidth(260)
        controls_widget.setLayout(controls)

        # Set up zoom model and widget
        self.zoom_model = ZoomModel()
        self.zoom_control_widget = ZoomControlWidget(self.zoom_model)
        self.zoom_control_widget.set_enabled(True)
        controls.addWidget(self.zoom_control_widget)
        self._image_view.set_zoom_model(self.zoom_model)
        self.zoom_model.reset()

        model_layout = QHBoxLayout()
        model_layout.addWidget(QLabel("Model"))
        self.model_dropdown = QComboBox()
        self.model_dropdown.addItems(["modelscope", "artistic"])
        model_layout.addWidget(self.model_dropdown, stretch=1)
        controls.addLayout(model_layout)

        self.colourise_button = QPushButton("Colourise")
        self.save_button = QPushButton("Save")
        self.cancel_button = QPushButton("Cancel")
        controls.addWidget(self.colourise_button)
        controls.addWidget(self.save_button)
        controls.addWidget(self.cancel_button)

        if self.context_calculator is not None and self.context_calculator.can_expand:
            self.context_slider_label = QLabel(f"Additional context: {self.current_context_percent}%")
            controls.addWidget(self.context_slider_label)

            # Set up context slider
            self.context_slider = QSlider(Qt.Orientation.Horizontal)
            self.context_slider.setMinimum(0)
            self.context_slider.setMaximum(self.context_calculator.max_context_increase())
            self.context_slider.setValue(self.current_context_percent)
            self.context_slider.setTickInterval(5)
            self.context_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
            self.context_slider.valueChanged.connect(self._on_context_slider_changed)
            controls.addWidget(self.context_slider)

        self.save_button.setEnabled(False)
        self.colourise_button.clicked.connect(self._on_colourise_image)
        self.save_button.clicked.connect(self._on_save_new_layer)
        self.cancel_button.clicked.connect(self.close)

        controls.addWidget(self.adjustment_controls_widget)
        controls.addStretch()

        layout.addWidget(controls_widget)


    def closeEvent(self, event: QCloseEvent) -> None:
        self.settings.setValue("ddcolor_size", self.size())
        self.settings.setValue("ddcolor_position", self.pos())
        super().closeEvent(event)

    def _on_save_new_layer(self) -> None:
        self.ddcolor_colouriser.image_count += 1
        if self.context_calculator is not None:
            layer_name = f"DDColor #{self.ddcolor_colouriser.image_count:02d} - Mask"
        else:
            layer_name = f"DDColor #{self.ddcolor_colouriser.image_count:02d}"
        super()._save_new_layer(layer_name)

    def _on_context_slider_changed(self, value: int) -> None:
        if value == self.last_context_percent:
            return
        self.last_context_percent = value
        self.save_button.setEnabled(False)
        self.adjustment_controls_widget.set_enabled(False)
        super()._on_context_slider_changed(value)
        self.context_slider_label.setText(f"Additional context: {self.current_context_percent}%")

    def _on_colourise_image(self) -> None:
        if self.get_pixmap() is None:
            return

        self.colourise_button.setEnabled(False)

        # if Shift is held, do not scale the image
        scale_image = (Qt.KeyboardModifier.ShiftModifier not in QApplication.keyboardModifiers())
        logger.debug(f"Scale image: {scale_image}")

        # if Control is held, use white background
        background = Qt.GlobalColor.black
        if Qt.KeyboardModifier.ControlModifier in QApplication.keyboardModifiers():
            background = Qt.GlobalColor.white
        logger.debug(f"Background colour: {background}")

        logger.info("Calling DDColor Colouriser service to colourise image")

        try:
            result = self.ddcolor_colouriser.colourise(self.get_pixmap(), self.model_dropdown.currentText(), scale_image, background)
        except Exception as e:
            logger.error(f"Failed to colourise image: {e}")
            QMessageBox.warning(self, "Failed to colourise image", str(e))
            self.colourise_button.setEnabled(True)
            return

        self.colourise_button.setEnabled(True)

        if result:
            self.set_colourised_pixmap(result)
            self.image_view.set_pixmap(self.get_colourised_pixmap())
            self.save_button.setEnabled(True)
            self.adjustment_controls_widget.set_enabled(True)
        else:
            QMessageBox.warning(self, "Colourisation Failed", "Failed to colourise image.")

