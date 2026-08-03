import logging
import os
import time
from pathlib import Path

import cv2
import requests
import torch
from ddcolor import ColorizationPipeline, DDColor, build_ddcolor_model
from flask import Flask, jsonify, request

app = Flask(__name__)

modelscope_colorizer = None
artistic_colorizer = None
device = None

MODEL_PATH = "/app/models"
SOURCE_PATH = "/root/shared/ddcolor/input/"
OUTPUT_PATH = "/root/shared/ddcolor/output/"
PORT_NUMBER = 5001
STATUS_SERVER_HOST = "host.docker.internal"
STATUS_SERVER_PORT = 5000
STATUS_SERVER_URL = f"http://{STATUS_SERVER_HOST}:{STATUS_SERVER_PORT}/status"


# Set up logging
logger = logging.getLogger("controller")
logger.setLevel(logging.INFO)

if not logger.handlers:
    log_file = "/root/shared/ddcolor/controller.log"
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
    output_file = OUTPUT_PATH + request_data.get("output_file", "output.jpg")
    model_name = request_data.get("model_name")

    if model_name is None:
        logger.error("Model name not provided in request")
        return jsonify({"error": "Model name not provided"}), 400
    elif model_name not in ["modelscope", "artistic"]:
        logger.error(f"Invalid model name: {model_name}")
        return jsonify({"error": f"Invalid model name: {model_name}"}), 400

    # Update status server with start time
    post_status_update("running", 0, message="Initialising...", start_time=time.time())

    # Build colorizer
    colorizer = build_colorizer(model_name)

    # Update status server with progress
    post_status_update("running", 20, message="Colourising image...")

    # Read source image
    source_image = cv2.imread(source_file)
    if source_image is not None:

        # Delete existing output file if present
        if os.path.exists(output_file):
            os.remove(output_file)

        # Colourise image and write to output file
        colourised_image = colorizer.process(source_image)
        cv2.imwrite(output_file, colourised_image)

        logger.info(f"Colourisation completed for {source_file} using {model_name} model - written to {output_file}")
    else:
        logger.error(f"Failed to read {source_file}")
        post_status_update("failed", 0, message=f"Failed to read input: {source_file}", end_time=time.time())
        return jsonify({"error": f"Failed to read input: {source_file}"}), 400

    # Update status server with end time
    post_status_update("completed", 100, end_time=time.time())
    return jsonify({"message": "Colourisation completed"}), 200

def post_status_update(
        status: str,
        progress: int, 
        message: str | None = None,
        start_time: float | None = None,
        end_time: float | None = None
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

def build_colorizer(model_name: str):
    global modelscope_colorizer
    global artistic_colorizer

    post_status_update("running", 10, message="Loading model...")

    if model_name == "modelscope":
        if modelscope_colorizer is None:
            modelscope_colorizer = ColorizationPipeline(
                build_model(f"{MODEL_PATH}/cv_ddcolor_image-colorization/pytorch_model.pt"), 
                input_size=512,
                device=device)
        return modelscope_colorizer
    elif model_name == "artistic":
        if artistic_colorizer is None:
            artistic_colorizer = ColorizationPipeline(
                build_model(f"{MODEL_PATH}/ddcolor_artistic_model/pytorch_model.bin"), 
                input_size=512,
                device=device)
        return artistic_colorizer
    else:
        raise ValueError(f"Invalid model name: {model_name}")

def build_model(model_path: str):
    return build_ddcolor_model(
        DDColor,
        model_path=model_path,
        input_size=512,
        model_size="large",
        device=device,
        )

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
