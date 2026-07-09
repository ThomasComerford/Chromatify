import os
import sys
import logging

from PyQt6.QtWidgets import QApplication, QMainWindow
from PyQt6.QtCore import QSettings, QStandardPaths, QSize, QPoint

from ui.image_editor import ImageEditor

import qdarktheme


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s : %(message)s",
    filename="Chromatify.log",
)
logger = logging.getLogger("Chromatify")



class Chromatify(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Chromatify")

        # Load settings
        config_location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
        os.makedirs(config_location, exist_ok=True)
        settings_filename = os.path.join(config_location, "settings.ini")
        self.settings = QSettings(settings_filename, QSettings.Format.IniFormat)


        # Load window geometry and position
        geometry = self.settings.value("geometry", QSize(800, 600))
        position = self.settings.value("position", QPoint(100, 100))
        self.resize(geometry)
        self.move(position)


        self.original_image_path = None
        self.image_layers = []





        self.image_editor = ImageEditor()
        self.setCentralWidget(self.image_editor)



    def closeEvent(self, event):
        logger.debug("Closing application, saving settings")

        # Save window geometry and position
        self.settings.setValue("geometry", self.size())
        self.settings.setValue("position", self.pos())
        super().closeEvent(event)




if __name__ == "__main__":
    QApplication.setOrganizationName("Chromatify")
    QApplication.setApplicationName("Chromatify")

    app = QApplication(sys.argv)

    # Use dark theme
    qdarktheme.setup_theme()

    # Create and show main window
    window = Chromatify()
    window.show()

    sys.exit(app.exec())

