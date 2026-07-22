from logging import getLogger

import numpy as np
from PIL import Image, ImageFilter
from PIL.ImageQt import ImageQt
from PyQt6.QtCore import QPoint, Qt, QPointF
from PyQt6.QtGui import QColor, QPainter, QPixmap



logger = getLogger("Chromatify")



EXISTING_SELECTION_MASK_ALPHA = 64
ACTIVE_SELECTION_MASK_ALPHA = 128
PENDING_SELECTION_MASK_COLOR = (0, 255, 0, 128)



def mask_to_rgba_numpy(mask: np.ndarray, color=(0, 255, 0, 128)) -> np.ndarray:
    """
    Convert a mask to a numpy array of RGBA values.
    """
    rgba = np.zeros((*mask.shape, 4), dtype=np.uint8)
    rgba[mask.astype(bool)] = color
    return rgba


def calculate_mask_bounding_box_coords(mask: np.ndarray) -> tuple[int, int, int, int] | None:
    """
    Calculate the bounding box coordinates of a mask.
    """
    # All non-zero rows
    rows = np.any(mask, axis=1)
    # All non-zero columns
    cols = np.any(mask, axis=0)

    if not rows.any():
        return None

    # First and last from rows
    y_min, y_max = np.where(rows)[0][[0, -1]]
    # First and last from columns
    x_min, x_max = np.where(cols)[0][[0, -1]]
    return x_min, y_min, x_max, y_max


def calculate_mask_bounding_box_size(mask: np.ndarray) -> tuple[int, int] | None:
    """
    Calculate the size of the bounding box of a mask.
    """
    coords = calculate_mask_bounding_box_coords(mask)
    if coords is None:
        return None

    # Get width and height from  x_max - x_min, y_max - y_min
    return coords[2] - coords[0] + 1, coords[3] - coords[1] + 1


def pil_to_qpixmap(image: Image.Image) -> QPixmap:
    """
    Convert a PIL image to a QPixmap.
    """
    qimage = ImageQt(image.convert("RGB"))
    return QPixmap.fromImage(qimage.copy())


def letterbox_content_rect(
    pixmap: QPixmap,
    canvas_width: int,
    canvas_height: int,
) -> tuple[int, int, int, int]:
    """
    Return x, y, width, height of the image content inside a letterboxed canvas.
    """
    # Scale the pixmap to the given canvas dimensions
    scaled = pixmap.scaled(
        canvas_width,
        canvas_height,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )

    # Calculate the x and y offsets to center the scaled pixmap in the canvas
    x = (canvas_width - scaled.width()) // 2
    y = (canvas_height - scaled.height()) // 2
    return x, y, scaled.width(), scaled.height()


def letterbox_pixmap(
    pixmap: QPixmap,
    width: int,
    height: int,
    background: QColor | Qt.GlobalColor = Qt.GlobalColor.black,
) -> QPixmap:
    """
    Letterbox a pixmap to a given width and height.
    """

    # Create blank canvas, and fill background
    canvas = QPixmap(width, height)
    canvas.fill(background)

    if pixmap.isNull() or width <= 0 or height <= 0:
        return canvas

    # Determine coordinates and dimensions
    x, y, content_width, content_height = letterbox_content_rect(pixmap, width, height)

    # Scale pixmap to content dimensions
    scaled_pixmap = pixmap.scaled(
        content_width,
        content_height,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )

    painter = QPainter(canvas)
    painter.drawPixmap(QPoint(x, y), scaled_pixmap)
    painter.end()
    return canvas



def merge_pixmap_l_with_ab(
    luminance_pixmap: QPixmap,
    colour_pixmap: QPixmap,
) -> QPixmap:
    """
    Build an RGB image using L from one pixmap and a,b from another.
    """
    # Convert the pixmaps to LAB images
    l_image = Image.fromqpixmap(luminance_pixmap).convert("RGB").convert("LAB")
    ab_image = Image.fromqpixmap(colour_pixmap).convert("RGB").convert("LAB")

    # Break them out into channels
    l_channel, _, _ = l_image.split()
    _, a_channel, b_channel = ab_image.split()

    # Get the content rect of the luminance pixmap
    x, y, content_width, content_height = letterbox_content_rect(
        luminance_pixmap,
        colour_pixmap.width(),
        colour_pixmap.height(),
    )

    logger.debug(f"Content rect: {x}, {y}, {content_width}, {content_height}")

    # Crop the a and b channels to the content rect
    crop_rect = (x, y, x + content_width, y + content_height)
    a_cropped = a_channel.crop(crop_rect)
    b_cropped = b_channel.crop(crop_rect)

    # Resize the a and b channels to match the size of the luminance channel
    target_size = l_image.size
    a_resized = a_cropped.resize(target_size, Image.Resampling.LANCZOS)
    b_resized = b_cropped.resize(target_size, Image.Resampling.LANCZOS)

    logger.debug(f"Merging LAB images: {l_channel.size}, {a_resized.size}, {b_resized.size}")
    merged = Image.merge("LAB", (l_channel, a_resized, b_resized))

    return pil_to_qpixmap(merged.convert("RGB"))


def apply_mask_as_alpha(pixmap: QPixmap, mask: np.ndarray) -> QPixmap:
    """
    Apply a mask as an alpha channel to a pixmap
    """
    # Convert the pixmap to a PIL image
    rgb = Image.fromqpixmap(pixmap).convert("RGB")

    # Convert the PIL image to an RGBA image
    rgba = rgb.convert("RGBA")

    # Convert the mask to a PIL image
    rgba.putalpha(Image.fromarray(mask.astype(np.uint8), mode="L"))
    qimage = ImageQt(rgba) 
    return QPixmap.fromImage(qimage.copy())



def render_overlaid_masks_as_rgba(
    layers: list[tuple[np.ndarray, tuple[int, int, int, int]]],
    height: int,
    width: int,
) -> np.ndarray:
    """
    layers: list of (mask, rgba_tuple)
    Paint multiple masks over each other
    """
    rgba = np.zeros((height, width, 4), dtype=np.uint8)

    for mask, colour in layers:
        logger.debug(f"Rendering mask: {mask.shape}, {colour}")

        if mask is None or mask.shape[:2] != (height, width):
            continue

        # Normalise - non feathered mask is 0-1, feathered mask is 0-255
        if mask.dtype == np.bool_ or mask.max() <= 1:
            alpha_factor = mask.astype(np.float32, copy=False)
        else:
            alpha_factor = mask.astype(np.float32, copy=False) / 255.0

        r, g, b, alpha = colour

        # Apply the scaling factor to the alpha channel
        feathered_alpha = (alpha * alpha_factor).astype(np.uint8)
    
        # Figure out where the colour should go
        more_opaque = feathered_alpha >= rgba[..., 3]
        rgba[more_opaque, 0] = r
        rgba[more_opaque, 1] = g
        rgba[more_opaque, 2] = b
        rgba[more_opaque, 3] = feathered_alpha[more_opaque]

    return rgba


def np_array_from_qpointf_list(qpointf_list: list[QPointF]) -> np.ndarray:
    return np.array([[point.x(), point.y()] for point in qpointf_list])


def feather_mask(mask: np.ndarray, radius: int) -> np.ndarray:
    original_mask = (mask.astype(np.uint8) * 255)
    if radius == 0:
        return original_mask

    # Convert the mask to a grayscale image
    grayscale_image = Image.fromarray(original_mask, mode="L")
    # Apply GaussianBlur
    blurred = grayscale_image.filter(ImageFilter.GaussianBlur(radius))
    # Convert and return
    return np.array(blurred, dtype=np.uint8)

