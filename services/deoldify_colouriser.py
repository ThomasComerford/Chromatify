import os
import time
from logging import getLogger

import requests
from PyQt6.QtGui import QPixmap

from services.colouriser import Colouriser

logger = getLogger("Chromatify")

TIMEOUT = 20


class DeOldifyColouriser(Colouriser):
    def __init__(self, input_file_path: str, output_file_path: str,hostname: str = "localhost", port: int = 5003):
        super().__init__("DeOldify", input_file_path, output_file_path, hostname, port)

    def colourise(self, pixmap: QPixmap, model_name: str, render_factors: list[int], post_process: bool = True):

        input_file = self.input_file_path + "deoldify.png"

        logger.info(f"Saving input file to {input_file}")
        pixmap.save(input_file)

        # Build list of output files
        output_files = []
        for render_factor in render_factors:
            output_files.append(self.output_file_path + f"deoldify_{render_factor}.png")

        # delete files in the output file path
        for output_file in output_files:
            if os.path.exists(output_file):
                os.remove(output_file)

        if not self.call_colourise_endpoint("deoldify.png", model_name, render_factors, post_process):
            raise RuntimeError(f"Failed to batch colourise image with {self.name}")
        
        # Wait for the output files to be created, or some time limit passes
        start_time = time.time()
        while not all(os.path.exists(output_file) for output_file in output_files):
            if time.time() - start_time > TIMEOUT:
                raise RuntimeError("Timeout waiting for output file")
            time.sleep(0.25)

        # Load the results
        colour_pixmaps = {}
        for render_factor in render_factors:
            output_file = self.output_file_path + f"deoldify_{render_factor}.png"
            colour_pixmap = QPixmap(output_file)
            if colour_pixmap.isNull():
                raise RuntimeError(f"Failed to load colourised image: {output_file}")
            colour_pixmaps[render_factor] = colour_pixmap
        return colour_pixmaps


    def call_colourise_endpoint(self, source_file: str, model_name: str, render_factors: list[int], post_process: bool = True):
        response = requests.post(f"http://{self.hostname}:{self.port}/colourise", json={
            "source_file": source_file,
            "model_name": model_name,
            "render_factors": render_factors,
            "post_process": post_process,
        })
        return response.status_code == 200
