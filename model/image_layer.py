from __future__ import annotations

from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QTreeWidget
from PyQt6.QtWidgets import QTreeWidgetItem
from PyQt6.QtWidgets import QCheckBox
from PyQt6.QtWidgets import QWidget
from PyQt6.QtWidgets import QHBoxLayout
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QSpinBox
from PyQt6.QtCore import Qt

import numpy as np
from PIL import Image


class ImageLayer:
    def __init__(self, name: str, pixmap: QPixmap, parent: 'ImageLayer' | None = None):
        self.name = name
        self.pixmap = pixmap
        self.parent = parent
        self.image_rgb = np.array(Image.fromqpixmap(pixmap).convert("RGB"))
        self.visible = True
        self.opacity = 100
        self.child_layer_count = 0
        self.mask = None
        self.locked = False
        self.tree_item: QTreeWidgetItem | None = None
        self.visibility_checkbox: QCheckBox | None = None
        self.opacity_spinbox: QSpinBox | None = None

    def add_to_tree(self, tree: QTreeWidget) -> QTreeWidgetItem:
        item = QTreeWidgetItem(["", self.name, ""])

        visibility = QCheckBox()
        visibility.setChecked(self.visible)
        visibility.toggled.connect(self._on_visibility_toggled)

        visibility_cell = QWidget()
        visibility_layout = QHBoxLayout(visibility_cell)
        visibility_layout.setContentsMargins(0, 0, 0, 0)
        visibility_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        visibility_layout.addWidget(visibility)

        opacity = QSpinBox()
        opacity.setRange(0, 100)
        opacity.setValue(self.opacity)
        opacity.setSingleStep(1)
        opacity.setSuffix("%")
        opacity.valueChanged.connect(self._on_opacity_changed)

        if self.locked:
            item.setForeground(1, QColor("gray"))
            visibility.setEnabled(False)
            opacity.setEnabled(False)

        tree.addTopLevelItem(item)
        tree.setItemWidget(item, 0, visibility_cell)
        tree.setItemWidget(item, 2, opacity)

        self.tree_item = item
        self.visibility_checkbox = visibility
        self.opacity_spinbox = opacity

        return item


    def _on_visibility_toggled(self, checked: bool) -> None:
        self.visible = checked
    
    def _on_opacity_changed(self, value: int) -> None:
        self.opacity = value
