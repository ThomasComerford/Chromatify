from logging import getLogger

import requests

logger = getLogger("Chromatify")


class Colouriser:
    """
    Base class for colouriser services
    """
    def __init__(self, name: str, input_file_path: str, output_file_path: str, hostname: str = "localhost", port: int = 5001):
        self.name = name
        self.input_file_path = input_file_path
        self.output_file_path = output_file_path
        self.hostname = hostname
        self.port = port
        self.available = False
        self.image_count = 0

    def health_check(self):
        try:
            logger.info(f"Checking health of {self.name} Colouriser service at http://{self.hostname}:{self.port}/health")
            response = requests.get(f"http://{self.hostname}:{self.port}/health")
            logger.info(f"Response: {response.status_code}")
            if response.status_code == 200:
                self.available = True
        except requests.exceptions.RequestException:
            self.available = False

        return self.available


