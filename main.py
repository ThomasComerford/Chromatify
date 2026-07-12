import os
import sys
import logging

from PyQt6.QtWidgets import QApplication, QMainWindow
from PyQt6.QtCore import QSettings, QStandardPaths, QSize, QPoint, QThread
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QFileDialog
from PyQt6.QtWidgets import QMessageBox

from ui.image_editor import ImageEditor
from model.image_layer import ImageLayer

from workers.model_load_worker import ModelLoadWorker

#import qdarktheme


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

        logger.setLevel(self.settings.value("log_level", logging.getLevelName(logging.INFO)))

        # Load window geometry and position
        geometry = self.settings.value("geometry", QSize(800, 600))
        position = self.settings.value("position", QPoint(100, 100))
        if isinstance(geometry, QSize):
            self.resize(geometry)
        else:
            self.resize(800, 600)

        if isinstance(position, QPoint):
            self.move(position)
        else:
            self.move(100, 100)






        self.control_panel_width = int(self.settings.value("control_panel_width", 280))




        self.original_image_path = None
        self.current_pixmap = None
        self.image_layers = []
        self.current_layer = None
        self.selection_masks = []
        self.current_selection_mask = None




        self.image_editor = ImageEditor(self.control_panel_width)
        self.setCentralWidget(self.image_editor)

        self.image_editor.control_panel.open_requested.connect(self.do_open_image)



        


        # Need to have checkpoint configured
        if not self.settings.contains("segmentation_checkpoint_path"):
            message = "No SAM 2 checkpoint configured. Please select a checkpoint to continue."
            QMessageBox.warning(self, "No SAM 2 checkpoint configured", message)
            path, _ = QFileDialog.getOpenFileName(self, "Select SAM 2 checkpoint", "", "Checkpoints (*.pt);;All Files (*)")
            if path:
                self.settings.setValue("segmentation_checkpoint_path", path)

        self.segmentation_checkpoint_path = self.settings.value("segmentation_checkpoint_path", "")
        self.segmentation_model_loading_worker = None
        self.segmentation_model_loading_thread = None
        self.segmenter = None


        # Load SAM2 segmentation model
        if self.segmentation_checkpoint_path:
            self._do_load_segmentation_model()







        logger.info(f"Chromatify started")



    def do_open_image(self):

        # Create file dialog
        last_directory = self.settings.value("last_open_directory", "")
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Image",
            last_directory,
            "Images (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp);;All Files (*)",
        )

        if not path:
            return

        # Load image as a QPixmap
        pixmap = QPixmap(path)
        if pixmap.isNull():
            logger.error("Failed to load image: %s", path)
            return

        # Create new locked image layer
        new_layer = ImageLayer("Original", pixmap)
        new_layer.locked = True
        self.image_layers = [new_layer]
        self.current_layer = new_layer
        



        # Initialize layer list in control panel
        self.image_editor.control_panel.layer_tree.clear()
        new_layer.add_to_tree(self.image_editor.control_panel.layer_tree)


        # Initialize selection mask list
        self.selection_masks = []
        self.current_selection_mask = None

        # Set current pixmap and fit image
        self.current_pixmap = pixmap
        self.image_editor.main_view.set_pixmap(pixmap)
        

        # Enable the zoom widget
        self.image_editor.control_panel.zoom_control_widget.set_enabled(True)
        zoom_model = self.image_editor.control_panel.zoom_model
        main_view = self.image_editor.main_view
        zoom_model.reset()
        zoom_model.set_image_size(pixmap.width(), pixmap.height())
        zoom_model.set_viewport_size(main_view.viewport().width(), main_view.viewport().height())
        #zoom_model.snap_to_fit()


        # Update thumbnail view and fit image
        self.image_editor.control_panel.thumbnail_view.set_pixmap(pixmap)
        self.image_editor.control_panel.thumbnail_view.fit_image()

        # Save these
        self.original_image_path = path
        self.settings.setValue("last_open_directory", os.path.dirname(path))




    def closeEvent(self, event):
        logger.debug("Closing application, saving settings")

        # Wait for segmentation model loading thread to finish, if it's running
        if self.segmentation_model_loading_thread is not None and self.segmentation_model_loading_thread.isRunning():
            self.segmentation_model_loading_thread.quit()
            self.segmentation_model_loading_thread.wait(3000)

        # Save window geometry and position
        self.settings.setValue("geometry", self.size())
        self.settings.setValue("position", self.pos())

        self.settings.setValue("control_panel_width", self.image_editor.control_panel_width)

        self.settings.setValue("log_level", logging.getLevelName(logger.level))

        super().closeEvent(event)


    def _do_load_segmentation_model(self):

        self.image_editor.busy_overlay.set_busy(True, "Loading model…")

        # Create thread
        thread = QThread()

        # Create worker
        worker = ModelLoadWorker(self.segmentation_checkpoint_path)

        # Move worker to thread
        worker.moveToThread(thread)

        # Connect thread signals to worker
        thread.started.connect(worker.load_model)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_segmentation_model_loading_thread_finished)

        # Connect worker signals to thread
        worker.model_loaded.connect(self._on_segmentation_model_loaded)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(self._on_segmentation_model_load_failed)
        worker.failed.connect(worker.deleteLater)
        worker.failed.connect(thread.quit)

        # Set thread and worker references
        self.segmentation_model_loading_thread = thread
        self.segmentation_model_loading_worker = worker

        # Start thread
        self.segmentation_model_loading_thread.start()


    def _on_segmentation_model_loaded(self, segmenter):
        self.segmentation_model_loading_worker = None

        # Assign segmenter
        self.segmenter = segmenter

        # Set busy to false



    def _on_segmentation_model_load_failed(self, message: str):
        logger.error(f"Failed to load segmentation model: {message}")
        QMessageBox.error(self, "Failed to load segmentation model", f"Failed to load segmentation model: {message}")
        self.segmentation_model_loading_worker = None
        self.segmenter = None



    def _on_segmentation_model_loading_thread_finished(self):
        self.segmentation_model_loading_thread = None

        # Add set_busy call here
        self.image_editor.busy_overlay.set_busy(False)





if __name__ == "__main__":
    QApplication.setOrganizationName("Chromatify")
    QApplication.setApplicationName("Chromatify")

    app = QApplication(sys.argv)

    # Use dark theme
    #qdarktheme.setup_theme()

    # Create and show main window
    window = Chromatify()
    window.show()

    sys.exit(app.exec())

