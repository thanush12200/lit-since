"""Turns the light that the ground sends back into pictures for the eye, like a darkroom.

Both pictures of a place are developed in the same way. What looks different in them is different on the
ground, apart from the season and the last bit of haze.
"""

import numpy as np

EYE = np.array([0.3, 0.59, 0.11])  # how bright red, green and blue are for the eye
HAZE = np.array([0.7, 0.85, 1.0])  # haze is mostly blue
MOST_HAZE = 0.02  # more than this is no haze: something dark was built

WHITE = (0.2, 0.36)  # the light that becomes white lies in between: woods need less of it than sand
POWER = 1 / 1.4  # brightens the dark parts, as every camera does
MIDDLE, SHARE = 0.4, 0.4  # how bright the middle of a picture should be, and how far we go towards it
SOFT = 0.75  # above this the bright parts are pressed together, so that roofs and sand keep their shape


def develop(grounds: list[np.ndarray]) -> list[np.ndarray]:
    """Pictures of one place as red, green and blue from 0 to 255."""
    grounds = _without_haze(grounds)
    light = np.concatenate([ground.reshape(-1, 3) @ EYE for ground in grounds])
    darkest, middle, brightest = np.percentile(light, (0.5, 50, 99.5))
    black, white = darkest / 2, np.clip(brightest, *WHITE)
    wanted = np.log(MIDDLE) / np.log(np.clip((middle - black) / (white - black), 0.02, 0.95))
    power = POWER ** (1 - SHARE) * np.clip(wanted, 0.4, 1.4) ** SHARE
    pictures = []
    for ground in grounds:
        value = np.maximum((ground - black) / (white - black), 0) ** power
        bright = SOFT + (1 - SOFT) * np.tanh((value - SOFT) / (1 - SOFT))
        pictures.append(np.rint(255 * np.where(value < SOFT, value, bright)).astype(np.uint8))
    return pictures


def _without_haze(grounds: list[np.ndarray]) -> list[np.ndarray]:
    """The picture with more blue in its darkest cells loses the difference."""
    darkest = [np.percentile(ground[..., 2], 1) for ground in grounds]
    extra = [min(dark - min(darkest), MOST_HAZE) for dark in darkest]
    return [np.maximum(ground - more * HAZE, 0) for ground, more in zip(grounds, extra, strict=True)]
