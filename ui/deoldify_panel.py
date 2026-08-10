from logging import getLogger

import numpy as np
from PyQt6.QtCore import QPoint, QSettings, QSize, Qt, QThread, QTimer
from PyQt6.QtGui import QCloseEvent, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGroupBox,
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


MIN_RENDER_FACTOR = 5
MAX_RENDER_FACTOR = 40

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

        self.batch_mode = False
        self.batch_render_factor_min = 5
        self.batch_render_factor_max = MAX_RENDER_FACTOR
        self.batch_render_factor_step = 1
        self.batch_colourised_pixmaps = {}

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
        self.render_factor_slider.setMinimum(MIN_RENDER_FACTOR)
        self.render_factor_slider.setMaximum(MAX_RENDER_FACTOR)
        self.render_factor_slider.setValue(self.render_factor)
        self.render_factor_slider.setTickInterval(5)
        self.render_factor_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.render_factor_slider.valueChanged.connect(self._on_render_factor_changed)
        controls_layout.addWidget(self.render_factor_slider)

        # Add buttons
        self.colourise_button = QPushButton("Colourise")
        self.colourise_button.clicked.connect(lambda: self._on_colourise_image(post_process=True))
        self.save_button = QPushButton("Save")
        self.cancel_button = QPushButton("Cancel")
        controls_layout.addWidget(self.colourise_button)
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

        batch_mode_group = QGroupBox("Batch Mode")
        batch_mode_layout = QVBoxLayout()

        # Set up batch mode checkbox
        self.batch_mode_checkbox = QCheckBox("Batch Mode")
        self.batch_mode_checkbox.setChecked(self.batch_mode)
        self.batch_mode_checkbox.stateChanged.connect(self._on_batch_mode_changed)
        batch_mode_layout.addWidget(self.batch_mode_checkbox)

        # Set up batch mode render factor slider
        self.batch_render_factor_min_label = QLabel(f"Min: {self.batch_render_factor_min}")
        self.batch_render_factor_min_label.setFixedWidth(40)
        self.batch_render_factor_min_slider = QSlider(Qt.Orientation.Horizontal)
        self.batch_render_factor_min_slider.setMinimum(MIN_RENDER_FACTOR)
        self.batch_render_factor_min_slider.setMaximum(MAX_RENDER_FACTOR)
        self.batch_render_factor_min_slider.setValue(5)
        self.batch_render_factor_min_slider.setTickInterval(5)
        self.batch_render_factor_min_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.batch_render_factor_min_slider.valueChanged.connect(self._on_batch_render_factor_min_changed)

        batch_render_factor_min_layout = QHBoxLayout()
        batch_render_factor_min_layout.addWidget(self.batch_render_factor_min_label)
        batch_render_factor_min_layout.addWidget(self.batch_render_factor_min_slider)
        batch_mode_layout.addLayout(batch_render_factor_min_layout)

        # Set up batch mode render factor max slider
        self.batch_render_factor_max_label = QLabel(f"Max: {self.batch_render_factor_max}")
        self.batch_render_factor_max_label.setFixedWidth(40)
        self.batch_render_factor_max_slider = QSlider(Qt.Orientation.Horizontal)
        self.batch_render_factor_max_slider.setMinimum(MIN_RENDER_FACTOR)
        self.batch_render_factor_max_slider.setMaximum(MAX_RENDER_FACTOR)
        self.batch_render_factor_max_slider.setValue(MAX_RENDER_FACTOR)
        self.batch_render_factor_max_slider.setTickInterval(5)
        self.batch_render_factor_max_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.batch_render_factor_max_slider.valueChanged.connect(self._on_batch_render_factor_max_changed)

        batch_render_factor_max_layout = QHBoxLayout()
        batch_render_factor_max_layout.addWidget(self.batch_render_factor_max_label)
        batch_render_factor_max_layout.addWidget(self.batch_render_factor_max_slider)
        batch_mode_layout.addLayout(batch_render_factor_max_layout)

        # Set up batch mode render factor step slider
        self.batch_render_factor_step_label = QLabel(f"Step: {self.batch_render_factor_step}")
        self.batch_render_factor_step_label.setFixedWidth(40)
        self.batch_render_factor_step_slider = QSlider(Qt.Orientation.Horizontal)
        self.batch_render_factor_step_slider.setMinimum(1)
        self.batch_render_factor_step_slider.setMaximum(5)
        self.batch_render_factor_step_slider.setValue(1)
        self.batch_render_factor_step_slider.setTickInterval(1)
        self.batch_render_factor_step_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.batch_render_factor_step_slider.valueChanged.connect(self._on_batch_render_factor_step_changed)

        batch_render_factor_step_layout = QHBoxLayout()
        batch_render_factor_step_layout.addWidget(self.batch_render_factor_step_label)
        batch_render_factor_step_layout.addWidget(self.batch_render_factor_step_slider)
        batch_mode_layout.addLayout(batch_render_factor_step_layout)

        batch_mode_group.setLayout(batch_mode_layout)
        controls_layout.addWidget(batch_mode_group)
        controls_layout.addWidget(self.adjustment_controls_widget)
        controls_layout.addStretch()
        layout.addWidget(controls_widget)

        self._on_batch_mode_changed(self.batch_mode)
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
        if not self.batch_mode or not self.batch_colourised_pixmaps:
            self.render_factor = value
        else:
            # Result of batch job is present
            if value not in self.batch_colourised_pixmaps:
                # find nearest render factor
                value = min(self.batch_colourised_pixmaps.keys(), key=lambda x: abs(x - value))
                self.render_factor_slider.blockSignals(True)
                self.render_factor_slider.setValue(value)
                self.render_factor_slider.blockSignals(False)
            self.render_factor = value
            self.set_colourised_pixmap(self.batch_colourised_pixmaps[self.render_factor])
            self.image_view.set_pixmap(self.get_colourised_pixmap())

        self.render_factor_label.setText(f"Render Factor: {self.render_factor}")

    def _on_context_slider_changed(self, value: int) -> None:
        if value == self.last_context_percent:
            return
        self.last_context_percent = value
        self.save_button.setEnabled(False)
        self.adjustment_controls_widget.set_enabled(False)
        super()._on_context_slider_changed(value)

        if self.batch_mode:
            # Need to discard results of batch processing and reset render factor slider
            self.batch_colourised_pixmaps = {}
            self.render_factor_slider.blockSignals(True)
            try:
                self.render_factor_slider.setMinimum(MIN_RENDER_FACTOR)
                self.render_factor_slider.setMaximum(MAX_RENDER_FACTOR)
                self.render_factor_slider.setSingleStep(1)
            finally:
                self.render_factor_slider.blockSignals(False)
            self.render_factor_label.setText(f"Render Factor: {self.render_factor}")

        self.context_slider_label.setText(f"Additional context: {self.current_context_percent}%")

    def _on_colourise_image(self, post_process: bool = True) -> None:
        if self.pixmap is None or self.pixmap.isNull():
            return

        self.colourise_button.setEnabled(False)

        # Enable busy overlay
        if not self.batch_mode:
            self.busy_overlay.set_busy(True, "Colourising image…")
            self.busy_overlay.progress.setRange(0, 0)
        else:
            self.busy_overlay.set_busy(True, "Colourising images…")
            self.busy_overlay.progress.setRange(0, 100)

        self.busy_overlay.repaint()

        # Defer the bulk of the work so that busy overlay appears immediately
        QTimer.singleShot(0, lambda: self._start_colourisation(post_process))

    def _start_colourisation(self, post_process: bool = True) -> None:

        if self.batch_mode:
            self.batch_colourised_pixmaps = {}
            render_factors = list(range(self.batch_render_factor_min, self.batch_render_factor_max + 1, self.batch_render_factor_step))
            # Need to reconfigure render factor slider for batch mode
            self.render_factor_slider.blockSignals(True)
            try:
                self.render_factor = render_factors[-1]
                self.render_factor_slider.setValue(render_factors[-1])
                self.render_factor_slider.setMinimum(render_factors[0])
                self.render_factor_slider.setMaximum(render_factors[-1])
                self.render_factor_slider.setSingleStep(self.batch_render_factor_step)
            finally:
                self.render_factor_slider.blockSignals(False)
            self.render_factor_label.setText(f"Render Factor: {self.render_factors[-1]}")
        else:
            render_factors = [self.render_factor]

        logger.info(f"Calling DeOldify Colouriser service to colourise image with render factors {render_factors} and post process {post_process}")

        # Reset job state
        self.reset_job_state()

        # Set up colourise worker and thread
        self._colourise_thread = QThread()
        self._colourise_worker = ColouriseWorker(
            self.deoldify_colouriser,
            self.get_pixmap(),
            model_name=self.model_dropdown.currentText().lower(),
            render_factors=render_factors,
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

    def _on_poll_job_status(self):
        self._job_state = job_status_store.get()
        if self._job_state.message:
            self.busy_overlay.set_busy(True, self._job_state.message)
        if self.batch_mode and self._job_state.progress is not None:
            self.busy_overlay.progress.setValue(int(self._job_state.progress))

    def _on_colourise_done(self, result):
        self._status_timer.stop()
        self.busy_overlay.set_busy(False)
        self.colourise_button.setEnabled(True)
        if result is not None:
            if self.batch_mode:
                self.batch_colourised_pixmaps = result
                self.set_colourised_pixmap(self.batch_colourised_pixmaps[self.render_factor])
            else:
                self.batch_colourised_pixmaps = {}
                self.set_colourised_pixmap(result[self.render_factor])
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

    def _on_batch_mode_changed(self, value: bool) -> None:
        self.batch_mode = self.batch_mode_checkbox.isChecked()

        if not self.batch_mode:
            self.render_factor_slider.setMinimum(MIN_RENDER_FACTOR)
            self.render_factor_slider.setMaximum(MAX_RENDER_FACTOR)
            self.render_factor_slider.setSingleStep(1)
            self.batch_colourised_pixmaps = {}
            self.image_view.set_pixmap(self.get_pixmap())
            self.set_colourised_pixmap(None)
            self.save_button.setEnabled(False)

        self.batch_render_factor_min_label.setEnabled(self.batch_mode)
        self.batch_render_factor_min_slider.setEnabled(self.batch_mode)
        self.batch_render_factor_max_label.setEnabled(self.batch_mode)
        self.batch_render_factor_max_slider.setEnabled(self.batch_mode)
        self.batch_render_factor_step_label.setEnabled(self.batch_mode)
        self.batch_render_factor_step_slider.setEnabled(self.batch_mode)

    def _on_batch_render_factor_min_changed(self, value: int) -> None:
        min_rf = value
        max_rf = max(self.batch_render_factor_max, value + self.batch_render_factor_step)
        self._apply_batch_rf_range(min_rf, max_rf)

    def _on_batch_render_factor_max_changed(self, value: int) -> None:
        max_rf = value
        min_rf = min(self.batch_render_factor_min, value - self.batch_render_factor_step)
        self._apply_batch_rf_range(min_rf, max_rf)

    def _on_batch_render_factor_step_changed(self, value: int) -> None:
        self.batch_render_factor_step = value
        min_rf = self.batch_render_factor_min
        max_rf = self.batch_render_factor_max
        if max_rf - min_rf < value:
            # Adjust min/max if necessary
            max_rf = min_rf + value
            if max_rf > MAX_RENDER_FACTOR:
                max_rf = MAX_RENDER_FACTOR
                min_rf = max_rf - value
        self._apply_batch_rf_range(min_rf, max_rf)
        self.batch_render_factor_step_label.setText(f"Step: {value}")

    def _apply_batch_rf_range(self, min_rf: int, max_rf: int) -> None:
        # Clamp min and max values
        step = self.batch_render_factor_step
        min_rf = max(MIN_RENDER_FACTOR, min(min_rf, MAX_RENDER_FACTOR - step))
        max_rf = min(MAX_RENDER_FACTOR, max(max_rf, min_rf + step))
        # Apply min and max values
        self.batch_render_factor_min = min_rf
        self.batch_render_factor_max = max_rf
        self._set_render_factor_slider_value(self.batch_render_factor_min_label, self.batch_render_factor_min_slider, min_rf)
        self._set_render_factor_slider_value(self.batch_render_factor_max_label, self.batch_render_factor_max_slider, max_rf)

    def _set_render_factor_slider_value(self, label: QLabel, slider: QSlider, value: int) -> None:
        slider.blockSignals(True)
        try:
            slider.setValue(value)
        finally:
            slider.blockSignals(False)
        label.setText(f"{label.text().split(':')[0]}: {value}")

