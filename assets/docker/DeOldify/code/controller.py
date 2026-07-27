import time
import logging

from pathlib import Path

from flask import Flask, request, jsonify
import torch

from deoldify import device
from deoldify.device_id import DeviceId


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


@app.route('/health', methods=['GET'])
def heartbeat():
    return jsonify({"status": "healthy"}), 200



@app.route('/colourise', methods=['POST'])
def colourise():

    # Get request data
    request_data = request.get_json()
    source_file = SOURCE_PATH + request_data.get("source_file")
    model_name = request_data.get("model_name")

    if model_name is None:
        logger.error("Model name not provided in request")
        return jsonify({"error": "Model name not provided"}), 400
    elif model_name not in ["stable", "artistic"]:
        logger.error(f"Invalid model name: {model_name}")
        return jsonify({"error": f"Invalid model name: {model_name}"}), 400

    render_factor = request_data.get("render_factor", 35)
    post_process = request_data.get("post_process", True)


    colouriser = build_colorizer(artistic=(model_name == "artistic"))

    logger.info(f"Starting colorization for {source_file} using {model_name} model with render factor {render_factor} and post_process={post_process}")

    start_time = time.perf_counter()
    colouriser.plot_transformed_image(
        path=str(source_file),
        render_factor=render_factor,
        display_render_factor=False,
        figsize=(8,8),
        watermarked=False,
        post_process=post_process,
        results_dir=Path(OUTPUT_PATH)
    )
    end_time = time.perf_counter()
    
    logger.info(f"Colorization completed in {end_time - start_time:.2f} seconds.")


    return jsonify({"message": "Colourisation completed"}), 200


def build_colorizer(artistic=True):
    global artistic_colorizer
    global stable_colorizer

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

    # Set up logging
    logger = logging.getLogger("controller")
    logger.setLevel(logging.INFO)
    log_file = "/root/shared/deoldify/controller.log"
    file_handler = logging.FileHandler(log_file)
    file_handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s : %(message)s"))
    logger.addHandler(file_handler)


    if torch.cuda.is_available():
        logger.info("CUDA is available - using GPU")
        device = torch.device('cuda')
    else:
        logger.info("CUDA is not available - using CPU")
        device = torch.device('cpu')

    logger.info("Controller started")

    app.run(debug=False, host="0.0.0.0", port=PORT_NUMBER)


