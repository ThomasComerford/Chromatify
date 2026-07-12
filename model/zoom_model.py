from PyQt6.QtCore import QObject, pyqtSignal



class ZoomModel(QObject):
    zoomChanged = pyqtSignal(float)
    stateChanged = pyqtSignal()

    def __init__(self, steps: list[float]):
        super().__init__()
        self.fixed_steps = sorted(steps)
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
        if min(image_w, image_h, view_w, view_h) <= 0:
            return 1.0
        return min(view_w / image_w, view_h / image_h)


    def effective_scale(self) -> float:
        if self._anchored_to_fit:
            return self.fit_scale()
        scale = self._stops[self._index]
        if scale is None:
            return self.fit_scale()
        return scale


    def magnification_text(self) -> str:
        if self._anchored_to_fit:
            return "Fit image"
        scale = self._stops[self._index]
        if scale is None:
            return "Fit image"
        return f"{round(scale * 100)}%"


    def set_index(self, index: int) -> None:
        if not self._stops:
            return
        index = max(0, min(index, len(self._stops) - 1))
        if index == self._index and not self._selection_changed(index):
            return
        self._index = index
        self._anchored_to_fit = self._stops[index] is None
        self.zoomChanged.emit(self.effective_scale())
        self.stateChanged.emit()


    def step(self, direction: int) -> None:
        # Call set_index, with a direction
        if not self._stops:
            return
        self.set_index(self._index + direction)


    def snap_to_fit(self) -> None:
        if None not in self._stops:
            return
        self.set_index(self._stops.index(None))


    def _selection_changed(self, index: int) -> bool:
        anchored_to_fit = self._stops[index] is None
        return anchored_to_fit != self._anchored_to_fit


    def _rebuild_stops(self) -> None:
        selected_scale: float | None = None
        if self._stops and not self._anchored_to_fit:
            selected_scale = self._stops[self._index]

        if not self.fixed_steps:
            self._stops = [None]
        else:
            fit = self.fit_scale()
            stops: list[float | None] = []
            fit_inserted = False

            for step in self.fixed_steps:
                if not fit_inserted and fit < step:
                    stops.append(None)
                    fit_inserted = True
                stops.append(step)
            if not fit_inserted:
                stops.append(None)
            self._stops = stops

        if self._anchored_to_fit and None in self._stops:
            self._index = self._stops.index(None)
        elif selected_scale is not None and selected_scale in self._stops:
            self._index = self._stops.index(selected_scale)
            self._anchored_to_fit = False
        else:
            self._index = max(0, min(self._index, len(self._stops) - 1))
            self._anchored_to_fit = self._stops[self._index] is None

        self.stateChanged.emit()
        if self._image_size is not None:
            self.zoomChanged.emit(self.effective_scale())

