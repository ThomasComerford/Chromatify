from logging import getLogger

import numpy as np
from PyQt6.QtCore import QPoint, QSettings, QSize, Qt, QThread, QTimer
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
from services.status_server import job_status_store
from ui.colourisation_panel import ColourisationPanel
from ui.zoom_control_widget import ZoomControlWidget
from workers.colourise_worker import ColouriseWorker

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

        # Enable busy overlay
        self.busy_overlay.set_busy(True, "Colourising image…")

        # Reset job state
        self.reset_job_state()

        # Set up colourise worker and thread
        self._colourise_thread = QThread()
        self._colourise_worker = ColouriseWorker(
            self.deoldify_colouriser,
            self.get_pixmap(),
            model_name=self.model_dropdown.currentText().lower(),
            render_factor=self.render_factor,
            post_process=post_process)

        # Move worker to thread
        self._colourise_worker.moveToThread(self._colourise_thread)

        # Connect worker signals to slots
        self._colourise_thread.started.connect(self._colourise_worker.run)
        self._colourise_thread.finished.connect(self._colourise_thread.deleteLater)
        self._colourise_thread.finished.connect(self._on_colourise_thread_finished)

        self._colourise_worker.colourise_done.connect(self._on_colourise_done)
        self._colourise_worker.finished.connect(self._colourise_thread.quit)
        self._colourise_worker.finished.connect(self._colourise_worker.deleteLater)

        self._colourise_worker.failed.connect(self._on_colourise_failed)
        self._colourise_worker.failed.connect(self._colourise_thread.quit)
        self._colourise_worker.failed.connect(self._colourise_worker.deleteLater)

        # Create timer to poll job status
        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._on_poll_job_status)
        self._status_timer.start(200)

        # Start the colourise thread
        self._colourise_thread.start()

    def _on_preview_image(self) -> None:
        self._on_colourise_image(post_process=False)

    def _on_poll_job_status(self):
        state = job_status_store.get()
        if state.message:
            self.busy_overlay.set_busy(True, state.message)

    def _on_colourise_done(self, result):
        self._status_timer.stop()
        self.busy_overlay.set_busy(False)
        self.colourise_button.setEnabled(True)
        if result is not None:
            self.set_colourised_pixmap(result)
            self.image_view.set_pixmap(self.get_colourised_pixmap())
            self.save_button.setEnabled(True)
            self.adjustment_controls_widget.set_enabled(True)
        else:
            logger.error("Failed to colourise image")
            QMessageBox.warning(self, "Colourisation Failed", "Failed to colourise image.")

    def _on_colourise_thread_finished(self):
        self._colourise_thread = None
        self._colourise_worker = None
        self._status_timer.stop()
        self.busy_overlay.set_busy(False)
        self.colourise_button.setEnabled(True)

    def _on_colourise_failed(self, message: str):
        self._status_timer.stop()
        self.busy_overlay.set_busy(False)
        self.colourise_button.setEnabled(True)
        logger.error(f"Failed to colourise image: {message}")
        QMessageBox.warning(self, "Failed to colourise image", message)
