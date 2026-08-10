import logging
import os
import sys
from threading import Thread

import numpy as np
import torch
from PyQt6.QtCore import (
    QPoint,
    QPointF,
    QRectF,
    QSettings,
    QSize,
    QStandardPaths,
    Qt,
    QThread,
)
from PyQt6.QtGui import QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QTreeWidgetItem,
)

from model.image_layer import ImageLayer, ImageLayerType
from model.segmentation import Sam2SegmentationResult, SelectionListEntry
from services.colour_pool import ColourPool
from services.ddcolor_colouriser import DDColorColouriser
from services.deoldify_colouriser import DeOldifyColouriser
from services.image_utils import (
    ACTIVE_SELECTION_MASK_ALPHA,
    EXISTING_SELECTION_MASK_ALPHA,
    PENDING_SELECTION_MASK_COLOUR,
    apply_mask_as_alpha,
    build_colour_corrected_pixmap_mask,
    build_mask_from_rect,
    feather_mask,
)
from services.status_server import status_app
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
STATUS_SERVER_PORT = 5000


class Chromatify(QMainWindow):
    """
    Main window
    """
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Chromatify")

        # Load settings
        config_location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
        os.makedirs(config_location, exist_ok=True)
        settings_filename = os.path.join(config_location, "settings.ini")
        self.settings = QSettings(settings_filename, QSettings.Format.IniFormat)

        logger.setLevel(self.settings.value("log_level", logging.getLevelName(logging.INFO)))

        # Start status server
        server_port = self.settings.value("status_server_port", 5000)
        self._start_status_server(port=int(server_port))
        logger.info(f"Status server started on port {server_port}")

        # Load window geometry and position
        geometry = self.settings.value("geometry", QSize(1200, 800))
        position = self.settings.value("position", QPoint(180, 100))
        if isinstance(geometry, QSize):
            self.resize(geometry)
        else:
            self.resize(1200, 800)

        if isinstance(position, QPoint):
            self.move(position)
        else:
            self.move(180, 100)

        # Use Enter/Return to apply a pending selection
        enter_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Enter), self)
        enter_shortcut.activated.connect(self._on_enter_shortcut_activated)
        return_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Return), self)
        return_shortcut.activated.connect(self._on_enter_shortcut_activated)
        escape_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        escape_shortcut.activated.connect(self._on_escape_shortcut_activated)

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
        self.image_editor.main_view.rect_selection_done.connect(self._on_rect_selection_done)
        self.image_editor.main_view.mask_change_requested.connect(self._on_mask_change_requested)

        # Selections
        self.image_editor.control_panel.selection_list_item_clicked.connect(self._on_selection_list_item_clicked)
        self.image_editor.control_panel.create_layer_from_selections_requested.connect(self._on_create_layer_from_selections_requested)
        self.image_editor.control_panel.delete_selection_list_item_requested.connect(self._on_delete_selection_list_item_requested)
        self.image_editor.control_panel.feather_value_changed.connect(self._on_feather_value_changed)
        self.image_editor.control_panel.global_checkbox_toggled.connect(self._on_global_checkbox_toggled)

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
        self.image_editor.control_panel.colour_correction_requested.connect(self._on_colour_correction_requested)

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

        self.colour_correction_layer_count = 0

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
        new_layer = ImageLayer("Original", pixmap, ImageLayerType.ORIGINAL_BANDW)
        self.image_layers = [new_layer]
        self.current_layer = new_layer

        # Initialize layer list by calling rebuild_layer_tree
        self.rebuild_layer_tree()

        # Reset segmenter so the next click re-embeds the new image
        if self.segmenter is not None:
            self.segmenter.reset_image_set_flag()

        # Set current pixmap and fit image, and clear any masks
        self.current_pixmap = pixmap
        self.image_editor.main_view.set_pixmap(pixmap)
        self.image_editor.main_view.clear_mask_overlays()

        # Initialize selection variables
        self.pending_segmentation_result = None
        self.colour_correction_layer_count = 0

        # Clear contents of selections list
        self._clear_current_selections()
        self.image_editor.control_panel.configure_feather_slider(max(pixmap.width(), pixmap.height()))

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
            self.ddcolor_colouriser.image_count = 0

        # Enable DeOldify colourise button if available
        if self.deoldify_colouriser.available:
            self.image_editor.control_panel.colourise_deoldify_button.setEnabled(True)
            self.deoldify_colouriser.image_count = 0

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

    def _on_image_clicked(self, click_position: QPointF, mouse_button: Qt.MouseButton, keyboard_modifier: Qt.KeyboardModifier):
        if self.segmentation_running or self.segmenter is None or self.current_layer is None:
            return

        if not self.current_layer.allows_selection() and mouse_button == Qt.MouseButton.LeftButton:
            return

        logger.debug(f"Image clicked at {click_position.x()}, {click_position.y()}, mouse_button={mouse_button}, keyboard_modifier={keyboard_modifier}")

        shift_held = keyboard_modifier & Qt.KeyboardModifier.ShiftModifier

        # if shift is not held
        if not shift_held:
            # if right
            if mouse_button == Qt.MouseButton.RightButton:
                # cancel pending if it exists
                self._clear_pending_segmentation_result()
                self._refresh_mask_overlays()
            # if left
            if mouse_button == Qt.MouseButton.LeftButton:
                # if pending selection exists, apply it
                if self.pending_segmentation_result is not None:
                    self._apply_pending_segmentation_result()

                # if click intersects with existing selection
                existing_selection = self._find_existing_selection_at_point(click_position)
                if existing_selection is not None:
                    # select existing selection, and refresh UI
                    self.active_selection = existing_selection
                    self._update_selections_ui_item_selected(
                        self.current_layer is not None 
                        and self.current_layer.can_create_layer_from_selections()
                    )
                    self._refresh_mask_overlays()
                else:
                    # We are starting a new selection - reset the list first
                    self.active_selection = None
                    self._update_selections_ui_none_selected()

                    # Then kick off the worker
                    self._create_and_start_segmentation_worker([click_position], [1], None)
        # else if shift is held
        else:
            if self.pending_segmentation_result is not None:
                click_label = None
                if mouse_button == Qt.MouseButton.LeftButton:
                    click_label = 1
                elif mouse_button == Qt.MouseButton.RightButton:
                    click_label = 0

                # Ignore other mouse buttons
                if click_label is None:
                    return

                # We are refining - use previous logits
                self.pending_segmentation_result.refine_in_progress = True
                # Add the latest click position
                self.pending_segmentation_result.click_positions.append(click_position)
                # Add the click label
                self.pending_segmentation_result.click_labels.append(click_label)

                self._create_and_start_segmentation_worker(
                    self.pending_segmentation_result.click_positions, 
                    self.pending_segmentation_result.click_labels,
                    self.pending_segmentation_result.logits[self.pending_segmentation_result.active_mask_index])
            else:
                # Ignore any shift-click if no pending selection exists
                return

    def _create_and_start_segmentation_worker(self, click_positions: list[QPointF], click_labels: list[int], previous_logits: np.ndarray | None):
        self.image_editor.busy_overlay.set_busy(True, "Selecting region…")

        # Create thread
        self.segmentation_thread = QThread()

        # Create worker
        self.segmentation_worker = SegmentationWorker(
            self.segmenter,
            self.current_layer.image_rgb,
            click_positions,
            click_labels,
            previous_logits=previous_logits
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

    def _find_existing_selection_at_point(self, click_position: QPointF) -> SelectionListEntry | None:
        # Want to find the most recent mask, if possible
        for selection in reversed(self.selections):
            mask = selection.mask
            if mask is None:
                continue
            height, width = mask.shape[:2]
            x = int(click_position.x())
            y = int(click_position.y())
            if x >= 0 and x < width and y >= 0 and y < height and mask[y, x] > 0:
                return selection
        return None

    def _on_segmentation_worker_done(self, segmentation_result: Sam2SegmentationResult):
        # If there is a pending selection
        if self.pending_segmentation_result is not None:
            if self.pending_segmentation_result.refine_in_progress:
                # Update pending selection with new data
                self.pending_segmentation_result.refine(segmentation_result)
                self.pending_segmentation_result.refine_in_progress = False
            else:
                # User made a new selection, so just auto commit the last one
                self._apply_pending_segmentation_result()
                # Capture the new segmentation result as the pending selection
                self.pending_segmentation_result = segmentation_result
        else:
            self.pending_segmentation_result = segmentation_result

        # Refresh mask overlays
        self._refresh_mask_overlays()

        # Update pending selection label
        self.image_editor.control_panel.pending_selection_label.setText(self.pending_segmentation_result.get_description())

    def _on_segmentation_worker_failed(self, message: str):
        logger.error(f"Segmentation worker failed: {message}")
        if self.pending_segmentation_result is not None and self.pending_segmentation_result.refine_in_progress:
            # Reset this to it's previous state
            self.pending_segmentation_result.refine_in_progress = False
            self.pending_segmentation_result.click_positions.pop()
            self.pending_segmentation_result.click_labels.pop()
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

        # Refresh mask overlays
        self._refresh_mask_overlays()

        # Update pending selection label
        self.image_editor.control_panel.pending_selection_label.setText(self.pending_segmentation_result.get_description())

    def _apply_pending_segmentation_result(self):
        # User either hit Enter or started a new selection
        if self.pending_segmentation_result is None:
            return

        # Add to selections list
        next_selection_id = len(self.selections) + 1
        new_selection = SelectionListEntry.from_segmentation_result(self.pending_segmentation_result, next_selection_id)
        logger.info(f"New selection: {new_selection.generate_name()} - {new_selection.overlay_colour}")
        self.selections.append(new_selection)

        # Add to list in control panel
        new_selection.add_to_list(self.image_editor.control_panel.selections_list)

        # Switch to the new selection
        self.active_selection = new_selection
        self._update_selections_ui_item_selected(
            self.current_layer is not None and self.current_layer.can_create_layer_from_selections()
        )

        self._clear_pending_segmentation_result()

        # Only enable this button for colourised layers
        if self.current_layer is not None and self.current_layer.can_create_layer_from_selections():
            self.image_editor.control_panel.create_layer_from_selections_button.setEnabled(True)

        # Refresh mask overlays
        self._refresh_mask_overlays()

    def _clear_pending_segmentation_result(self):
        self.pending_segmentation_result = None
        self.image_editor.control_panel.pending_selection_label.setText("")

    def _on_enter_shortcut_activated(self):
        self._apply_pending_segmentation_result()

    def _on_escape_shortcut_activated(self):
        self._clear_pending_segmentation_result()
        self._refresh_mask_overlays()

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

    def _on_segmentation_model_loading_thread_finished(self):
        self.segmentation_model_loading_worker = None
        self.segmentation_model_loading_thread = None
        self.segmentation_running = False
        self.image_editor.busy_overlay.set_busy(False)

    def _refresh_mask_overlays(self) -> None:
        mask_layers: list[tuple[np.ndarray, tuple[int, int, int, int]]] = []

        for selection in self.selections:
            alpha = ACTIVE_SELECTION_MASK_ALPHA if selection == self.active_selection else EXISTING_SELECTION_MASK_ALPHA
            r, g, b = selection.overlay_colour
            #logger.debug(f"Mask for selection: {selection.generate_name()} - {r}, {g}, {b}, {alpha}")
            feathered = feather_mask(selection.mask, selection.feather_radius)
            mask_layers.append((feathered, (r, g, b, alpha)))
        # Render pending selections on top
        if self.pending_segmentation_result is not None:
            r, g, b, a = PENDING_SELECTION_MASK_COLOUR
            #logger.debug(f"Mask for pending selection: {r}, {g}, {b}, {a}")
            mask = self.pending_segmentation_result.masks[self.pending_segmentation_result.active_mask_index]
            mask_layers.append((mask, (r, g, b, a)))

        self.image_editor.main_view.set_mask_overlays(mask_layers)


    def _on_rect_selection_done(self, rect: QRectF):
        # Ignore on original layer or mask layers
        if not self.current_layer.can_create_layer_from_selections():
            return

        # Create a new selection from the rect
        mask = build_mask_from_rect(rect, self.current_layer.pixmap)

        existing_reference_selection = None
        for selection in self.selections:
            if selection.reference_selection:
                existing_reference_selection = selection
                break

        if existing_reference_selection is not None:
            # Existing reference selection - update the mask
            existing_reference_selection.mask = mask
            existing_reference_selection.refresh_name()
            logger.info("Updated reference selection")
            self.active_selection = existing_reference_selection
        else:
            # New reference selection - add a new selection
            next_selection_id = len(self.selections) + 1
            new_selection = SelectionListEntry.from_rect(mask, next_selection_id)
            self.selections.append(new_selection)

            # Add to list in control panel
            new_selection.add_to_list(self.image_editor.control_panel.selections_list)
            logger.info(f"New reference selection: {new_selection.generate_name()}")
            self.active_selection = new_selection

        cp = self.image_editor.control_panel

        if self.active_selection is not None and self.active_selection.list_item is not None:
            cp.selections_list.setCurrentItem(self.active_selection.list_item)

        cp.delete_selection_button.setEnabled(True)
        cp.create_layer_from_selections_button.setEnabled(False)
        cp.feather_label.setEnabled(False)
        cp.feather_slider.setEnabled(False)
        cp.global_label.setEnabled(False)
        cp.global_checkbox.setEnabled(False)

        # If there's at least one other selection, enable the colour correction button
        if len(self.selections) > 1:
            cp.colour_correction_button.setEnabled(True)

        # Refresh mask overlays
        self._refresh_mask_overlays()


    # ------------------------------------------------------------------------------------------------
    # Selection management
    # ------------------------------------------------------------------------------------------------

    def _on_selection_list_item_clicked(self, item: QListWidgetItem):
        if item is None:
            return

        # Apply pending selection if it exists
        if self.pending_segmentation_result is not None:
            self._apply_pending_segmentation_result()

        self.active_selection = item.data(Qt.ItemDataRole.UserRole)
        self._update_selections_ui_item_selected(
            self.current_layer is not None and self.current_layer.can_create_layer_from_selections()
            )
        self._refresh_mask_overlays()

    def _on_delete_selection_list_item_requested(self, item: QListWidgetItem):
        if item is None:
            return

        ColourPool.return_colour(item.data(Qt.ItemDataRole.UserRole).overlay_colour)
        self.selections.remove(item.data(Qt.ItemDataRole.UserRole))
        self.image_editor.control_panel.selections_list.takeItem(self.image_editor.control_panel.selections_list.row(item))
        if self.active_selection == item.data(Qt.ItemDataRole.UserRole):
            self.active_selection = None
            self.image_editor.main_view.clear_mask_overlays()
            self._update_selections_ui_none_selected()

            if len(self.selections) == 0:
                self.image_editor.control_panel.create_layer_from_selections_button.setEnabled(False)

        self._refresh_mask_overlays()

    def _clear_current_selections(self):
        # Clear out selections and mask overlay
        if self.selections is not None:
            for selection in self.selections:
                ColourPool.return_colour(selection.overlay_colour)

        self.selections = []
        self.active_selection = None
        self.image_editor.main_view.clear_mask_overlays()

        # Clear out selection list in control panel
        self.image_editor.control_panel.selections_list.clear()

        # Disable buttons in control panel
        self._update_selections_ui_none_selected()

    def _update_selections_ui_none_selected(self) -> None:
        # Clear selection list
        cp = self.image_editor.control_panel
        cp.selections_list.clearSelection()
        cp.selections_list.setCurrentRow(-1)

        # Clear pending selection label
        cp.pending_selection_label.setText("")

        # Disable controls
        cp.delete_selection_button.setEnabled(False)
        cp.create_layer_from_selections_button.setEnabled(False)
        cp.feather_label.setEnabled(False)
        cp.feather_slider.setEnabled(False)
        cp.feather_slider.setValue(0)
        cp.global_label.setEnabled(False)
        cp.global_checkbox.setEnabled(False)
        cp.colour_correction_button.setEnabled(self._colour_correction_possible())

    def _update_selections_ui_item_selected(self, allow_layer_creation: bool) -> None:
        cp = self.image_editor.control_panel

        if self.active_selection is not None and self.active_selection.list_item is not None:
            cp.selections_list.setCurrentItem(self.active_selection.list_item)

        is_normal_selection = self.active_selection is not None and not self.active_selection.reference_selection

        cp.delete_selection_button.setEnabled(True)
        cp.create_layer_from_selections_button.setEnabled(allow_layer_creation and is_normal_selection)
        cp.feather_label.setEnabled(is_normal_selection)
        cp.feather_slider.setEnabled(is_normal_selection)
        cp.global_label.setEnabled(is_normal_selection)
        cp.global_checkbox.setEnabled(is_normal_selection)
        cp.colour_correction_button.setEnabled(self._colour_correction_possible())

        cp.feather_slider.blockSignals(True)
        cp.feather_slider.setValue(self.active_selection.feather_radius)
        cp.feather_slider.blockSignals(False)

    def _on_feather_value_changed(self, value: int):
        if self.active_selection is None:
            return

        if self.image_editor.control_panel.global_checkbox.isChecked():
            for selection in [s for s in self.selections if not s.reference_selection]:
                selection.feather_radius = value
                selection.refresh_name()
        else:
            self.active_selection.feather_radius = value
            self.active_selection.refresh_name()

        # Need to refresh mask overlays
        self._refresh_mask_overlays()

    def _on_global_checkbox_toggled(self, value: bool):
        if value and self.selections is not None:
            # Global got enabled - need to update
            for selection in [s for s in self.selections if not s.reference_selection]:
                selection.feather_radius = self.image_editor.control_panel.feather_slider.value()
                selection.refresh_name()

            # Need to refresh mask overlays
            self._refresh_mask_overlays()



    # ------------------------------------------------------------------------------------------------
    # Layer management
    # ------------------------------------------------------------------------------------------------

    def _on_layer_list_item_clicked(self, item: QTreeWidgetItem):
        if item is None:
            return

        # If a pending segmentation result exists, remove it
        if self.pending_segmentation_result is not None:
            self.pending_segmentation_result = None

        # Find the layer in the image layers list
        for layer in self.image_layers:
            if layer.tree_item == item:
                self.current_layer = layer
                break

        self.update_layer_effect_controls()
        self._clear_current_selections()
        self.display_current_layer()

    def display_current_layer(self):
        # Set current pixmap and fit image, and clear any masks
        self.current_pixmap = self.current_layer.pixmap
        self.image_editor.main_view.set_pixmap(self.current_pixmap)
        self.image_editor.main_view.clear_mask_overlays()

        # Update thumbnail (fit is deferred inside set_thumbnail_pixmap)
        self.image_editor.control_panel.set_thumbnail_pixmap(self.current_pixmap)

        # If a segmenter exists, reset the image set flag
        if self.segmenter is not None:
            self.segmenter.reset_image_set_flag()

        # Update UI buttons
        self._update_control_panel_buttons()

    def _on_create_layer_from_selections_requested(self):
        if self.selections is None or len(self.selections) == 0:
            return

        # Increment child layer count
        self.current_layer.child_layer_count += 1

        # Build a mask and apply it as alpha channel
        new_layer_mask = self._build_selection_mask()
        new_layer_pixmap = apply_mask_as_alpha(self.current_layer.pixmap, new_layer_mask)

        # Make new layer
        new_layer_name = f"{self.current_layer.name} - Mask {self.current_layer.child_layer_count:02d}"
        new_layer = ImageLayer(new_layer_name, new_layer_pixmap, ImageLayerType.COLOURISED_LAYER_SELECTION)

        # Add to image layers list and set current layer
        self.image_layers.append(new_layer)
        self.current_layer = new_layer

        # Rebuild layer tree
        self.rebuild_layer_tree()

        # Reset selection list and UI controls
        self._clear_current_selections()

        # Select new layer, then update main view and thumbnail
        self.image_editor.control_panel.layer_tree.setCurrentItem(new_layer.tree_item)
        self.display_current_layer()

    def _on_delete_layer_list_item_requested(self, item: QTreeWidgetItem):
        if item is None:
            return

        # Find the layer in the image layers list
        for layer in self.image_layers:
            if layer.tree_item == item:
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
        self.rebuild_layer_tree()

        # Select current layer, then update main view and thumbnail
        self.image_editor.control_panel.layer_tree.setCurrentItem(self.current_layer.tree_item)
        self.display_current_layer()

        # Update UI buttons
        self._update_control_panel_buttons()

    def _on_move_layer_up_requested(self, item: QTreeWidgetItem):
        if item is None:
            return

        current_index = self.image_editor.control_panel.layer_tree.indexOfTopLevelItem(item)

        # Can't move first layer, and can't move second layer up
        if current_index < 2:
            return

        # Rearrange layer list in model
        self.image_layers.insert(current_index - 1, self.image_layers.pop(current_index))

        # Update UI
        self.rebuild_layer_tree()
        self._update_control_panel_buttons()

    def _on_move_layer_down_requested(self, item: QTreeWidgetItem):
        if item is None:
            return

        current_index = self.image_editor.control_panel.layer_tree.indexOfTopLevelItem(item)

        # If it's the first or last layer, do nothing
        if current_index == 0 or current_index == self.image_editor.control_panel.layer_tree.topLevelItemCount() - 1:
            return

        # Rearrange layer list in model
        self.image_layers.insert(current_index + 1, self.image_layers.pop(current_index))

        # Rebuild layer tree and update UI buttons
        self.rebuild_layer_tree()
        self._update_control_panel_buttons()

    def rebuild_layer_tree(self) -> None:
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

    def update_layer_effect_controls(self):
        if self.current_layer is None or self.current_layer.tree_item is None:
            return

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
        is_locked = self.current_layer.is_locked()
        control_panel.saturation_label.setEnabled(not is_locked)
        control_panel.saturation_slider.setEnabled(not is_locked)
        control_panel.opacity_label.setEnabled(not is_locked)
        control_panel.opacity_slider.setEnabled(not is_locked)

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
        self.image_editor.main_view.clear_mask_overlays()

    def _on_show_preview_released(self) -> None:
        self.preview_pixmap = None
        self.display_current_layer()

    def _update_control_panel_buttons(self):
        if self.current_layer is None or self.current_layer.tree_item is None:
            return

        control_panel = self.image_editor.control_panel
        top_level_index = control_panel.layer_tree.indexOfTopLevelItem(self.current_layer.tree_item)
        is_locked = self.current_layer.is_locked()

        # Enable move layer up button if the current layer is not the first or second layer and is not locked
        if top_level_index > 1:
            control_panel.layer_up_button.setEnabled(not is_locked)
        else:
            control_panel.layer_up_button.setEnabled(False)

        # Enable move layer down button if the current layer is not the last layer and is not locked
        if top_level_index < control_panel.layer_tree.topLevelItemCount() - 1:
            control_panel.layer_down_button.setEnabled(not is_locked)
        else:
            control_panel.layer_down_button.setEnabled(False)

        control_panel.delete_layer_button.setEnabled(not self.current_layer.is_locked())

        if self.ddcolor_colouriser.available:
            control_panel.colourise_ddcolor_button.setEnabled(self.current_layer.is_colourisable())

        if self.deoldify_colouriser.available:
            control_panel.colourise_deoldify_button.setEnabled(self.current_layer.is_colourisable())

    def _generate_final_image(self) -> QPixmap:
        # Generate a preview image by combining all layers
        preview_image = QPixmap(self.image_layers[0].pixmap.width(), self.image_layers[0].pixmap.height())
        preview_image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(preview_image)

        for layer in self.image_layers:
            if not layer.visible:
                continue

            painter.setOpacity(layer.opacity / 100.0)
            painter.drawPixmap(0, 0, layer.render_layer_saturation())
       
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

    def _on_colour_correction_requested(self):
        # Find the reference selection
        ref_selection = None
        for selection in self.selections:
            if selection.reference_selection:
                ref_selection = selection
                break

        if ref_selection is None:
            return

        # Build the new mask
        new_mask = self._build_selection_mask()

        if new_mask is None or not np.any(new_mask):
            logger.error("Empty mask for colour correction")
            return

        # Apply the colour correction
        corrected_pixmap = build_colour_corrected_pixmap_mask(self.current_layer.pixmap, new_mask, ref_selection.mask)

        # Apply the mask, with feathering
        corrected_masked_pixmap = apply_mask_as_alpha(corrected_pixmap, new_mask)

        # Add the new layer
        self.colour_correction_layer_count += 1
        new_layer = ImageLayer(
                f"{self.current_layer.name} - colour correction #{self.colour_correction_layer_count:02d}",
                corrected_masked_pixmap,
                ImageLayerType.COLOURISED_LAYER_SELECTION
            )
        self.image_layers.append(new_layer)
        self.current_layer = new_layer

        # Update UI
        self.rebuild_layer_tree()
        self._clear_current_selections()
        self.image_editor.control_panel.layer_tree.setCurrentItem(self.current_layer.tree_item)
        self.image_editor.control_panel.colour_correction_button.setEnabled(False)
        self.display_current_layer()

    def _colour_correction_possible(self) -> bool:
        if self.selections is None or len(self.selections) < 2:
            return False

        for selection in self.selections:
            if not selection.reference_selection:
                return True
        return False

    def _build_selection_mask(self) -> np.ndarray | None:
        if not self.selections:
            return None

        # Make a new numpy array that matches the shape of the pixmap
        selection_mask = np.zeros((self.current_layer.pixmap.height(), self.current_layer.pixmap.width()), dtype=np.uint8)

        # Combine all selections into a single mask
        for selection in self.selections:
            if selection.reference_selection:
                continue
            feathered = feather_mask(selection.mask, selection.feather_radius)
            selection_mask = np.maximum(selection_mask, feathered)
        return selection_mask

    def initialise_services(self):
        self.ddcolor_colouriser = DDColorColouriser(
            input_file_path = self.settings.value("colouriser_shared_file_path", "") + "/ddcolor/input/",
            output_file_path = self.settings.value("colouriser_shared_file_path", "") + "/ddcolor/output/",
            hostname=self.settings.value("ddcolor_host", "localhost"),
            port=int(self.settings.value("ddcolor_port", DEFAULT_DDCOLOR_PORT)),
        )
        if not self.ddcolor_colouriser.health_check():
            logger.error("DDColor Colouriser service is not running or unreachable.")
            QMessageBox.warning(self, "Docker Error", "DDColor Colouriser service is not running or unreachable.")
        else:
            logger.info("DDColor Colouriser service is reachable.")

        self.deoldify_colouriser = DeOldifyColouriser(
            input_file_path = self.settings.value("colouriser_shared_file_path", "") + "/deoldify/input/",
            output_file_path = self.settings.value("colouriser_shared_file_path", "") + "/deoldify/output/",
            hostname=self.settings.value("deoldify_host", "localhost"),
            port=int(self.settings.value("deoldify_port", DEFAULT_DEOLDIFY_PORT)),
        )
        if not self.deoldify_colouriser.health_check():
            logger.error("DeOldify Colouriser service is not running or unreachable.")
            QMessageBox.warning(self, "Docker Error", "DeOldify Colouriser service is not running or unreachable.")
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

    def _start_status_server(self, host: str = "0.0.0.0", port: int = STATUS_SERVER_PORT):
        Thread(
            target=lambda: status_app.run(
                host=host, port=int(port), debug=False, use_reloader=False
            ),
            daemon=True,
            name="status-flask",
        ).start()


if __name__ == "__main__":
    QApplication.setOrganizationName("Chromatify")
    QApplication.setApplicationName("Chromatify")

    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon("assets/icons/chromatify.png"))

    # Create and show main window
    window = Chromatify()
    window.show()

    sys.exit(app.exec())
