import logging
import random
from collections import deque

import distinctipy

logger = logging.getLogger("Chromatify")

POOL_SIZE = 50


class ColourPool:
    """
    Pool of colours to use for selections
    """
    _inner_pool = None

    @classmethod
    def _initialise(cls):
        if cls._inner_pool is not None:
            return

        # Use distinctipy to generate a list of distinct colours
        generated_colours = distinctipy.get_colors(POOL_SIZE)

        # Convert to list and shuffle
        colour_list = [(int(r * 255), int(g * 255), int(b * 255)) for r, g, b in generated_colours]
        random.shuffle(colour_list)
        logger.info(f"Generated colours: {colour_list}")

        # Create a deque of colours
        cls._inner_pool = deque(colour_list)

    @staticmethod
    def get_colour() -> tuple[int, int, int]:
        ColourPool._initialise()
        return ColourPool._inner_pool.popleft()

    @staticmethod
    def return_colour(colour: tuple[int, int, int]) -> None:
        ColourPool._initialise()
        ColourPool._inner_pool.append(colour)

