import requests
import time
import os

from services.image_utils import letterbox_pixmap, merge_pixmap_l_with_ab
from services.colouriser import Colouriser
from PyQt6.QtGui import QPixmap, QColor
from PyQt6.QtCore import Qt

from logging import getLogger

logger = getLogger("Chromatify")

IMAGE_WIDTH = 512
IMAGE_HEIGHT = 512
TIMEOUT = 30


class DDColorColouriser(Colouriser):
    def __init__(self, input_file_path: str, output_file_path: str,hostname: str = "localhost", port: int = 5001):
        super().__init__("DDColor", input_file_path, output_file_path, hostname, port)


    def colourise(self, pixmap: QPixmap, model_name: str, scale_image: bool = True, background: QColor | Qt.GlobalColor = Qt.GlobalColor.black) -> QPixmap:
        input_file = self.input_file_path + "ddcolor.png"

        if scale_image:
            new_pixmap = letterbox_pixmap(pixmap, IMAGE_WIDTH, IMAGE_HEIGHT, background)
        else:
            size = max(pixmap.width(), pixmap.height())
            logger.debug(f"Scaling image to {size}x{size}")
            new_pixmap = letterbox_pixmap(pixmap, size, size, background)

        logger.info(f"Saving input file to {input_file}")
        new_pixmap.save(input_file)

        output_file = self.output_file_path + "ddcolor.png"
        if os.path.exists(output_file):
            os.remove(output_file)

        if not self.call_colourise_endpoint("ddcolor.png", "ddcolor.png", model_name):
            raise Exception(f"Failed to colourise image with {self.name}")

        # Wait for the output file to be created, or some time limit passes
        start_time = time.time()
        while not os.path.exists(output_file):
            if time.time() - start_time > TIMEOUT:
                raise Exception("Timeout waiting for output file")
            time.sleep(0.1)

        colour_pixmap = QPixmap(output_file)
        if colour_pixmap.isNull():
            raise RuntimeError(f"Failed to load colourised image: {output_file}")

        return merge_pixmap_l_with_ab(pixmap, colour_pixmap)



    def call_colourise_endpoint(self, source_file: str, output_file: str, model_name: str):
        response = requests.post(f"http://{self.hostname}:{self.port}/colourise", json={
            "source_file": source_file,
            "output_file": output_file,
            "model_name": model_name
        })
        return response.status_code == 200




