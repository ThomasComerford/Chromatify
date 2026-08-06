from logging import getLogger

import numpy as np
from PIL import Image, ImageFilter
from PIL.ImageQt import ImageQt
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QLabel

logger = getLogger("Chromatify")


EXISTING_SELECTION_MASK_ALPHA = 64
ACTIVE_SELECTION_MASK_ALPHA = 128
PENDING_SELECTION_MASK_COLOR = (0, 255, 0, 128)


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
    Uses opacity comparison to deal with overlapping masks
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
    """
    Feather a mask by a given radius
    """
    original_mask = (mask.astype(np.uint8) * 255)
    if radius == 0:
        return original_mask

    # Convert the mask to a grayscale image
    grayscale_image = Image.fromarray(original_mask, mode="L")
    # Apply GaussianBlur
    blurred = grayscale_image.filter(ImageFilter.GaussianBlur(radius))
    # Convert and return
    return np.array(blurred, dtype=np.uint8)


def build_mask_from_rect(rect: QRectF, pixmap: QPixmap) -> np.ndarray:
    """
    Build mask for a rectangle selection
    """
    mask = np.zeros((pixmap.height(), pixmap.width()), dtype=np.bool_)
    mask[int(rect.y()):int(rect.y() + rect.height()), int(rect.x()):int(rect.x() + rect.width())] = True
    return mask


def build_color_corrected_pixmap_mask(pixmap: QPixmap, selection_mask: np.ndarray, reference_mask: np.ndarray) -> QPixmap:
    """
    image: pixmap to be corrected
    mask: Mask of the region to be modified
    reference_mask: Binary mask of the 'correctly colored' patch selected by user
    """

    # Convert the pixmap to LAB channels
    l_channel, a_channel, b_channel = Image.fromqpixmap(pixmap).convert("RGB").convert("LAB").split()
    l_channel = np.array(l_channel, dtype=np.uint8)
    a_channel = np.array(a_channel, dtype=np.uint8)
    b_channel = np.array(b_channel, dtype=np.uint8)

    # Extract the user-selected sample patch
    #x_min, y_min, x_max, y_max = calculate_mask_bounding_box_coords(reference_mask)
    sample_a = a_channel[reference_mask]
    sample_b = b_channel[reference_mask]

    # Calculate the average color of the target sample
    target_a_mean = np.mean(sample_a)
    target_b_mean = np.mean(sample_b)

    # Calculate the current average color of the region to be changed
    selection_mask_indices = selection_mask.astype(np.bool_)
    reference_indices = reference_mask.astype(np.bool_)
    target_indices = selection_mask_indices

    # Find the indices of the pixels to be corrected
    mean_indices = (selection_mask >= 255) & ~reference_indices
    if not np.any(mean_indices):
        mean_indices = selection_mask_indices & ~reference_indices
    if not np.any(mean_indices):
        mean_indices = selection_mask_indices

    # Calculate the current average
    current_a_mean = np.mean(a_channel[mean_indices])
    current_b_mean = np.mean(b_channel[mean_indices])

    # Compute color offsets (shifts)
    delta_a = target_a_mean - current_a_mean
    delta_b = target_b_mean - current_b_mean

    # Adjust the chrominance channels for the entire mask
    weight = selection_mask.astype(np.float32) / 255.0
    a_channel = a_channel.astype(np.float32)
    b_channel = b_channel.astype(np.float32)
    a_channel[target_indices] += delta_a * weight[target_indices]
    b_channel[target_indices] += delta_b * weight[target_indices]

    # Clip values to valid ranges
    a_channel = np.clip(a_channel, 0, 255).astype(np.uint8)
    b_channel = np.clip(b_channel, 0, 255).astype(np.uint8)

    # Merge back and convert to RGB
    merged = Image.merge("LAB", (Image.fromarray(l_channel), Image.fromarray(a_channel), Image.fromarray(b_channel)))
    return pil_to_qpixmap(merged.convert("RGB"))


def icon_to_label(icon: QIcon, size: int = 16) -> QLabel:
    # Build QLabel from an icon
    label = QLabel()
    label.setPixmap(icon.pixmap(size, size))
    label.setFixedSize(size, size)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label
