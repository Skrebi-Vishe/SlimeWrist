"""Convert the approved transparent logo into PNG/Windows ICO sizes.

No background removal or logo drawing here: the supplied alpha master is kept.
"""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SIZES = (16,20,24,32,40,48,64,96,128,256)


def main():
    assets = ROOT/'slimewrist/assets'
    with Image.open(assets/'logo-transparent-master.png') as source:
        master=source.convert('RGBA')
    if master.getchannel('A').getextrema() != (0,255):
        raise ValueError('Expected a transparent logo master')
    logo=master.resize((512,512),Image.Resampling.LANCZOS)
    logo.save(assets/'logo.png',optimize=True)
    logo.save(ROOT/'slimewrist/slimewrist.ico',format='ICO',sizes=[(size,size) for size in SIZES])
    with Image.open(ROOT/'slimewrist/slimewrist.ico') as icon:
        assert icon.ico.sizes()=={(size,size) for size in SIZES}
    print('PNG + Windows icon sizes OK:',', '.join(map(str,SIZES)))


if __name__=='__main__':main()
