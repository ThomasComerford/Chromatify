from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget, QStyle
from PyQt6.QtWidgets import QVBoxLayout, QHBoxLayout
from PyQt6.QtWidgets import QPushButton, QLabel, QGroupBox
from PyQt6.QtWidgets import QSizePolicy, QGroupBox 
from PyQt6.QtWidgets import QGraphicsView
from PyQt6.QtWidgets import QTreeWidget, QHeaderView, QTreeWidgetItem
from PyQt6.QtWidgets import QListWidget, QListWidgetItem


from ui.image_graphics_view import ImageGraphicsView
from model.zoom_model import ZoomModel
from ui.zoom_control_widget import ZoomControlWidget


class ControlPanel(QWidget):
    open_requested = pyqtSignal()
    save_requested = pyqtSignal()
    show_preview_requested = pyqtSignal()
    move_layer_up_requested = pyqtSignal()
    move_layer_down_requested = pyqtSignal()
    delete_layer_requested = pyqtSignal()
    colourise_with_ddcolor_requested = pyqtSignal()
    colourise_with_deoldify_requested = pyqtSignal()
    selection_list_item_clicked = pyqtSignal(QListWidgetItem)
    delete_selection_list_item_requested = pyqtSignal()
    create_layer_from_selections_requested = pyqtSignal()


    def __init__(self, parent=None):
        super().__init__(parent)

        self.setMinimumWidth(200)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 0, 8, 4)
        layout.setSpacing(8)


        # Add thumbnail view for image
        self.thumbnail_view = ImageGraphicsView()
        self.thumbnail_view.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.thumbnail_view.setFixedHeight(280)

        # Set size policy to expand horizontally but not vertically
        self.thumbnail_view.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        layout.addWidget(self.thumbnail_view)


        # Set up zoom for 100% and 200%
        self.zoom_model = ZoomModel(steps=[1.0, 2.0])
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

        selections_button_layout = QHBoxLayout()

        # Add button for create new layer from selection
        self.create_layer_from_selections_button = QPushButton("New layer from selections")
        self.create_layer_from_selections_button.clicked.connect(self.create_layer_from_selections_requested.emit)
        self.create_layer_from_selections_button.setEnabled(False)
        selections_button_layout.addWidget(self.create_layer_from_selections_button)

        # Add delete selection button
        self.delete_selection_button = QPushButton("Delete selection")
        self.delete_selection_button.clicked.connect(self._on_delete_selection_button_clicked)
        self.delete_selection_button.setEnabled(False)
        selections_button_layout.addWidget(self.delete_selection_button)
        selections_group.layout().addLayout(selections_button_layout)

        layout.addWidget(selections_group)


        # Add group for colourisation controls
        colourisation_group = QGroupBox("Colourisation")
        colourisation_group.setLayout(QHBoxLayout())

        # Add button for Colourise with DDColor
        self.colourise_ddcolor_button = QPushButton("Colourise with DDColor")
        self.colourise_ddcolor_button.clicked.connect(self.colourise_with_ddcolor_requested.emit)
        colourisation_group.layout().addWidget(self.colourise_ddcolor_button)

        # Add button for Colourise with DeOldify
        self.colourise_deoldify_button = QPushButton("Colourise with DeOldify")
        self.colourise_deoldify_button.clicked.connect(self.colourise_with_deoldify_requested.emit)
        colourisation_group.layout().addWidget(self.colourise_deoldify_button)

        layout.addWidget(colourisation_group)

        # Add group for layers
        layers_group = QGroupBox("Layers")
        layers_group.setLayout(QVBoxLayout())

        # Add action buttons for layers
        layer_actions = QHBoxLayout()
        layer_actions.setSpacing(8)

        self.show_preview_button = QPushButton("Show Preview")
        self.show_preview_button.setToolTip("Show preview of the final image")
        self.show_preview_button.clicked.connect(self.show_preview_requested.emit)
        self.show_preview_button.setEnabled(False)
        layer_actions.addWidget(self.show_preview_button)

        self.layer_up_button = QPushButton()
        self.layer_up_button.setToolTip("Move selected layer up")
        self.layer_up_button.clicked.connect(self.move_layer_up_requested.emit)
        self.layer_up_button.setEnabled(False)
        self.layer_up_button.setIcon(self.layer_up_button.style().standardIcon(QStyle.StandardPixmap.SP_ArrowUp))
        layer_actions.addWidget(self.layer_up_button)

        self.layer_down_button = QPushButton()
        self.layer_down_button.setToolTip("Move selected layer down")
        self.layer_down_button.clicked.connect(self.move_layer_down_requested.emit)
        self.layer_down_button.setEnabled(False)
        self.layer_down_button.setIcon(self.layer_down_button.style().standardIcon(QStyle.StandardPixmap.SP_ArrowDown))
        layer_actions.addWidget(self.layer_down_button)

        self.delete_layer_button = QPushButton()
        self.delete_layer_button.setToolTip("Delete selected layer")
        self.delete_layer_button.clicked.connect(self.delete_layer_requested.emit)
        self.delete_layer_button.setEnabled(False)
        self.delete_layer_button.setIcon(self.delete_layer_button.style().standardIcon(QStyle.StandardPixmap.SP_DialogDiscardButton))
        layer_actions.addWidget(self.delete_layer_button)

        layer_actions.addStretch(1)

        layers_group.layout().addLayout(layer_actions)
        #layout.addLayout(layer_actions)


        # Add tree control for layers
        self.layer_tree = QTreeWidget()
        self.layer_tree.setHeaderLabels(["👁️", "Name", "Opacity"])
        self.layer_tree.setRootIsDecorated(False)
        self.layer_tree.setAlternatingRowColors(True)

        self.layer_tree.itemClicked.connect(self.on_layer_item_clicked)

        header = self.layer_tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.layer_tree.setColumnWidth(0, 32)
        self.layer_tree.setColumnWidth(2, 40)

        layers_group.layout().addWidget(self.layer_tree)
        #layout.addWidget(self.layer_tree, stretch=1)

        layout.addWidget(layers_group)


        button_row = QHBoxLayout()
        button_row.setSpacing(8)

        self.open_button = QPushButton("Open")
        self.open_button.clicked.connect(self.open_requested.emit)
        button_row.addWidget(self.open_button)

        self.save_button = QPushButton("Save")
        self.save_button.clicked.connect(self.save_requested.emit)
        button_row.addWidget(self.save_button)

        layout.addLayout(button_row)


    def on_layer_item_clicked(self, item: QTreeWidgetItem):
        
        index = self.layer_tree.indexOfTopLevelItem(item)

        #if index < 0 or index >= len(self.image_layers):

        
        # TODO If the user has switched to a different layer, and a segmenter exists, reset the image set flag
        #if self.segmenter is not None:
        #    self.segmenter.reset_image_set_flag()


    def _on_delete_selection_button_clicked(self, _checked: bool = False):
        self.delete_selection_list_item_requested.emit()




    def _on_create_layer_from_selection_clicked(self, item: QListWidgetItem):
        pass

    def _on_colourise_with_ddcolor(self):
        pass

    def _on_colourise_with_deoldify(self):
        pass
