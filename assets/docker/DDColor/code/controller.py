import logging
import os
from pathlib import Path

import cv2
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


    colorizer = build_colorizer(model_name)

    source_image = cv2.imread(source_file)
    if source_image is not None:

        # Delete existing output file if present
        if os.path.exists(output_file):
            os.remove(output_file)

        colourised_image = colorizer.process(source_image)
        cv2.imwrite(output_file, colourised_image)

        logger.info(f"Colourisation completed for {source_file} using {model_name} model - written to {output_file}")
    else:
        logger.error(f"Failed to read {source_file}")
        return jsonify({"error": f"Failed to read input: {source_file}"}), 400

    return jsonify({"message": "Colourisation completed"}), 200


def build_colorizer(model_name: str):
    global modelscope_colorizer
    global artistic_colorizer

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
    global device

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

    # Set up logging
    logger = logging.getLogger("controller")
    logging.basicConfig(filename="/root/shared/ddcolor/controller.log", level=logging.INFO, format="%(asctime)s - %(levelname)s : %(message)s")


    if torch.cuda.is_available():
        logger.info("CUDA is available - using GPU")
        device = torch.device('cuda')
    else:
        logger.info("CUDA is not available - using CPU")
        device = torch.device('cpu')

    logger.info("Controller started")

    app.run(debug=False, host="0.0.0.0", port=PORT_NUMBER)


