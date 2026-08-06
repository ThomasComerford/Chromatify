import os
import time
from logging import getLogger

import requests
from PyQt6.QtGui import QPixmap

from services.colouriser import Colouriser

logger = getLogger("Chromatify")

TIMEOUT = 60


class DDColorColouriser(Colouriser):
    def __init__(self, input_file_path: str, output_file_path: str,hostname: str = "localhost", port: int = 5001):
        super().__init__("DDColor", input_file_path, output_file_path, hostname, port)

    def colourise(self, pixmap: QPixmap, model_name: str) -> QPixmap:
        input_file = self.input_file_path + "ddcolor.png"

        logger.info(f"Saving input file to {input_file}")
        pixmap.save(input_file)

        output_file = self.output_file_path + "ddcolor.png"
        if os.path.exists(output_file):
            os.remove(output_file)

        if not self.call_colourise_endpoint("ddcolor.png", "ddcolor.png", model_name):
            raise RuntimeError(f"Failed to colourise image with {self.name}")

        # Wait for the output file to be created, or some time limit passes
        start_time = time.time()
        while not os.path.exists(output_file):
            if time.time() - start_time > TIMEOUT:
                raise RuntimeError("Timeout waiting for output file")
            time.sleep(0.1)

        colour_pixmap = QPixmap(output_file)
        if colour_pixmap.isNull():
            raise RuntimeError(f"Failed to load colourised image: {output_file}")

        return colour_pixmap

    def call_colourise_endpoint(self, source_file: str, output_file: str, model_name: str):
        response = requests.post(f"http://{self.hostname}:{self.port}/colourise", json={
            "source_file": source_file,
            "output_file": output_file,
            "model_name": model_name
        })
        return response.status_code == 200
