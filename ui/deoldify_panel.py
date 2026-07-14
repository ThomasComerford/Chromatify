from PyQt6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QComboBox, QLabel, QSlider, QMessageBox
from PyQt6.QtGui import QPixmap, QCloseEvent
from PyQt6.QtCore import QSettings, pyqtSignal, QPoint, QSize
from PyQt6.QtCore import Qt



from ui.image_graphics_view import ImageGraphicsView
from services.deoldify_colouriser import DeOldifyColouriser
from ui.colourisation_panel import ColourisationPanel

from logging import getLogger
logger = getLogger("Chromatify")




class DeoldifyPanel(ColourisationPanel):
    colourise_requested = pyqtSignal()
    save_requested = pyqtSignal()
    fit_image_requested = pyqtSignal(bool)


    def __init__(
        self, 
        settings: QSettings,
        pixmap: QPixmap,
        deoldify_colouriser: DeOldifyColouriser,
        image_path: str,
        render_factor: int = 35,
        parent=None,
    ):
        super().__init__(parent)
        self.settings = settings
        self.image_path = image_path
        self.parent = parent
        self.deoldify_colouriser = deoldify_colouriser

        self.last_result_pixmap = None
        self.original_pixmap = pixmap

        self.render_factor = render_factor

        self.setWindowTitle("DeOldify")

        window_size = self.settings.value("deoldify_size", QSize(800, 600))
        position = self.settings.value("deoldify_position", QPoint(100, 100))
        self.resize(window_size)
        self.move(position)

        main_widget = QWidget()
        self.setCentralWidget(main_widget)

        layout = QHBoxLayout(main_widget)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        self.image_view = ImageGraphicsView()
        self.image_view.set_pixmap(self.original_pixmap)
        self.image_view.fit_image()
        layout.addWidget(self.image_view, stretch=1)



        controls_layout = QVBoxLayout()
        controls_layout.setSpacing(8)


        # Need a widget here to control the width
        controls_widget = QWidget()
        controls_widget.setFixedWidth(200)
        controls_widget.setLayout(controls_layout)


        #self.preview_result_checkbox = QCheckBox("Fit image")
        #self.preview_result_checkbox.toggled.connect(self.fit_image.emit)
        #controls.addWidget(self.fit_image_checkbox)


        controls_layout.addWidget(QLabel("Model"))
        self.model_dropdown = QComboBox()
        self.model_dropdown.addItems(["Stable", "Artistic"])
        controls_layout.addWidget(self.model_dropdown)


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
        super().save_new_layer(f"DeOldify #{self.deoldify_colouriser.image_count:02d}", self.last_result_pixmap)


    def _on_render_factor_changed(self, value: int) -> None:
        self.render_factor = value
        self.render_factor_label.setText(f"Render Factor: {self.render_factor}")


    def _on_colourise_image(self, post_process: bool = True) -> None:

        if self.original_pixmap is None:
            return

        self.colourise_button.setEnabled(False)

        logger.info(f"Calling DeOldify Colouriser service to colourise image with render factor {self.render_factor} and post process {post_process}")


        try:
            result = self.deoldify_colouriser.colourise(
                self.original_pixmap, 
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
            self.image_view.set_pixmap(result)
            self.image_view.fit_image()
            self.save_button.setEnabled(True)
            self.last_result_pixmap = result
        else:
            logger.error("Failed to colourise image")


    def _on_preview_image(self) -> None:
        self._on_colourise_image(post_process=False)
