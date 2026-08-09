import logging
import os
import time
from pathlib import Path
from typing import Optional

import requests
import torch
from deoldify import device
from deoldify.device_id import DeviceId
from flask import Flask, jsonify, request

# Set the device to GPU0 - must be done before importing deoldify.visualize!!
device.set(device=DeviceId.GPU0)

from deoldify.visualize import *

app = Flask(__name__)

stable_colorizer = None
artistic_colorizer = None

MODEL_PATH = "/app/models"
SOURCE_PATH = "/root/shared/deoldify/input/"
OUTPUT_PATH = "/root/shared/deoldify/output/"
PORT_NUMBER = 5003
STATUS_SERVER_HOST = "host.docker.internal"
STATUS_SERVER_PORT = 5000
STATUS_SERVER_URL = f"http://{STATUS_SERVER_HOST}:{STATUS_SERVER_PORT}/status"


# Set up logging
logger = logging.getLogger("controller")
logger.setLevel(logging.INFO)

if not logger.handlers:
    log_file = "/root/shared/deoldify/controller.log"
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_file)
    file_handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s : %(message)s"))
    logger.addHandler(file_handler)


@app.route('/health', methods=['GET'])
def heartbeat():
    return jsonify({"status": "healthy"}), 200

@app.route('/colourise', methods=['POST'])
def colourise():
    # Get request data
    request_data = request.get_json()
    source_file = SOURCE_PATH + request_data.get("source_file")
    post_process = request_data.get("post_process", True)
    model_name = request_data.get("model_name")

    if model_name is None:
        logger.error("Model name not provided in request")
        return jsonify({"error": "Model name not provided"}), 400
    elif model_name not in ["stable", "artistic"]:
        logger.error(f"Invalid model name: {model_name}")
        return jsonify({"error": f"Invalid model name: {model_name}"}), 400

    render_factors = request_data.get("render_factors", [35])

    # Update status server with start time
    post_status_update("running", 0, message="Initialising...", start_time=time.time())

    # Build colorizer
    colouriser = build_colorizer(artistic=(model_name == "artistic"))

    # Update status server with progress
    if len(render_factors) > 1:
        progress_message = "Colourising images..."
        render_factors_str = f"[{render_factors[0]} -> {render_factors[-1]}]"
    else:
        progress_message = "Colourising image..."
        render_factors_str = f"[{render_factors[0]}]"
    progress = 20
    post_status_update("running", progress, message=progress_message)
    logger.info(f"Starting colorization for {source_file} using {model_name} model with render factor {render_factors_str} and post_process={post_process}")

    start_time = time.perf_counter()

    for render_factor in render_factors:
        try:
            colouriser.plot_transformed_image(
                path=str(source_file),
                render_factor=render_factor,
                display_render_factor=False,
                figsize=(8,8),
                watermarked=False,
                post_process=post_process,
                results_dir=Path(OUTPUT_PATH)
            )
        except Exception as e:
            logger.error(f"Failed to colourise image: {e}")
            post_status_update("failed", 0, message=f"Failed to colourise image: {e}", end_time=time.time())
            return jsonify({"error": f"Failed to colourise image: {e}"}), 500

        # Update progress
        progress += round((80) / len(render_factors))
        post_status_update("running", progress, message=progress_message)

        # Rename the output file to deoldify_{render_factor}.png
        output_file = OUTPUT_PATH + "deoldify.png"
        if os.path.exists(output_file):
            os.rename(output_file, OUTPUT_PATH + f"deoldify_{render_factor}.png")

    logger.info(f"Colourisation completed for {source_file} using {model_name} model with render factor {render_factors_str} and post_process={post_process}")

    end_time = time.perf_counter()
    
    # Update status server with end time
    post_status_update("completed", 100, end_time=time.time())
    logger.info(f"Colorization completed in {end_time - start_time:.2f} seconds.")
    return jsonify({"message": "Colourisation completed"}), 200

def post_status_update(status: str,
        progress: int,
        message: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ):
    request_data = {
        "status": status,
        "progress": progress,
    }
    if message is not None:
        request_data["message"] = message
    if start_time is not None:
        request_data["start_time"] = start_time
    if end_time is not None:
        request_data["end_time"] = end_time

    try:
        requests.post(STATUS_SERVER_URL, json=request_data)
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to update status server: {e}")

def build_colorizer(artistic=True):
    global artistic_colorizer
    global stable_colorizer

    post_status_update("running", 10, message="Loading model...")

    if artistic:
        if artistic_colorizer is None:
            logger.info("Building artistic colorizer")
            artistic_colorizer = get_image_colorizer(artistic=True)
        return artistic_colorizer
    else:
        if stable_colorizer is None:
            logger.info("Building stable colorizer")
            stable_colorizer = get_image_colorizer(artistic=False)
        return stable_colorizer

if __name__ == "__main__":
    # Create required directories, if necessary
    Path(SOURCE_PATH).mkdir(parents=True, exist_ok=True)
    Path(OUTPUT_PATH).mkdir(parents=True, exist_ok=True)

    if torch.cuda.is_available():
        logger.info("CUDA is available - using GPU")
        device = torch.device('cuda')
    else:
        logger.info("CUDA is not available - using CPU")
        device = torch.device('cpu')

    logger.info("Controller started")
    app.run(debug=False, host="0.0.0.0", port=PORT_NUMBER)
