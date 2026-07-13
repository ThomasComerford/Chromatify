import numpy as np
from logging import getLogger



logger = getLogger("Chromatify")


MASK_COLOR = (0, 255, 0, 128)



def mask_to_rgba_numpy(mask: np.ndarray, color=(0, 255, 0, 128)) -> np.ndarray:
    rgba = np.zeros((*mask.shape, 4), dtype=np.uint8)
    rgba[mask.astype(bool)] = color
    return rgba


