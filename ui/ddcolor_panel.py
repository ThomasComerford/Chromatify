import os

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QPushButton, QLabel, QMessageBox
from PyQt6.QtCore import QSettings, QSize, QPoint
from PyQt6.QtGui import QPixmap, QCloseEvent
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from ui.image_graphics_view import ImageGraphicsView
from ui.colourisation_panel import ColourisationPanel

from services.ddcolor_colouriser import DDColorColouriser


from logging import getLogger
logger = getLogger("Chromatify")


class DDColorPanel(ColourisationPanel):
    colourise_requested = pyqtSignal()
    save_requested = pyqtSignal()


    def __init__(
        self,
        settings: QSettings,
        pixmap: QPixmap,
        ddcolor_colouriser: DDColorColouriser,
        image_path: str,
        parent=None,
    ):
        super().__init__(parent)
        self.settings = settings
        self.image_path = image_path
        self.parent = parent
        self.ddcolor_colouriser = ddcolor_colouriser

        self.last_result_pixmap = None
        self.original_pixmap = pixmap

        self.setWindowTitle("DDColor")

        window_size = self.settings.value("ddcolor_size", QSize(900, 600))
        position = self.settings.value("ddcolor_position", QPoint(200, 200))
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

        controls = QVBoxLayout()
        controls.setSpacing(8)

        controls_widget = QWidget()
        controls_widget.setFixedWidth(200)
        controls_widget.setLayout(controls)

        controls.addWidget(QLabel("Model"))
        self.model_dropdown = QComboBox()
        self.model_dropdown.addItems(["modelscope", "artistic"])
        controls.addWidget(self.model_dropdown)

        self.colourise_button = QPushButton("Colourise")
        self.save_button = QPushButton("Save")
        self.cancel_button = QPushButton("Cancel")
        controls.addWidget(self.colourise_button)
        controls.addWidget(self.save_button)
        controls.addWidget(self.cancel_button)
        controls.addStretch()

        self.save_button.setEnabled(False)
        self.colourise_button.clicked.connect(self.colourise_image)
        self.save_button.clicked.connect(self.save_new_layer)
        self.cancel_button.clicked.connect(self.close)

        layout.addWidget(controls_widget)



    def closeEvent(self, event: QCloseEvent) -> None:
        self.settings.setValue("ddcolor_size", self.size())
        self.settings.setValue("ddcolor_position", self.pos())
        super().closeEvent(event)


    def save_new_layer(self) -> None:
        self.ddcolor_colouriser.image_count += 1
        super().save_new_layer(f"DDColor #{self.ddcolor_colouriser.image_count:02d}", self.last_result_pixmap)


    def colourise_image(self) -> None:

        if self.original_pixmap is None:
            return

        self.colourise_button.setEnabled(False)

        # if Shift is held, do not scale the image
        scale_image = not (Qt.KeyboardModifier.ShiftModifier in QApplication.keyboardModifiers())
        logger.debug(f"Scale image: {scale_image}")

        # if Control is held, use white background
        background = Qt.GlobalColor.black
        if Qt.KeyboardModifier.ControlModifier in QApplication.keyboardModifiers():
            background = Qt.GlobalColor.white
        logger.debug(f"Background colour: {background}")

        logger.info(f"Calling DDColor Colouriser service to colourise image")


        try:
            result = self.ddcolor_colouriser.colourise(self.original_pixmap, self.model_dropdown.currentText(), scale_image, background)
        except Exception as e:
            logger.error(f"Failed to colourise image: {e}")
            QMessageBox.warning(self, "Failed to colourise image", str(e))
            self.colourise_button.setEnabled(True)
            return

        self.colourise_button.setEnabled(True)

        if result:
            self.image_view.set_pixmap(result)
            self.image_view.fit_image()
            self.save_button.setEnabled(True)
            self.last_result_pixmap = result
        else:
            QMessageBox.warning(self, "Colourisation Failed", "Failed to colourise image.")



