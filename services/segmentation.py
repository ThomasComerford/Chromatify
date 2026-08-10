import os

import numpy as np
import torch
from sam2.build_sam import build_sam2
from sam2.sam2_image_predictor import SAM2ImagePredictor

CHECKPOINT_TO_CONFIG_MAP = {
    "sam2.1_hiera_small.pt": "sam2.1/sam2.1_hiera_s.yaml",
    "sam2.1_hiera_base_plus.pt": "sam2.1/sam2.1_hiera_b+.yaml",
    "sam2.1_hiera_large.pt": "sam2.1/sam2.1_hiera_l.yaml"
}


def get_model_cfg_for_checkpoint(checkpoint: str) -> str:
    """
    Get the model configuration file for a given checkpoint
    """
    name = os.path.basename(checkpoint)
    try:
        config_file = CHECKPOINT_TO_CONFIG_MAP[name]
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(project_root, "assets", "model-configs", config_file)
    except KeyError as exc:
        raise ValueError(f"Unknown SAM 2 checkpoint filename: {name}") from exc

def sort_segmentation_results_by_score(masks: np.ndarray, scores: np.ndarray, logits: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Sort segmentation results by score
    """
    if len(masks) != len(scores) or len(masks) != len(logits):
        raise ValueError("All inputs should have the same length")

    sorted_indices = np.argsort(scores)
    ordered_indices = sorted_indices[::-1]
    return masks[ordered_indices], scores[ordered_indices], logits[ordered_indices]


class Sam2Segmenter:
    """
    Segmenter for the SAM2 model
    """
    def __init__(self, 
            model_cfg: str,
            checkpoint: str,
            device: str = "cuda"):
        self.model_cfg = model_cfg
        self.checkpoint = checkpoint
        self.device = device
        self._image_set = False
        self.predictor = SAM2ImagePredictor(
            build_sam2(model_cfg, checkpoint, device=device)
        )

    def set_image(self, rgb_numpy: np.ndarray) -> None:
        if not self._image_set:
            self.predictor.set_image(rgb_numpy)
            self._image_set = True

    def reset_image_set_flag(self) -> None:
        self._image_set = False

    def predict_from_points(self, points, labels, logits: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Predict masks from points and labels
        """
        use_cuda = self.device.startswith("cuda") and torch.cuda.is_available()

        # Don't want multiple mask output if we're refining a mask
        multimask_output = logits is None

        with torch.inference_mode():
            if use_cuda:
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    masks, scores, logits = self.predictor.predict(
                        point_coords=np.array(points),
                        point_labels=np.array(labels),
                        multimask_output=multimask_output,
                        mask_input=logits[None, ...] if logits is not None else None,
                    )
            else:
                masks, scores, logits = self.predictor.predict(
                    point_coords=np.array(points),
                    point_labels=np.array(labels),
                    multimask_output=multimask_output,
                    mask_input=logits[None, ...] if logits is not None else None,
                )
        return masks, scores, logits

