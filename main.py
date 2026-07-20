import logging
import os
import sys

import numpy as np
import torch
from PyQt6.QtCore import QPoint, QPointF, QSettings, QSize, QStandardPaths, Qt, QThread
from PyQt6.QtGui import QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QTreeWidgetItem,
)

from model.image_layer import ImageLayer
from model.segmentation import Sam2SegmentationResult, SelectionListEntry
from services.ddcolor_colouriser import DDColorColouriser
from services.deoldify_colouriser import DeOldifyColouriser
from services.image_utils import apply_mask_as_alpha
from ui.ddcolor_panel import DDColorPanel
from ui.deoldify_panel import DeoldifyPanel
from ui.image_editor import ImageEditor
from workers.model_load_worker import ModelLoadWorker
from workers.segmentation_worker import SegmentationWorker

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s : %(message)s",
    filename="Chromatify.log",
)
logger = logging.getLogger("Chromatify")


DEFAULT_DDCOLOR_PORT = 5001
DEFAULT_DEOLDIFY_PORT = 5003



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

        # Use Enter/Return to apply a pending selection
        enter_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Enter), self)
        enter_shortcut.activated.connect(self._on_enter_shortcut_activated)
        return_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Return), self)
        return_shortcut.activated.connect(self._on_enter_shortcut_activated)


        # Set up services for colourisation
        self.ddcolor_panel = None
        self.deoldify_panel = None
        self.ddcolor_colouriser = None
        self.deoldify_colouriser = None


        self.original_image_path = None
        self.current_pixmap = None
        self.preview_pixmap = None


        # Model for image layers
        self.image_layers = []
        self.current_layer = None

        # Create image editor
        self.control_panel_width = int(self.settings.value("control_panel_width", 280))
        self.image_editor = ImageEditor(self.control_panel_width)
        self.setCentralWidget(self.image_editor)

        # Connect signals to slots
        self.image_editor.control_panel.open_requested.connect(self._on_open_image)
        self.image_editor.control_panel.save_requested.connect(self._on_save_image)
        self.image_editor.main_view.image_clicked.connect(self._on_image_clicked)
        self.image_editor.main_view.mask_change_requested.connect(self._on_mask_change_requested)

        # Selections
        self.image_editor.control_panel.selection_list_item_clicked.connect(self._on_selection_list_item_clicked)
        self.image_editor.control_panel.create_layer_from_selections_requested.connect(self._on_create_layer_from_selections_requested)
        self.image_editor.control_panel.delete_selection_list_item_requested.connect(self._on_delete_selection_list_item_requested)

        # Layers
        self.image_editor.control_panel.layer_list_item_clicked.connect(self._on_layer_list_item_clicked)
        self.image_editor.control_panel.delete_layer_list_item_requested.connect(self._on_delete_layer_list_item_requested)
        self.image_editor.control_panel.move_layer_up_requested.connect(self._on_move_layer_up_requested)
        self.image_editor.control_panel.move_layer_down_requested.connect(self._on_move_layer_down_requested)
        self.image_editor.control_panel.show_preview_pressed.connect(self._on_show_preview_pressed)
        self.image_editor.control_panel.show_preview_released.connect(self._on_show_preview_released)
        self.image_editor.control_panel.saturation_value_changed.connect(self._on_layer_saturation_value_changed)
        self.image_editor.control_panel.opacity_value_changed.connect(self._on_layer_opacity_value_changed)

        self.image_editor.control_panel.colourise_with_ddcolor_requested.connect(self._on_colourise_with_ddcolor)
        self.image_editor.control_panel.colourise_with_deoldify_requested.connect(self._on_colourise_with_deoldify)


        # Need to have checkpoint configured
        if not self.settings.contains("segmentation_checkpoint_path"):
            message = "No SAM 2 checkpoint configured. Please select a checkpoint to continue."
            QMessageBox.warning(self, "No SAM 2 checkpoint configured", message)
            path, _ = QFileDialog.getOpenFileName(self, "Select SAM 2 checkpoint", "", "Checkpoints (*.pt);;All Files (*)")
            if path:
                self.settings.setValue("segmentation_checkpoint_path", path)

        # Segmentation stuff
        self.segmentation_checkpoint_path = self.settings.value("segmentation_checkpoint_path", "")
        self.segmentation_model_loading_worker = None
        self.segmentation_model_loading_thread = None

        self.segmentation_worker = None
        self.segmentation_thread = None
        self.segmentation_running = False

        self.segmenter = None
        self.selections = []
        self.active_selection: SelectionListEntry | None = None
        self.pending_segmentation_result: Sam2SegmentationResult | None = None

        # Load SAM2 segmentation model
        if self.segmentation_checkpoint_path:
            self._do_load_segmentation_model()

        # Initialise services for colourisation
        self.initialise_services()

        logger.info("Chromatify started")


    def _on_open_image(self):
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

        # Initialize layer list by calling _rebuild_layer_tree
        self._rebuild_layer_tree()

        # Reset segmenter so the next click re-embeds the new image
        if self.segmenter is not None:
            self.segmenter.reset_image_set_flag()

        # Initialize selection variables
        self.pending_segmentation_result = None
        self.selections = []
        self.active_selection = None

        # Clear selections list on control panel, and disable delete selection button
        self.image_editor.control_panel.selections_list.clear()
        self.image_editor.control_panel.selections_list.clearSelection()
        self.image_editor.control_panel.selections_list.setCurrentRow(-1)
        self.image_editor.control_panel.delete_selection_button.setEnabled(False)
        self.image_editor.control_panel.create_layer_from_selections_button.setEnabled(False)
        self.image_editor.control_panel.pending_selection_label.setText("")

        # Set current pixmap and fit image, and clear any masks
        self.current_pixmap = pixmap
        self.image_editor.main_view.set_pixmap(pixmap)
        self.image_editor.main_view.clear_mask_overlay()

        # Enable the zoom widget
        self.image_editor.control_panel.zoom_control_widget.set_enabled(True)
        zoom_model = self.image_editor.control_panel.zoom_model
        main_view = self.image_editor.main_view
        zoom_model.reset()
        zoom_model.set_image_size(pixmap.width(), pixmap.height())
        zoom_model.set_viewport_size(main_view.viewport().width(), main_view.viewport().height())

        # Update thumbnail view (fit is deferred inside set_thumbnail_pixmap)
        self.image_editor.control_panel.set_thumbnail_pixmap(pixmap)

        # Enable DDColor colourise button if available
        if self.ddcolor_colouriser.available:
            self.image_editor.control_panel.colourise_ddcolor_button.setEnabled(True)

        # Enable DeOldify colourise button if available
        if self.deoldify_colouriser.available:
            self.image_editor.control_panel.colourise_deoldify_button.setEnabled(True)

        # Enable show preview button and save button
        self.image_editor.control_panel.show_preview_button.setEnabled(True)
        self.image_editor.control_panel.save_button.setEnabled(True)

        # Save these
        self.original_image_path = path
        self.settings.setValue("last_open_directory", os.path.dirname(path))


    def _on_save_image(self):
        if self.current_pixmap is None or not self.original_image_path:
            QMessageBox.warning(self, "No image", "Open an image before saving.")
            return

        # Create file dialog
        last_directory = self.settings.value("last_save_directory", "")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Image",
            last_directory,
            "Images (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp);;All Files (*)",
        )

        if not path:
            return

        final_image = self._generate_final_image()
        final_image.save(path)

        # Save path
        self.settings.setValue("last_save_directory", os.path.dirname(path))



    # ------------------------------------------------------------------------------------------------
    # Image segmentation
    # ------------------------------------------------------------------------------------------------

    def _on_image_clicked(self, click_position: QPointF, left_button_pressed: bool):

        if self.segmentation_running or self.segmenter is None:
            return

        if self.current_layer is None:
            return

        if not left_button_pressed:
            # User has clicked with the right button, so cancel any pending selection
            self.pending_segmentation_result = None
            self.image_editor.control_panel.pending_selection_label.setText("")
            self.image_editor.main_view.clear_mask_overlay()
            return

        self.image_editor.busy_overlay.set_busy(True, "Selecting region…")
        logger.info(f"Image clicked at {click_position.x()}, {click_position.y()}, left_button_pressed={left_button_pressed}")

        # Create thread
        self.segmentation_thread = QThread()

        # Create worker
        self.segmentation_worker = SegmentationWorker(
            self.segmenter,
            self.current_layer.image_rgb,
            click_position,
            left_button_pressed
        )

        # Move worker to thread
        self.segmentation_worker.moveToThread(self.segmentation_thread)

        # Connect worker signals to thread and main window
        self.segmentation_thread.started.connect(self.segmentation_worker.perform_segmentation)
        self.segmentation_thread.finished.connect(self.segmentation_thread.deleteLater)
        self.segmentation_thread.finished.connect(self._on_segmentation_thread_finished)

        self.segmentation_worker.segmentation_done.connect(self._on_segmentation_worker_done)
        self.segmentation_worker.finished.connect(self.segmentation_thread.quit)
        self.segmentation_worker.finished.connect(self.segmentation_worker.deleteLater)

        self.segmentation_worker.failed.connect(self._on_segmentation_worker_failed)
        self.segmentation_worker.failed.connect(self.segmentation_thread.quit)
        self.segmentation_worker.failed.connect(self.segmentation_worker.deleteLater)

        self.segmentation_running = True        

        # Start thread
        self.segmentation_thread.start()



    def _on_segmentation_worker_done(self, segmentation_result: Sam2SegmentationResult):
        if self.pending_segmentation_result is not None:
            self._apply_pending_segmentation_result()

        self.pending_segmentation_result = segmentation_result

        # Display mask
        self.image_editor.main_view.set_mask_overlay(self.pending_segmentation_result.masks[self.pending_segmentation_result.active_mask_index])

        # Update pending selection label
        self.image_editor.control_panel.pending_selection_label.setText(self.pending_segmentation_result.get_description())



    def _on_segmentation_worker_failed(self, message: str):
        logger.error(f"Segmentation worker failed: {message}")
        QMessageBox.critical(self, "Segmentation failed", f"Segmentation failed: {message}")


    def _on_segmentation_thread_finished(self):
        self.segmentation_worker = None
        self.segmentation_thread = None
        self.segmentation_running = False
        self.image_editor.busy_overlay.set_busy(False)


    def _on_mask_change_requested(self, direction: int):
        if self.pending_segmentation_result is None:
            return

        # Change to next available mask
        self.pending_segmentation_result.change_active_mask_index(direction)

        # Display new mask
        new_mask = self.pending_segmentation_result.masks[self.pending_segmentation_result.active_mask_index]
        self.image_editor.main_view.set_mask_overlay(new_mask)

        # Update pending selection label
        self.image_editor.control_panel.pending_selection_label.setText(self.pending_segmentation_result.get_description())


    def _apply_pending_segmentation_result(self):
        # User either hit Enter or started a new selection
        if self.pending_segmentation_result is not None:

            # Add to selections list
            next_selection_id = len(self.selections) + 1
            new_selection = SelectionListEntry.from_segmentation_result(self.pending_segmentation_result, next_selection_id)
            self.selections.append(new_selection)
            self.pending_segmentation_result = None
            self.image_editor.control_panel.pending_selection_label.setText("")

            # Only enable this button for colourised layers
            if self.current_layer is not None and not self.current_layer.locked:
                self.image_editor.control_panel.create_layer_from_selections_button.setEnabled(True)

            # Add to list in control panel
            new_selection.add_to_list(self.image_editor.control_panel.selections_list)

            # Nothing is currently selected
            self.active_selection = None
            self.image_editor.control_panel.selections_list.clearSelection()
            self.image_editor.control_panel.selections_list.setCurrentRow(-1)
            self.image_editor.control_panel.delete_selection_button.setEnabled(False)

            # Clear selection in control panel
            self.image_editor.control_panel.selections_list.clearSelection()
            self.image_editor.control_panel.selections_list.setCurrentRow(-1)

            # Display new mask
            self.image_editor.main_view.set_mask_overlay(new_selection.mask)


    def _on_enter_shortcut_activated(self):
        self._apply_pending_segmentation_result()


    def _do_load_segmentation_model(self):
        # Set UI to busy
        self.image_editor.busy_overlay.set_busy(True, "Loading model…")
        self.segmentation_running = True

        # Create thread
        thread = QThread()

        # Create worker
        device = "cuda" if torch.cuda.is_available() else "cpu"
        worker = ModelLoadWorker(self.segmentation_checkpoint_path, device=device)

        # Move worker to thread
        worker.moveToThread(thread)

        # Connect thread signals to worker and main window
        thread.started.connect(worker.load_model)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_segmentation_model_loading_thread_finished)

        # Connect worker signals to thread and main window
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
        self.segmenter = segmenter


    def _on_segmentation_model_load_failed(self, message: str):
        logger.error(f"Failed to load segmentation model: {message}")
        QMessageBox.critical(self, "Failed to load segmentation model", f"Failed to load segmentation model: {message}")
        self.segmenter = None
        # TODO - exit application?


    def _on_segmentation_model_loading_thread_finished(self):
        self.segmentation_model_loading_worker = None
        self.segmentation_model_loading_thread = None
        self.segmentation_running = False
        self.image_editor.busy_overlay.set_busy(False)



    # ------------------------------------------------------------------------------------------------
    # Selection management
    # ------------------------------------------------------------------------------------------------

    def _on_selection_list_item_clicked(self, item: QListWidgetItem):
        if item is not None:
            # Cancel any pending selection
            self.pending_segmentation_result = None
            self.image_editor.control_panel.pending_selection_label.setText("")

            self.active_selection = item.data(Qt.ItemDataRole.UserRole)
            self.image_editor.control_panel.delete_selection_button.setEnabled(True)
            self.image_editor.main_view.set_mask_overlay(self.active_selection.mask)


    def _on_delete_selection_list_item_requested(self, item: QListWidgetItem):
        item = self.image_editor.control_panel.selections_list.currentItem()
        if item is not None:
            self.selections.remove(item.data(Qt.ItemDataRole.UserRole))
            self.image_editor.control_panel.selections_list.takeItem(self.image_editor.control_panel.selections_list.row(item))
            if self.active_selection == item.data(Qt.ItemDataRole.UserRole):
                self.active_selection = None
                self.image_editor.main_view.clear_mask_overlay()
                self.image_editor.control_panel.delete_selection_button.setEnabled(False)
                if len(self.selections) == 0:
                    self.image_editor.control_panel.create_layer_from_selections_button.setEnabled(False)


    def _clear_pending_selections(self):
        # Clear out selections and mask overlay
        self.selections = []
        self.active_selection = None
        self.image_editor.main_view.clear_mask_overlay()

        # Clear out selection list in control panel
        self.image_editor.control_panel.selections_list.clear()
        self.image_editor.control_panel.selections_list.clearSelection()
        self.image_editor.control_panel.selections_list.setCurrentRow(-1)

        # Disable buttons in control panel
        self.image_editor.control_panel.delete_selection_button.setEnabled(False)
        self.image_editor.control_panel.create_layer_from_selections_button.setEnabled(False)
        self.image_editor.control_panel.pending_selection_label.setText("")


    def _selections_available(self) -> bool:
        return self.pending_segmentation_result is not None or (self.selections is not None and len(self.selections) > 0)


    # ------------------------------------------------------------------------------------------------
    # Layer management
    # ------------------------------------------------------------------------------------------------

    def _on_layer_list_item_clicked(self, item: QTreeWidgetItem):
        if item is not None:
            # Find the layer in the image layers list
            for layer in self.image_layers:
                if layer.tree_item == item:
                    self.current_layer = layer
                    break

            self._update_layer_effect_controls()
            self.display_current_layer()


    def display_current_layer(self):
        # Set current pixmap and fit image, and clear any masks
        self.current_pixmap = self.current_layer.pixmap
        self.image_editor.main_view.set_pixmap(self.current_pixmap)
        self.image_editor.main_view.clear_mask_overlay()

        # Update thumbnail (fit is deferred inside set_thumbnail_pixmap)
        self.image_editor.control_panel.set_thumbnail_pixmap(self.current_pixmap)

        # If a segmenter exists, reset the image set flag
        if self.segmenter is not None:
            self.segmenter.reset_image_set_flag()

        # Update UI buttons
        self._update_control_panel_buttons()


    def _on_create_layer_from_selections_requested(self):
        if self.selections is not None and len(self.selections) > 0:
            # Increment child layer count
            self.current_layer.child_layer_count += 1

            # Make a new numpy array that matches the shape of the pixmap
            new_layer_mask = np.zeros((self.current_layer.pixmap.height(), self.current_layer.pixmap.width()), dtype=np.uint8)

            # Combine all selections into a single mask
            for selection in self.selections:
                new_layer_mask = np.bitwise_or(new_layer_mask, (selection.mask.astype(np.uint8) * 255))

            # Apply mask as alpha channel
            new_layer_pixmap = apply_mask_as_alpha(self.current_layer.pixmap, new_layer_mask)

            # Make new layer and set current layer as parent
            new_layer_name = f"{self.current_layer.name} - Mask {self.current_layer.child_layer_count:02d}"
            new_layer = ImageLayer(new_layer_name, new_layer_pixmap, self.current_layer)
            new_layer.mask = new_layer_mask

            # Add to image layers list and set current layer
            self.image_layers.append(new_layer)
            self.current_layer = new_layer

            # Add to layer list in control panel
            #new_layer.add_to_tree(self.image_editor.control_panel.layer_tree)
            # Rebuild layer tree
            self._rebuild_layer_tree()


            # Reset selection list and UI controls
            self._clear_pending_selections()

            # Select new layer, then update main view and thumbnail
            self.image_editor.control_panel.layer_tree.setCurrentItem(new_layer.tree_item)
            self.display_current_layer()


    def _on_delete_layer_list_item_requested(self, item: QTreeWidgetItem):
        if item is not None:
            # Find the layer in the image layers list
            for layer in self.image_layers:
                if layer.tree_item == item:
                    if self._layer_has_children(layer):
                        QMessageBox.warning(self, "Unable to delete", "Layer has children, cannot delete - disable it instead")
                        return

                    if layer.parent is not None:
                        layer.parent.child_layer_count -= 1

                    if layer == self.image_layers[-1]:
                        # If this is the last layer, set current layer to the previous layer
                        self.current_layer = self.image_layers[-2]
                    else:
                        # If this is not the last layer, set current layer to the next layer
                        self.current_layer = self.image_layers[self.image_layers.index(layer) + 1]

                    # Remove from image layers list
                    self.image_layers.remove(layer)
                    break

            # Rebuild layer tree
            self._rebuild_layer_tree()

            # Select current layer, then update main view and thumbnail
            self.image_editor.control_panel.layer_tree.setCurrentItem(self.current_layer.tree_item)
            self.display_current_layer()

            # Update UI buttons
            self._update_control_panel_buttons()


    def _layer_has_children(self, layer: ImageLayer) -> bool:
        return len([child for child in self.image_layers if child.parent == layer]) > 0


    def _on_move_layer_up_requested(self, item: QTreeWidgetItem):
        if item is not None:
            current_index = self.image_editor.control_panel.layer_tree.indexOfTopLevelItem(item)

            # Can't move first layer, and can't move second layer up
            if current_index < 2:
                return

            # Rearrange layer list in model
            self.image_layers.insert(current_index - 1, self.image_layers.pop(current_index))

            # Rebuild layer tree
            self._rebuild_layer_tree()

            # Update UI buttons
            self._update_control_panel_buttons()


    def _on_move_layer_down_requested(self, item: QTreeWidgetItem):
        if item is not None:
            current_index = self.image_editor.control_panel.layer_tree.indexOfTopLevelItem(item)

            # If it's the first or last layer, do nothing
            if current_index == 0 or current_index == self.image_editor.control_panel.layer_tree.topLevelItemCount() - 1:
                return

            # Rearrange layer list in model
            self.image_layers.insert(current_index + 1, self.image_layers.pop(current_index))

            # Rebuild layer tree
            self._rebuild_layer_tree()

            # Update UI buttons
            self._update_control_panel_buttons()


    def _rebuild_layer_tree(self) -> None:
        tree = self.image_editor.control_panel.layer_tree
        selected_layer = self.current_layer

        # Prevent events from being fired during rebuild
        tree.blockSignals(True)
        try:
            tree.clear()

            # Add all layers to the tree
            for layer in self.image_layers:
                layer.add_to_tree(tree)

            # Select the current layer
            if selected_layer is not None and selected_layer.tree_item is not None:
                tree.setCurrentItem(selected_layer.tree_item)

            # Resize the saturation and opacity columns
            tree.resizeColumnToContents(2)
            tree.resizeColumnToContents(3)
        finally:
            tree.blockSignals(False)


    def _update_layer_effect_controls(self):
        if self.current_layer is not None and self.current_layer.tree_item is not None:
            control_panel = self.image_editor.control_panel

            # Should block signals here
            control_panel.saturation_slider.blockSignals(True)
            control_panel.opacity_slider.blockSignals(True)
            try:
                control_panel.saturation_slider.setValue(self.current_layer.saturation)
                control_panel.opacity_slider.setValue(self.current_layer.opacity)
            finally:
                control_panel.saturation_slider.blockSignals(False)
                control_panel.opacity_slider.blockSignals(False)

            # Turn these off if the layer is locked
            control_panel.saturation_label.setEnabled(not self.current_layer.locked)
            control_panel.saturation_slider.setEnabled(not self.current_layer.locked)
            control_panel.opacity_label.setEnabled(not self.current_layer.locked)
            control_panel.opacity_slider.setEnabled(not self.current_layer.locked)


    def _on_layer_saturation_value_changed(self, value: int):
        if self.current_layer is not None and self.current_layer.tree_item is not None:
            self.current_layer.saturation = value
            self.current_layer.tree_item.setText(2, f"{value}%")


    def _on_layer_opacity_value_changed(self, value: int):
        if self.current_layer is not None and self.current_layer.tree_item is not None:
            self.current_layer.opacity = value
            self.current_layer.tree_item.setText(3, f"{value}%")


    def _on_show_preview_pressed(self) -> None:
        self.preview_pixmap = self._generate_final_image()
        self.image_editor.main_view.set_pixmap(self.preview_pixmap)
        self.image_editor.main_view.clear_mask_overlay()


    def _on_show_preview_released(self) -> None:
        self.preview_pixmap = None
        self.display_current_layer()


    def _update_control_panel_buttons(self):
        if self.current_layer is not None and self.current_layer.tree_item is not None:
            control_panel = self.image_editor.control_panel
            top_level_index = control_panel.layer_tree.indexOfTopLevelItem(self.current_layer.tree_item)

            # Enable move layer up button if the current layer is not the first or second layer and is not locked
            if top_level_index > 1:
                control_panel.layer_up_button.setEnabled(not self.current_layer.locked)
            else:
                control_panel.layer_up_button.setEnabled(False)

            # Enable move layer down button if the current layer is not the last layer and is not locked
            if top_level_index < control_panel.layer_tree.topLevelItemCount() - 1:
                control_panel.layer_down_button.setEnabled(not self.current_layer.locked)
            else:
                control_panel.layer_down_button.setEnabled(False)

            if self.current_layer.child_layer_count == 0 and not self.current_layer.locked:
                control_panel.delete_layer_button.setEnabled(True)
            else:
                control_panel.delete_layer_button.setEnabled(False)

            if self.ddcolor_colouriser.available:
                control_panel.colourise_ddcolor_button.setEnabled(self.current_layer.locked or self._selections_available())

            if self.deoldify_colouriser.available:
                control_panel.colourise_deoldify_button.setEnabled(self.current_layer.locked or self._selections_available())



    def _generate_final_image(self) -> QPixmap:
        # Generate a preview image by combining all layers
        preview_image = QPixmap(self.image_layers[0].pixmap.width(), self.image_layers[0].pixmap.height())
        preview_image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(preview_image)

        for layer in self.image_layers:
            if not layer.visible:
                continue

            painter.setOpacity(layer.opacity / 100.0)
            painter.drawPixmap(0, 0, layer.render_layer_saturation2())
       
        painter.end()
        return preview_image



    # ------------------------------------------------------------------------------------------------
    # Colourisation
    # ------------------------------------------------------------------------------------------------

    def _on_colourise_with_ddcolor(self) -> None:
        if self.current_pixmap is None or not self.original_image_path:
            QMessageBox.warning(self, "No image", "Open an image before colourising.")
            return


        if self.pending_segmentation_result is not None:
            # Apply pending segmentation result first
            self._apply_pending_segmentation_result()

        if self.ddcolor_panel is not None:
            self.ddcolor_panel.close()

        self.ddcolor_panel = DDColorPanel(
            self,
            self.settings,
            self.image_editor.main_view.pixmap_item.pixmap(),
            self.ddcolor_colouriser,
            self.original_image_path,
            self._build_selection_mask(),
        )

        self.ddcolor_panel.exec()
        self.ddcolor_panel = None


    def _on_colourise_with_deoldify(self) -> None:
        if self.current_pixmap is None or not self.original_image_path:
            QMessageBox.warning(self, "No image", "Open an image before colourising.")
            return

        if self.pending_segmentation_result is not None:
            # Apply pending segmentation result first
            self._apply_pending_segmentation_result()

        if self.deoldify_panel is not None:
            self.deoldify_panel.close()

        self.deoldify_panel = DeoldifyPanel(
            self,
            self.settings,
            self.image_editor.main_view.pixmap_item.pixmap(),
            self.deoldify_colouriser,
            self.original_image_path,
            self.settings.value("deoldify_render_factor", 35, type=int),
            self._build_selection_mask(),
        )

        self.deoldify_panel.exec()
        self.deoldify_panel = None


    def _build_selection_mask(self) -> np.ndarray | None:
        if self.selections is not None and len(self.selections) > 0:
            # Combine all selections into a single mask
            selection_mask = np.zeros((self.current_layer.pixmap.height(), self.current_layer.pixmap.width()), dtype=np.uint8)
            for selection in self.selections:
                selection_mask = np.bitwise_or(selection_mask, (selection.mask.astype(np.uint8) * 255))
            return selection_mask
        return None


    def initialise_services(self):
        self.ddcolor_colouriser = DDColorColouriser(
            input_file_path = self.settings.value("ddcolor_shared_file_path", "") + "/input/",
            output_file_path = self.settings.value("ddcolor_shared_file_path", "") + "/output/",
            hostname=self.settings.value("ddcolor_host", "localhost"),
            port=int(self.settings.value("ddcolor_port", DEFAULT_DDCOLOR_PORT)),
        )
        if not self.ddcolor_colouriser.health_check():
            logger.error("DDColor Colouriser service is not running or unreachable.")
            #QMessageBox.warning(self, "Docker Error", "DDColor Colouriser service is not running or unreachable.")
        else:
            logger.info("DDColor Colouriser service is reachable.")

        self.deoldify_colouriser = DeOldifyColouriser(
            input_file_path = self.settings.value("deoldify_shared_file_path", "") + "/input/",
            output_file_path = self.settings.value("deoldify_shared_file_path", "") + "/output/",
            hostname=self.settings.value("deoldify_host", "localhost"),
            port=int(self.settings.value("deoldify_port", DEFAULT_DEOLDIFY_PORT)),
        )
        if not self.deoldify_colouriser.health_check():
            logger.error("DeOldify Colouriser service is not running or unreachable.")
            #QMessageBox.warning(self, "Docker Error", "DeOldify Colouriser service is not running or unreachable.")
        else:
            logger.info("DeOldify Colouriser service is reachable.")


    def closeEvent(self, event):
        logger.debug("Closing application, saving settings")

        # Wait for segmentation model loading thread to finish, if it's running
        if self.segmentation_model_loading_thread is not None and self.segmentation_model_loading_thread.isRunning():
            self.segmentation_model_loading_thread.quit()
            self.segmentation_model_loading_thread.wait(3000)

        # Wait for segmentation thread to finish, if it's running
        if self.segmentation_thread is not None and self.segmentation_thread.isRunning():
            self.segmentation_thread.quit()
            self.segmentation_thread.wait(3000)

        # Save window geometry and position
        self.settings.setValue("geometry", self.size())
        self.settings.setValue("position", self.pos())

        self.settings.setValue("control_panel_width", self.image_editor.control_panel_width)
        self.settings.setValue("log_level", logging.getLevelName(logger.level))

        super().closeEvent(event)



if __name__ == "__main__":
    QApplication.setOrganizationName("Chromatify")
    QApplication.setApplicationName("Chromatify")

    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon("assets/icons/chromatify.png"))

    # Create and show main window
    window = Chromatify()
    window.show()

    sys.exit(app.exec())

