from PyQt6.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QSlider,
    QStyle,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from model.zoom_model import ZoomModel
from ui.resettable_slider import ResettableSlider
from ui.zoom_control_widget import ZoomControlWidget


FEATHER_SCALE_FACTOR = 200
FEATHER_MIN_IMAGE_SIZE = 300


class ControlPanel(QWidget):
    open_requested = pyqtSignal()
    save_requested = pyqtSignal()
    show_preview_pressed = pyqtSignal()
    show_preview_released = pyqtSignal()
    move_layer_up_requested = pyqtSignal(QTreeWidgetItem)
    move_layer_down_requested = pyqtSignal(QTreeWidgetItem)
    colourise_with_ddcolor_requested = pyqtSignal()
    colourise_with_deoldify_requested = pyqtSignal()
    colour_correction_requested = pyqtSignal()
    layer_list_item_clicked = pyqtSignal(QTreeWidgetItem)
    delete_layer_list_item_requested = pyqtSignal(QTreeWidgetItem)
    selection_list_item_clicked = pyqtSignal(QListWidgetItem)
    delete_selection_list_item_requested = pyqtSignal(QListWidgetItem)
    create_layer_from_selections_requested = pyqtSignal()
    saturation_value_changed = pyqtSignal(int)
    opacity_value_changed = pyqtSignal(int)
    feather_value_changed = pyqtSignal(int)
    global_checkbox_toggled = pyqtSignal(bool)


    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(320)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 0, 8, 4)
        layout.setSpacing(8)

        self.opacity_icon = QIcon("assets/icons/opacity.png")
        self.saturation_icon = QIcon("assets/icons/saturation.png")

        # Add thumbnail view for image
        self.thumbnail_view = QGraphicsView()
        self.thumbnail_view.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.thumbnail_view.setInteractive(False)
        self.thumbnail_view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.thumbnail_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.thumbnail_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumbnail_view.setFixedHeight(280)

        self.thumbnail_scene = QGraphicsScene(self.thumbnail_view)
        self.thumbnail_view.setScene(self.thumbnail_scene)
        self.thumbnail_pixmap_item: QGraphicsPixmapItem | None = None
        self.thumbnail_view.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.thumbnail_view.setBackgroundBrush(Qt.GlobalColor.black)
        self._fitting_thumbnail = False

        # Set size policy to expand horizontally but not vertically
        self.thumbnail_view.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        layout.addWidget(self.thumbnail_view)


        # Set up zoom model and widget
        self.zoom_model = ZoomModel()
        self.zoom_control_widget = ZoomControlWidget(self.zoom_model)
        layout.addWidget(self.zoom_control_widget)

        # Add group for selections area
        selections_group = QGroupBox("Selections")
        selections_group.setLayout(QVBoxLayout())

        # Add list for managing selections
        self.selections_list = QListWidget()
        self.selections_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.selections_list.itemClicked.connect(self.selection_list_item_clicked.emit)
        self.selections_list.itemDoubleClicked.connect(self.selection_list_item_clicked.emit)
        selections_group.layout().addWidget(self.selections_list)

        # Add label for active selection
        self.pending_selection_label = QLabel("")
        selections_group.layout().addWidget(self.pending_selection_label)


        feather_controls_layout = QHBoxLayout()
        feather_controls_layout.addSpacing(4)
        self.feather_label = QLabel("Feather: ")
        self.feather_label.setToolTip("Feather radius for the selection")
        self.feather_label.setEnabled(False)
        feather_controls_layout.addWidget(self.feather_label)

        self.feather_slider = QSlider(Qt.Orientation.Horizontal)
        self.feather_slider.setRange(0, 10)
        self.feather_slider.setValue(5)
        self.feather_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.feather_slider.setEnabled(False)
        self.feather_slider.setToolTip("Feather radius for the selection")
        self.feather_slider.valueChanged.connect(self.feather_value_changed.emit)
        feather_controls_layout.addWidget(self.feather_slider)

        self.global_checkbox = QCheckBox()
        self.global_checkbox.setChecked(False)
        self.global_checkbox.setEnabled(False)
        self.global_checkbox.setToolTip("Apply to all selections")
        self.global_checkbox.stateChanged.connect(self.global_checkbox_toggled.emit)
        feather_controls_layout.addWidget(self.global_checkbox)

        self.global_label = QLabel("Global")
        self.global_label.setToolTip("Apply to all selections")
        self.global_label.setEnabled(False)
        feather_controls_layout.addWidget(self.global_label)
        feather_controls_layout.setStretchFactor(self.feather_slider, 1)
        feather_controls_layout.addSpacing(6)
        selections_group.layout().addLayout(feather_controls_layout)

        selections_button_layout = QHBoxLayout()

        # Add button for create new layer from selection
        self.create_layer_from_selections_button = QPushButton("Create layer")
        self.create_layer_from_selections_button.clicked.connect(self.create_layer_from_selections_requested.emit)
        self.create_layer_from_selections_button.setEnabled(False)
        selections_button_layout.addWidget(self.create_layer_from_selections_button)

        # Add delete selection button
        self.delete_selection_button = QPushButton("Delete selection")
        self.delete_selection_button.clicked.connect(self._emit_delete_selection)
        self.delete_selection_button.setEnabled(False)
        selections_button_layout.addWidget(self.delete_selection_button)
        selections_group.layout().addLayout(selections_button_layout)

        layout.addWidget(selections_group)


        # Add group for colourisation controls
        colour_group = QGroupBox("Colour")
        colour_buttons_layout = QHBoxLayout()

        # Add button for Colourise with DDColor
        self.colourise_ddcolor_button = QPushButton("DDColor")
        self.colourise_ddcolor_button.setEnabled(False)
        self.colourise_ddcolor_button.clicked.connect(self.colourise_with_ddcolor_requested.emit)
        colour_buttons_layout.addWidget(self.colourise_ddcolor_button)

        # Add button for Colourise with DeOldify
        self.colourise_deoldify_button = QPushButton("DeOldify")
        self.colourise_deoldify_button.setEnabled(False)
        self.colourise_deoldify_button.clicked.connect(self.colourise_with_deoldify_requested.emit)
        colour_buttons_layout.addWidget(self.colourise_deoldify_button)

        self.colour_correction_button = QPushButton("Colour correction")
        self.colour_correction_button.setEnabled(False)
        self.colour_correction_button.clicked.connect(self.colour_correction_requested.emit)
        colour_buttons_layout.addWidget(self.colour_correction_button)

        colour_group.setLayout(colour_buttons_layout)
        layout.addWidget(colour_group)

        # Add group for layers
        layers_group = QGroupBox("Layers")
        layers_group.setLayout(QVBoxLayout())

        # Add tree control for layers
        self.layer_tree = QTreeWidget()
        self.layer_tree.setColumnCount(4)
        self.layer_tree.setHeaderLabels(["👁️", "Name", "", ""])
        self.layer_tree.setRootIsDecorated(False)
        self.layer_tree.setAlternatingRowColors(True)
        self.layer_tree.itemClicked.connect(self.layer_list_item_clicked.emit)

        header_item = self.layer_tree.headerItem()
        header_item.setIcon(2, self.saturation_icon)
        header_item.setIcon(3, self.opacity_icon)

        header = self.layer_tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.layer_tree.setColumnWidth(0, 28)
        self.layer_tree.setColumnWidth(2, 45)
        self.layer_tree.setColumnWidth(3, 45)

        # Add action buttons for layers
        layer_actions = QHBoxLayout()
        layer_actions.setSpacing(4)

        self.show_preview_button = QPushButton("Show Preview")
        self.show_preview_button.setToolTip("Show preview of the final image")
        self.show_preview_button.pressed.connect(self.show_preview_pressed.emit)
        self.show_preview_button.released.connect(self.show_preview_released.emit)
        self.show_preview_button.setEnabled(False)
        layer_actions.addWidget(self.show_preview_button)

        self.layer_up_button = QPushButton()
        self.layer_up_button.setToolTip("Move selected layer up")
        self.layer_up_button.clicked.connect(
            self._emit_move_layer_up
        )
        self.layer_up_button.setEnabled(False)
        self.layer_up_button.setIcon(self.layer_up_button.style().standardIcon(QStyle.StandardPixmap.SP_ArrowUp))
        layer_actions.addWidget(self.layer_up_button)

        self.layer_down_button = QPushButton()
        self.layer_down_button.setToolTip("Move selected layer down")
        self.layer_down_button.clicked.connect(
            self._emit_move_layer_down
        )
        self.layer_down_button.setEnabled(False)
        self.layer_down_button.setIcon(self.layer_down_button.style().standardIcon(QStyle.StandardPixmap.SP_ArrowDown))
        layer_actions.addWidget(self.layer_down_button)

        self.delete_layer_button = QPushButton()
        self.delete_layer_button.setToolTip("Delete selected layer")
        self.delete_layer_button.clicked.connect(self._emit_delete_layer)
        self.delete_layer_button.setEnabled(False)
        self.delete_layer_button.setIcon(self.delete_layer_button.style().standardIcon(QStyle.StandardPixmap.SP_DialogDiscardButton))
        layer_actions.addWidget(self.delete_layer_button)
        layer_actions.addStretch(1)

        layers_group.layout().addLayout(layer_actions)
        layers_group.layout().addWidget(self.layer_tree)

        # Saturation and opacity sliders
        self.saturation_label = self._icon_to_label(QIcon("assets/icons/saturation.png"))
        self.saturation_label.setToolTip("Saturation")
        self.saturation_label.setEnabled(False)

        self.saturation_slider = ResettableSlider(default_value=100, orientation=Qt.Orientation.Horizontal)
        self.saturation_slider.setRange(0, 200)
        self.saturation_slider.setValue(100)
        self.saturation_slider.setToolTip("Saturation")
        self.saturation_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.saturation_slider.setTickInterval(25)
        self.saturation_slider.setEnabled(False)
        self.saturation_slider.valueChanged.connect(self.saturation_value_changed.emit)

        self.opacity_label = self._icon_to_label(QIcon("assets/icons/opacity.png"))
        self.opacity_label.setToolTip("Opacity")
        self.opacity_label.setEnabled(False)

        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.setValue(100)
        self.opacity_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.opacity_slider.setToolTip("Opacity")
        self.opacity_slider.setEnabled(False)
        self.opacity_slider.valueChanged.connect(self.opacity_value_changed.emit)

        layer_effect_controls = QHBoxLayout()
        layer_effect_controls.addWidget(self.saturation_label)
        layer_effect_controls.addWidget(self.saturation_slider)
        layer_effect_controls.addSpacing(4)
        layer_effect_controls.addWidget(self.opacity_label)
        layer_effect_controls.addWidget(self.opacity_slider)
        layers_group.layout().addLayout(layer_effect_controls)

        layout.addWidget(layers_group)

        # Bottom row of buttons
        button_row = QHBoxLayout()
        button_row.setSpacing(8)

        self.open_button = QPushButton("Open")
        self.open_button.clicked.connect(self.open_requested.emit)
        button_row.addWidget(self.open_button)

        self.save_button = QPushButton("Save")
        self.save_button.clicked.connect(self.save_requested.emit)
        self.save_button.setEnabled(False)
        button_row.addWidget(self.save_button)

        layout.addLayout(button_row)

    def _emit_delete_selection(self) -> None:
        item = self.selections_list.currentItem()
        if item is not None:
            self.delete_selection_list_item_requested.emit(item)

    def _emit_move_layer_up(self) -> None:
        item = self.layer_tree.currentItem()
        if item is not None:
            self.move_layer_up_requested.emit(item)

    def _emit_move_layer_down(self) -> None:
        item = self.layer_tree.currentItem()
        if item is not None:
            self.move_layer_down_requested.emit(item)

    def _emit_delete_layer(self) -> None:
        item = self.layer_tree.currentItem()
        if item is not None:
            self.delete_layer_list_item_requested.emit(item)

    def set_thumbnail_pixmap(self, pixmap: QPixmap) -> None:
        self.thumbnail_scene.clear()
        self.thumbnail_pixmap_item = self.thumbnail_scene.addPixmap(pixmap)
        self.thumbnail_scene.setSceneRect(QRectF(pixmap.rect()))

        # Defer the fit to after the layout has settled
        QTimer.singleShot(0, self.fit_thumbnail)

    def fit_thumbnail(self) -> None:
        if self.thumbnail_pixmap_item is None or self._fitting_thumbnail:
            return

        viewport = self.thumbnail_view.viewport()
        if viewport.width() <= 0 or viewport.height() <= 0:
            return

        self._fitting_thumbnail = True
        try:
            self.thumbnail_view.resetTransform()
            self.thumbnail_view.fitInView(
                self.thumbnail_scene.sceneRect(),
                Qt.AspectRatioMode.KeepAspectRatio,
            )
        finally:
            self._fitting_thumbnail = False

    def _icon_to_label(self, icon: QIcon, size: int = 16) -> QLabel:
        # Build QLabel from an icon
        label = QLabel()
        label.setPixmap(icon.pixmap(size, size))
        label.setFixedSize(size, size)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return label

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_thumbnail()

    def configure_feather_slider(self, image_dimension: int) -> None:
        if image_dimension is None:
            return

        if image_dimension <= FEATHER_MIN_IMAGE_SIZE:
            # If the image is too small, set the feather slider to 0
            max_radius = 0
        else:
            # Set this to an appropriate value for the image
            max_radius = image_dimension // FEATHER_SCALE_FACTOR

        self.feather_slider.setValue(0)
        self.feather_slider.setRange(0, max_radius)
        self.feather_slider.setTickInterval(max_radius // 8)
