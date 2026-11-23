"""One owner-provided logo, reused by Windows, desktop headers and wrist UI."""
from functools import lru_cache
from pathlib import Path
from PIL import Image

ASSETS=Path(__file__).parent/'assets'


@lru_cache(maxsize=12)
def logo_image(size):
    with Image.open(ASSETS/'logo.png') as source:
        return source.convert('RGBA').resize((size,size),Image.Resampling.LANCZOS)
