# Chromatify

## Synopsis
An image colourisation tool with powerful image segmentation abilities, enabling selective colourisation and selective masking through the use of layers.


## Demo Video
https://github.com/user-attachments/assets/a13a4680-3642-4582-848e-708914186f6d


## Prerequisites
Chromatify is designed to delegate the job of colourising images to a colourisation model that is running in a Docker container. Currently it supports two of those - DDColor and DeOldify. A Dockerfile and controller script is provided for each of these and can be found in the assets/docker directory. Chromatify uses REST endpoints exposed by the controller scripts to communicate with the colouriser, and a shared directory is used for input and output files.

Before building the Docker images, you will need to download pretrained weights for both of these and place them in a models subfolder at the same location as their respective Dockerfile. When everything is in place you should have something like this:

```text
assets/
└── docker/
    ├── DDColor/
    │   ├── Dockerfile
    │   ├── requirements.txt
    │   ├── code/
    │   │   └── controller.py
    │   └── models/
    │       ├── cv_ddcolor_image-colorization/
    │       └── ddcolor_artistic_model/
    └── DeOldify/
        ├── Dockerfile
        ├── requirements.txt
        ├── code/
        │   └── controller.py
        └── models/
            ├── ColorizeArtistic_gen.pth
            └── ColorizeStable_gen.pth
```


The DDColor image can be built, and a container started using the following command:

```bash
docker build -t ddcolor .

docker run -it --name DDColor -p 5001:5001 --gpus all -v "<your shared folder>":/root/shared ddcolor
```

The DeOldify image can be built, and a container started using the following command:

```bash
docker build -t deoldify .

docker run -it --name DeOldify -p 5003:5003 --gpus all -v "<your shared folder>":/root/shared deoldify
```

Note that the port numbers in these commands correspond to each container's respective Dockerfile and controller.py script. These can be changed if needed, but you will have to manually edit Chromatify's .ini file (see below) to make it work.
Also note that if you are using Docker Desktop, you may need to explicitly provision this shared folder in the Docker Desktop settings.

It's also worth noting that additional weights will be downloaded the first time these models run, so your first attempt at colourising an image may take longer.


## Installation

Chromatify was written using Python 3.11. Requirements can be installed as follows:

```bash
pip install -r requirements.txt
```


Chromatify is a PyQt6 application, and will load its configuration from a file in the following location:  
```text
<Your User Profile>/Chromatify/Chromatify/settings.ini
```

You can use the installation script (installation.py) to create this file for you before running the application.

Chromatify uses Meta's Segment Anything Model 2 (SAM 2) for image segmentation. You will need to download suitable model weights for this. Links can be found on this page: https://github.com/facebookresearch/sam2  
The location of those weights and the location of the colouriser shared folder can be provided to installation.py and this will create a settings.ini file that is sufficient to launch the application.
If non-default hostnames/port numbers are being used for the Docker containers, settings.ini will have to be manually edited to reflect this.


## Usage

Ensure your Docker containers are running  
Start the application with:  
```bash
python main.py
```

Open an image  
Click a colourisation button to open a colourisation dialog - the result will be saved as a new layer.  
You can zoom in/out using the mouse wheel or the zoom control slider on the right of the window.  
Right-click and drag to pan around the image. Left-click on an object in the image to create a pending selection.  
Multiple masks will be generated, but the one with the highest confidence score will be shown first.  
Use Ctrl+Mouse Wheel to cycle through the masks available.

You can commit a pending selection by:
* Pressing Enter
* Clicking on an existing selection
* Clicking elsewhere in the image (this will also trigger a new selection)

You can cancel a pending selection by:
* Pressing Escape
* Right-clicking anywhere on the image

When a pending selection is shown, it is possible to further refine the selection:
* Use Shift+Left-click to add a positive click point (i.e. include this area)
* Use Shift+Right-click to add a negative click point (i.e. exclude this area)

Once a selection has been committed, it is possible to apply feathering. The feathering can be applied to selections individually or globally.

After creating one or more selections on a colourised layer, is it possible to create a new layer from those selections. This provides a way to extract parts of the scene that were colourised successfully.

It is also possible to perform selections on the original black & white layer, and apply colourisation to a subset of the image. The result will be a mask that contains only the areas you selected. This functionality is provided because colourising a selection within the image can sometimes lead to better results than colourising the entire image - use this to your advantage!

In this case, the colourisation dialog will provide a slider which allows you to decide how much additional image context will be passed to the colourisation model. You may need to experiment to get the best results.  

When a colourised layer has been created, it is possible to apply a simple colour correction to a region of that layer.
Use Ctrl+Left-drag to draw a reference rectangle on a part of the scene that you believe was coloured correctly.
Then use a left-click to select the item you'd like to correct (it's ok if this overlaps with the reference selection). Refine the selection if necessary, and press Enter to commit it. Then click "Colour correction" and a colour corrected version of the area you selected will appear in a new layer.

With the exception of the original layer, the layers can be re-ordered, enabled or disabled, and their opacity and saturation can be adjusted if desired.

Hold "Show preview" to see how the end result will look, and use "Save" to save to your work.






---

## REST API Reference

### DDColor service (`:5001`)

#### `GET /health`

Liveness check.

**Response** `200`
```json
{"status": "healthy"}
```

#### `POST /colourise`

Colourises an image.

**Example**
```http
POST /colourise HTTP/1.1
Content-Type: application/json

{
  "source_file": "ddcolor.png",
  "model_name": "modelscope",
  "output_file": "ddcolor.png"
}
```


### DeOldify service (`:5003`)


#### `GET /health`

Liveness check.

**Response** `200`
```json
{"status": "healthy"}
```

---

#### `POST /colourise`

Colourises an image using one or more render factors. Writes `deoldify_{render_factor}.png` to the output directory for each factor.


**Example**
```http
POST /colourise HTTP/1.1
Content-Type: application/json

{
  "source_file": "deoldify.png",
  "model_name": "stable",
  "render_factors": [35],
  "post_process": true
}
```


### Status server (`:5000`)

#### `POST /status`

Updates job progress for the UI.

**Example**
```http
POST /status HTTP/1.1
Content-Type: application/json

{
  "status": "running",
  "progress": 20,
  "message": "Colourising image..."
}
```


---

### Endpoint summary

| Service | Method | Path | Port |
|---------|--------|------|------|
| Chromatify | `POST` | `/status` | 5000 |
| DDColor | `GET` | `/health` | 5001 |
| DDColor | `POST` | `/colourise` | 5001 |
| DeOldify | `GET` | `/health` | 5003 |
| DeOldify | `POST` | `/colourise` | 5003 |




