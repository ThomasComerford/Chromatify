from __future__ import annotations

import numpy as np
from PIL import Image, ImageEnhance, ImageQt
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPixmap, QImage
from PyQt6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)


class ImageLayer:
    def __init__(self, name: str, pixmap: QPixmap, parent: 'ImageLayer' | None = None):
        self.name = name
        self.pixmap = pixmap
        self.parent = parent
        self.image_rgb = np.array(Image.fromqpixmap(pixmap).convert("RGB"))
        self.visible = True
        self.opacity = 100
        self.saturation = 100
        self.child_layer_count = 0
        self.mask = None
        self.locked = False
        self.tree_item: QTreeWidgetItem | None = None
        self.visibility_checkbox: QCheckBox | None = None


    def add_to_tree(self, tree: QTreeWidget) -> QTreeWidgetItem:
        item = QTreeWidgetItem(["", self.name, f"{self.saturation}%", f"{self.opacity}%"])

        visibility = QCheckBox()
        visibility.setChecked(self.visible)
        visibility.toggled.connect(self._on_visibility_toggled)

        visibility_cell = QWidget()
        visibility_layout = QHBoxLayout(visibility_cell)
        visibility_layout.setContentsMargins(0, 0, 0, 0)
        visibility_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        visibility_layout.addWidget(visibility)

        if self.locked:
            item.setForeground(1, QColor("gray"))
            item.setForeground(2, QColor("gray"))
            item.setForeground(3, QColor("gray"))
            visibility.setEnabled(False)

        item.setTextAlignment(2, Qt.AlignmentFlag.AlignCenter)
        item.setTextAlignment(3, Qt.AlignmentFlag.AlignCenter)

        tree.addTopLevelItem(item)
        tree.setItemWidget(item, 0, visibility_cell)

        self.tree_item = item
        self.visibility_checkbox = visibility
        return item


    def _on_visibility_toggled(self, checked: bool) -> None:
        self.visible = checked


    def render_layer_saturation(self) -> QPixmap:
        if self.saturation == 100:
            return self.pixmap

        # Convert the pixmap to a PIL image
        pil = Image.fromqpixmap(self.pixmap).convert("RGBA")

        # Split into RGBA channels
        r, g, b, a = pil.split()

        # Merge into RGB
        rgb = Image.merge("RGB", (r, g, b))

        # Do saturation adjustment
        rgb = ImageEnhance.Color(rgb).enhance(self.saturation / 100.0)

        # Merge back into RGBA and return as QPixmap
        r, g, b = rgb.split()
        out = Image.merge("RGBA", (r, g, b, a))
        return QPixmap.fromImage(ImageQt.ImageQt(out))

