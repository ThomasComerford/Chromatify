from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget
from PyQt6.QtWidgets import QStyle
from PyQt6.QtWidgets import QVBoxLayout
from PyQt6.QtWidgets import QHBoxLayout
from PyQt6.QtWidgets import QPushButton
from PyQt6.QtWidgets import QSizePolicy
from PyQt6.QtWidgets import QGraphicsView
from PyQt6.QtWidgets import QTreeWidget
from PyQt6.QtWidgets import QHeaderView
from PyQt6.QtWidgets import QSlider
from PyQt6.QtWidgets import QLabel
from PyQt6.QtWidgets import QTreeWidgetItem

from ui.image_graphics_view import ImageGraphicsView
from model.zoom_model import ZoomModel
from ui.zoom_control_widget import ZoomControlWidget


class ControlPanel(QWidget):
    open_requested = pyqtSignal()
    save_requested = pyqtSignal()
    new_layer_requested = pyqtSignal()
    move_layer_up_requested = pyqtSignal()
    move_layer_down_requested = pyqtSignal()
    delete_layer_requested = pyqtSignal()


    def __init__(self, parent=None):
        super().__init__(parent)

        self.setMinimumWidth(200)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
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



        # Add action buttons for layers
        layer_actions = QHBoxLayout()
        layer_actions.setSpacing(8)

        self.new_layer_button = QPushButton("New")
        self.new_layer_button.setToolTip("Create a new layer")
        self.new_layer_button.clicked.connect(self.new_layer_requested.emit)
        self.new_layer_button.setEnabled(False)
        layer_actions.addWidget(self.new_layer_button)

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
        layout.addLayout(layer_actions)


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

        layout.addWidget(self.layer_tree, stretch=1)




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




