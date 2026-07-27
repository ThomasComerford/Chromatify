import logging
from flask import Flask, request, jsonify
import torch
import cv2
import os
from ddcolor import DDColor, ColorizationPipeline, build_ddcolor_model




app = Flask(__name__)

modelscope_model = None
modelscope_colorizer = None

artistic_model = None
artistic_colorizer = None


MODEL_PATH = "/app/models"
SOURCE_PATH = "/root/shared/input/"
OUTPUT_PATH = "/root/shared/output/"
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
    model_name = request_data.get("model_name", "modelscope")

    if model_name == "modelscope":
        colorizer = modelscope_colorizer
    elif model_name == "artistic":
        colorizer = artistic_colorizer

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


    return jsonify({"message": "Colourisation completed"}), 200


if __name__ == "__main__":

    # Set up logging
    logger = logging.getLogger(__name__)
    logging.basicConfig(filename="/root/shared/code/controller.log", level=logging.INFO, format="%(asctime)s - %(levelname)s : %(message)s")


    if torch.cuda.is_available():
        logger.info("CUDA is available - using GPU")
        device = torch.device('cuda')
    else:
        logger.info("CUDA is not available - using CPU")
        device = torch.device('cpu')

    
    logger.info("Loading models...")

    modelscope_model = build_ddcolor_model(
        DDColor,
        model_path=f"{MODEL_PATH}/cv_ddcolor_image-colorization/pytorch_model.pt",
        input_size=512,
        #model_size=args.model_size,
        device=device,
        )

    modelscope_colorizer = ColorizationPipeline(modelscope_model, input_size=512, device=device)


    artistic_model = build_ddcolor_model(
        DDColor,
        model_path=f"{MODEL_PATH}/ddcolor_artistic_model/pytorch_model.bin",
        input_size=512,
        #model_size=args.model_size,
        device=device,
        )

    artistic_colorizer = ColorizationPipeline(artistic_model, input_size=512, device=device)


    logger.info("Controller started")

    app.run(debug=False, host="0.0.0.0", port=PORT_NUMBER)


