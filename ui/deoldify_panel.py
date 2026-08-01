from logging import getLogger

import numpy as np
from PyQt6.QtCore import QPoint, QSettings, QSize, Qt
from PyQt6.QtGui import QCloseEvent, QPixmap
from PyQt6.QtWidgets import (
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
from services.deoldify_colouriser import DeOldifyColouriser
from ui.colourisation_panel import ColourisationPanel
from ui.zoom_control_widget import ZoomControlWidget

logger = getLogger("Chromatify")



class DeoldifyPanel(ColourisationPanel):

    def __init__(
        self, 
        parent,
        settings: QSettings,
        pixmap: QPixmap,
        deoldify_colouriser: DeOldifyColouriser,
        image_path: str,
        render_factor: int = 35,
        selection: np.ndarray | None = None,
    ):
        super().__init__(parent, pixmap, selection)
        self.parent = parent
        self.settings = settings
        self.image_path = image_path
        self.deoldify_colouriser = deoldify_colouriser

        self.render_factor = render_factor

        self.setWindowTitle("DeOldify")

        window_size = self.settings.value("deoldify_size", QSize(800, 600))
        position = self.settings.value("deoldify_position", QPoint(100, 100))
        self.resize(window_size)
        self.move(position)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(self.image_view, stretch=1)

        controls_layout = QVBoxLayout()
        controls_layout.setSpacing(8)

        # Need a widget here to control the width
        controls_widget = QWidget()
        controls_widget.setFixedWidth(260)
        controls_widget.setLayout(controls_layout)


        # Set up zoom model and widget
        self.zoom_model = ZoomModel()
        self.zoom_control_widget = ZoomControlWidget(self.zoom_model)
        self.zoom_control_widget.set_enabled(True)
        controls_layout.addWidget(self.zoom_control_widget)
        self._image_view.set_zoom_model(self.zoom_model)
        self.zoom_model.reset()

        model_layout = QHBoxLayout()
        model_layout.addWidget(QLabel("Model"))
        self.model_dropdown = QComboBox()
        self.model_dropdown.addItems(["Stable", "Artistic"])
        model_layout.addWidget(self.model_dropdown, stretch=1)
        controls_layout.addLayout(model_layout)

        self.render_factor_label = QLabel(f"Render Factor: {self.render_factor}")
        controls_layout.addWidget(self.render_factor_label)

        # Set up render factor slider
        self.render_factor_slider = QSlider(Qt.Orientation.Horizontal)
        self.render_factor_slider.setMinimum(5)
        self.render_factor_slider.setMaximum(40)
        self.render_factor_slider.setValue(self.render_factor)
        self.render_factor_slider.setTickInterval(5)
        self.render_factor_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.render_factor_slider.valueChanged.connect(self._on_render_factor_changed)
        controls_layout.addWidget(self.render_factor_slider)

        # Add buttons
        self.colourise_button = QPushButton("Colourise")
        self.colourise_button.clicked.connect(lambda: self._on_colourise_image(post_process=True))
        self.preview_button = QPushButton("Preview")
        self.preview_button.clicked.connect(self._on_preview_image)
        self.save_button = QPushButton("Save")
        self.cancel_button = QPushButton("Cancel")
        controls_layout.addWidget(self.colourise_button)
        controls_layout.addWidget(self.preview_button)
        controls_layout.addWidget(self.save_button)
        controls_layout.addWidget(self.cancel_button)


        if self.context_calculator is not None and self.context_calculator.can_expand:
            self.context_slider_label = QLabel(f"Additional context: {self.current_context_percent}%")
            controls_layout.addWidget(self.context_slider_label)

            # Set up context slider
            self.context_slider = QSlider(Qt.Orientation.Horizontal)
            self.context_slider.setMinimum(0)
            self.context_slider.setMaximum(self.context_calculator.max_context_increase())
            self.context_slider.setValue(self.current_context_percent)
            self.context_slider.setTickInterval(5)
            self.context_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
            self.context_slider.valueChanged.connect(self._on_context_slider_changed)
            controls_layout.addWidget(self.context_slider)

        controls_layout.addWidget(self.adjustment_controls_widget)
        controls_layout.addStretch()
        layout.addWidget(controls_widget)

        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self._on_save_new_layer)
        self.cancel_button.clicked.connect(self.close)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.settings.setValue("deoldify_size", self.size())
        self.settings.setValue("deoldify_position", self.pos())
        self.settings.setValue("deoldify_render_factor", self.render_factor)
        super().closeEvent(event)

    def _on_save_new_layer(self) -> None:
        self.deoldify_colouriser.image_count += 1
        if self.context_calculator is not None:
            layer_name = f"DeOldify #{self.deoldify_colouriser.image_count:02d} - Mask"
        else:
            layer_name = f"DeOldify #{self.deoldify_colouriser.image_count:02d}"
        super()._save_new_layer(layer_name)

    def _on_render_factor_changed(self, value: int) -> None:
        self.render_factor = value
        self.render_factor_label.setText(f"Render Factor: {self.render_factor}")

    def _on_context_slider_changed(self, value: int) -> None:
        if value == self.last_context_percent:
            return
        self.last_context_percent = value
        self.save_button.setEnabled(False)
        self.adjustment_controls_widget.set_enabled(False)
        super()._on_context_slider_changed(value)
        self.context_slider_label.setText(f"Additional context: {self.current_context_percent}%")

    def _on_colourise_image(self, post_process: bool = True) -> None:
        if self.get_pixmap() is None:
            return

        self.colourise_button.setEnabled(False)

        logger.info(f"Calling DeOldify Colouriser service to colourise image with render factor {self.render_factor} and post process {post_process}")

        try:
            result = self.deoldify_colouriser.colourise(
                self.get_pixmap(), 
                self.model_dropdown.currentText().lower(), 
                render_factor=self.render_factor, 
                post_process=post_process)
        except Exception as e:
            logger.error(f"Failed to colourise image: {e}")
            QMessageBox.warning(self, "Failed to colourise image", str(e))
            self.colourise_button.setEnabled(True)
            return

        self.colourise_button.setEnabled(True)

        if result is not None:
            self.set_colourised_pixmap(result)
            self.image_view.set_pixmap(self.get_colourised_pixmap())
            self.save_button.setEnabled(True)
            self.adjustment_controls_widget.set_enabled(True)
        else:
            logger.error("Failed to colourise image")

    def _on_preview_image(self) -> None:
        self._on_colourise_image(post_process=False)
