import math

from PyQt6.QtCore import QRect
from PyQt6.QtGui import QPixmap


DEFAULT_CONTEXT_PERCENT = 20
MAX_CONTEXT_PERCENT = 60


class ImageContextCalculator:
    """
    Calculate the context expansion for a selection rectangle.
    The selection can grown unevenly but must not leave the bounds of the image.
    """

    def __init__(self, pixmap: QPixmap, selection: QRect):
        # Reject invalid args
        if pixmap.isNull():
            raise ValueError("Invalid pixmap")
        if selection.isEmpty():
            raise ValueError("Selection must be non-empty")

        # Ensure selection is valid
        image_rect = QRect(0, 0, pixmap.width(), pixmap.height())
        intersection = selection.intersected(image_rect)
        if intersection.isEmpty():
            raise ValueError("Selection does not intersect the image")

        self._pixmap = pixmap
        self._selection = intersection
        self._image_rect = image_rect

        # Calculate available space on all sides
        self._left_available   = intersection.left() - image_rect.left()
        self._top_available    = intersection.top()  - image_rect.top()
        self._right_available  = image_rect.right()  - intersection.right()
        self._bottom_available = image_rect.bottom() - intersection.bottom()

    @property
    def selection(self) -> QRect:
        return QRect(self._selection)

    @property
    def can_expand(self) -> bool:
        return self.max_context_increase() > 0

    def pixmap_at(self, percent: int) -> QPixmap:
        # Return a copy of the pixmap using the expanded rectangle for the given percent
        return self._pixmap.copy(self.expanded_rect(percent))

    def max_context_increase(self) -> int:
        return min(MAX_CONTEXT_PERCENT, self._largest_expansion())

    def _clamp_percent(self, percent: int) -> int:
        return max(0, min(int(percent), self.max_context_increase()))

    def initial_context_increase(self) -> int:
        # Use default value, or maximum available if that's smaller
        return min(DEFAULT_CONTEXT_PERCENT, self.max_context_increase())

    def expanded_rect(self, percent: int) -> QRect:
        # Ensure that percent is within the valid range
        percent = self._clamp_percent(percent)

        # Calculate the padding on each side
        pad_x = int(round(self._selection.width() * percent / 100.0))
        pad_y = int(round(self._selection.height() * percent / 100.0))

        # Calculate the expanded rectangle
        left =   self._selection.left()   - min(pad_x, self._left_available)
        top =    self._selection.top()    - min(pad_y, self._top_available)
        right =  self._selection.right()  + min(pad_x, self._right_available)
        bottom = self._selection.bottom() + min(pad_y, self._bottom_available)

        return QRect(left, top, right - left + 1, bottom - top + 1)

    def _largest_expansion(self) -> int:
        width = self._selection.width()
        height = self._selection.height()
        if width <= 0 or height <= 0:
            return 0

        # Calculate available space on all sides as a percentage of the selection width/height
        needed: list[float] = []
        if self._left_available > 0:
            needed.append(self._left_available / width)
        if self._right_available > 0:
            needed.append(self._right_available / width)
        if self._top_available > 0:
            needed.append(self._top_available / height)
        if self._bottom_available > 0:
            needed.append(self._bottom_available / height)

        if not needed:
            return 0

        # Return the largest percentage found
        return max(1, math.ceil(max(needed) * 100.0))
