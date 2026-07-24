from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget


class BusyOverlay(QWidget):
    """
    Overlay to display when the application is busy
    """
    def __init__(self, parent: QWidget):
        super().__init__(parent)

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("busyOverlay")
        self.setStyleSheet(
            "#busyOverlay { background-color: rgba(0, 0, 0, 160); }"
            "QLabel { color: white; font-size: 14px; }"
        )

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.message = QLabel("Processing…")
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedWidth(260)
        self.progress.setTextVisible(False)

        layout.addWidget(self.message)
        layout.addWidget(self.progress, alignment=Qt.AlignmentFlag.AlignCenter)

        self.hide()

        parent.installEventFilter(self)
        self._sync_geometry()

    def set_busy(self, busy: bool, message: str = "") -> None:
        if busy:
            if message:
                self.message.setText(message)
            self._sync_geometry()
            self.raise_()
            self.show()
            self.setFocus()
        else:
            self.hide()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.parent() and event.type() == QEvent.Type.Resize:
            self._sync_geometry()
        return super().eventFilter(watched, event)

    def _sync_geometry(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())