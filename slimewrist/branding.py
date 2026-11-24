"""One owner-provided logo, reused by Windows, desktop headers and wrist UI."""
from functools import lru_cache
from pathlib import Path
from PIL import Image

ASSETS=Path(__file__).parent/'assets'


@lru_cache(maxsize=12)
def logo_image(size):
    with Image.open(ASSETS/'logo.png') as source:
        image = source.convert('RGBA')
        alpha = image.getchannel('A')
        bbox = alpha.getbbox()
        if bbox:
            # The source artwork contains generous transparent margins. Trim them
            # before fitting so the mark has the same visual weight as neighbouring
            # SteamVR/desktop icons, without stretching the cloud.
            left, top, right, bottom = bbox
            pad = max(2, round(min(image.size) * .012))
            image = image.crop((max(0,left-pad), max(0,top-pad),
                                min(image.width,right+pad), min(image.height,bottom+pad)))
        image.thumbnail((round(size*.92), round(size*.92)), Image.Resampling.LANCZOS)
        canvas = Image.new('RGBA', (size,size), (0,0,0,0))
        canvas.alpha_composite(image, ((size-image.width)//2, (size-image.height)//2))
        return canvas
