from PyQt6.QtWidgets import QMainWindow
from PyQt6.QtGui import QPixmap
from model.image_layer import ImageLayer


class ColourisationPanel(QMainWindow):
    
    def __init__(self, parent=None):
        super().__init__(parent)

    def save_new_layer(self, layer_name: str, pixmap: QPixmap) -> None:
        if self.last_result_pixmap is not None:

            # Create new image layer
            layer = ImageLayer(layer_name, pixmap)
            self.parent.image_layers.append(layer)
            self.parent.current_layer = layer

            # Add new image layer to layer tree
            layer.add_to_tree(self.parent.image_editor.control_panel.layer_tree)

            # Select the new layer in the layer tree
            self.parent.image_editor.control_panel.layer_tree.setCurrentItem(layer.tree_item)

            # Close the panel
            self.close()

            # Display the new layer
            self.parent.display_current_layer()


    def showEvent(self, event):
        super().showEvent(event)
        self.image_view.fit_image()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.image_view.fit_image()
