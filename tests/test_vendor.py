"""Körs efter att paketet installerats: provar de medföljande skärmbiblioteken utan skärm."""
import sys

sys.path[:0] = ["/usr/lib/homedash", "/usr/lib/homedash/vendor"]
import py_compile  # noqa: E402

# lgpio finns bara i Raspberry Pi OS förråd och kan därför inte provas här
import gpiozero, numpy, smbus2, spidev  # noqa: E401,E402,F401
from PIL import Image  # noqa: E402

import show  # noqa: E402
from inky.inky_e673 import Inky  # noqa: E402

picture = Image.new("RGB", (800, 480), (255, 255, 255))
for x, color in enumerate(show.INKY_COLORS):
    picture.paste(color, (x * 10, 0, x * 10 + 10, 10))
screen = Inky()
screen.set_image(show.inky_image(picture))
# skärmens egna nummer: svart 0, vit 1, gul 2, röd 3, blå 5, grön 6
assert [int(screen.buf[5][x * 10 + 5]) for x in range(6)] == [0, 1, 2, 3, 5, 6]
assert int(screen.buf[100][100]) == 1
for name in ("epdconfig", "epd7in5b_V2", "epd7in5_V2", "epd7in3e"):
    py_compile.compile(f"/usr/lib/homedash/vendor/waveshare_epd/{name}.py", cfile=f"/tmp/{name}.pyc",
                       doraise=True)
print("SKÄRMBIBLIOTEKEN OK")
