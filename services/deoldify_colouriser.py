import os
import time
import requests

from services.colouriser import Colouriser

from PyQt6.QtGui import QPixmap

from logging import getLogger
logger = getLogger("Chromatify")

TIMEOUT = 30


class DeOldifyColouriser(Colouriser):
    def __init__(self, input_file_path: str, output_file_path: str,hostname: str = "localhost", port: int = 5003):
        super().__init__("DeOldify", input_file_path, output_file_path, hostname, port)


    def colourise(self, pixmap: QPixmap, model_name: str, render_factor: int, post_process: bool = True) -> QPixmap:

        input_file = self.input_file_path + "deoldify.png"

        logger.info(f"Saving input file to {input_file}")
        pixmap.save(input_file)

        # Delete the output file if it exists
        output_file = self.output_file_path + "deoldify.png"
        if os.path.exists(output_file):
            os.remove(output_file)


        if not self.call_colourise_endpoint("deoldify.png", "deoldify.png", model_name, render_factor, post_process):
            raise Exception(f"Failed to colourise image with {self.name}")

        # Wait for the output file to be created, or some time limit passes
        start_time = time.time()
        while not os.path.exists(output_file):
            if time.time() - start_time > TIMEOUT:
                raise Exception("Timeout waiting for output file")
            time.sleep(0.1)

        # Load the result
        colour_pixmap = QPixmap(output_file)
        if colour_pixmap.isNull():
            raise RuntimeError(f"Failed to load colourised image: {output_file}")

        return colour_pixmap


    def call_colourise_endpoint(self, source_file: str, output_file: str, model_name: str, render_factor: int, post_process: bool = True):
        response = requests.post(f"http://{self.hostname}:{self.port}/colourise", json={
            "source_file": source_file,
            "model_name": model_name,
            "render_factor": render_factor,
            "post_process": post_process,
        })
        return response.status_code == 200


