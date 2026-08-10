from logging import getLogger

from PyQt6.QtCore import QObject, pyqtSignal

SCALE_100 = 1.0
SCALE_200 = 2.0


logger = getLogger("Chromatify")

class ZoomModel(QObject):
    """
    Model for the zoom level of the image
    """
    zoomChanged = pyqtSignal(float)
    stateChanged = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._image_size: tuple[int, int] | None = None
        self._viewport_size: tuple[int, int] | None = None
        self._stops: list[float | None] = []
        self._index = 0
        self._anchored_to_fit = True

    def set_image_size(self, width: int, height: int) -> None:
        self._image_size = (width, height)
        self._rebuild_stops()

    def set_viewport_size(self, width: int, height: int) -> None:
        self._viewport_size = (width, height)
        self._rebuild_stops()

    def reset(self) -> None:
        self._image_size = None
        self._viewport_size = None
        self._stops = []
        self._index = 0
        self._anchored_to_fit = True
        self.stateChanged.emit()

    @property
    def stop_count(self) -> int:
        return len(self._stops)

    @property
    def index(self) -> int:
        return self._index

    @property
    def anchored_to_fit(self) -> bool:
        return self._anchored_to_fit

    def fit_scale(self) -> float:
        if self._image_size is None or self._viewport_size is None:
            return 1.0

        image_w, image_h = self._image_size
        view_w, view_h = self._viewport_size

        # Return 1.0 if anything is less than or equal to 0
        if min(image_w, image_h, view_w, view_h) <= 0:
            return 1.0

        # Return minimum of the width and height ratios
        result = min(view_w / image_w, view_h / image_h)
        #logger.debug(f"Fit scale: {result}")
        return result

    def _should_start_at_fit(self) -> bool:
        image_w, image_h = self._image_size
        view_w, view_h = self._viewport_size

        # Should choose fit if image is larger than the view
        if image_w > view_w or image_h > view_h:
            return True

        # Avoid using fit at first unless the image uses less than half of the viewport
        area_ratio = (image_w * image_h) / (view_w * view_h)
        return area_ratio < 0.5

    def effective_scale(self) -> float:
        if self._anchored_to_fit:
            return self.fit_scale()
        return self._stops[self._index]

    def magnification_text(self) -> str:
        if self._anchored_to_fit:
            return "Fit image"
        return f"{round(self._stops[self._index] * 100)}%"

    def set_index(self, index: int) -> None:
        if not self._stops:
            return

        # Clamp this
        index = max(0, min(index, len(self._stops) - 1))
        if index == self._index:
            return

        self._index = index
        self._anchored_to_fit = self._stops[index] is None
        # Notify
        self.zoomChanged.emit(self.effective_scale())
        self.stateChanged.emit()

    def step(self, direction: int) -> None:
        if self._stops:
            self.set_index(self._index + direction)

    def _rebuild_stops(self) -> None:
        if self._image_size is None or self._viewport_size is None:
            self._stops = []
            self._index = 0
            self._anchored_to_fit = True
            self.stateChanged.emit()
            return

        is_initial_state = not self._stops
        previous_scale = None if self._anchored_to_fit else self._stops[self._index]

        # Build the stops, based on fit scale
        fit = self.fit_scale()
        if fit < SCALE_100:
            self._stops = [None, SCALE_100, SCALE_200]
        elif fit < SCALE_200:
            self._stops = [SCALE_100, None, SCALE_200]
        else:
            self._stops = [SCALE_100, SCALE_200, None]

        # Figure out index and anchored to fit
        if is_initial_state:
            if self._should_start_at_fit():
                self._index = self._stops.index(None)
                self._anchored_to_fit = True
            else:
                self._index = self._stops.index(SCALE_100)
                self._anchored_to_fit = False
        elif previous_scale is None:
            # If the previous scale was None, set the index to the index of the None stop
            self._index = self._stops.index(None)
            self._anchored_to_fit = True
        elif previous_scale in self._stops:
            # If the previous scale was in the stops, set the index to that of the previous scale
            self._index = self._stops.index(previous_scale)
            self._anchored_to_fit = False
        else:            
            self._index = min(self._index, len(self._stops) - 1)
            self._anchored_to_fit = self._stops[self._index] is None

        # Notify
        self.stateChanged.emit()
        self.zoomChanged.emit(self.effective_scale())
