"""Skickar en färdig bild till skärmen. Körs som: show.py <skärm> <bild.png>"""
import sys

from PIL import Image

# Samma ordning som Inkys bibliotek använder: svart, vit, gul, röd, blå, grön
INKY_COLORS = [(0, 0, 0), (255, 255, 255), (255, 255, 0), (255, 0, 0), (0, 0, 255), (0, 255, 0)]


def inky_image(image):
    """Palettbild med exakt skärmens färger, så att biblioteket inte rastrerar om den."""
    palette = Image.new("P", (1, 1))
    palette.putpalette([value for color in INKY_COLORS for value in color])
    return image.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE)


def red_black(image):
    """Två svartvita bilder (svart plan, rött plan) där 0 betyder färglagt."""
    gray = image.convert("L")  # svart 0, rött däremellan, vitt 255
    black = gray.point(lambda v: 0 if v == 0 else 255, "1")
    red = gray.point(lambda v: 0 if 0 < v < 255 else 255, "1")
    return black, red


def inky73(image):
    from inky.auto import auto
    screen = auto()
    if screen.resolution != image.size:
        raise RuntimeError(f"Skärmen har fel storlek: {screen.resolution}")
    screen.set_image(inky_image(image))
    screen.show()


def waveshare75b(image):
    from waveshare_epd import epd7in5b_V2
    screen = epd7in5b_V2.EPD()
    if screen.init() != 0:
        raise RuntimeError("Skärmen gick inte att starta")
    black, red = red_black(image)
    screen.display(screen.getbuffer(black), screen.getbuffer(red))
    screen.sleep()


def waveshare_full(screen, image):
    """Skärmar vars bibliotek tar en hel bild: starta, rita, söv."""
    if screen.init() != 0:
        raise RuntimeError("Skärmen gick inte att starta")
    screen.display(screen.getbuffer(image))
    screen.sleep()


def waveshare73e(image):
    from waveshare_epd import epd7in3e
    waveshare_full(epd7in3e.EPD(), image)


def waveshare75(image):
    from waveshare_epd import epd7in5_V2
    waveshare_full(epd7in5_V2.EPD(), image)


DRIVERS = {"inky73": inky73, "waveshare75b": waveshare75b,
           "waveshare73e": waveshare73e, "waveshare75": waveshare75}

if __name__ == "__main__":
    with Image.open(sys.argv[2]) as picture:
        DRIVERS[sys.argv[1]](picture.convert("RGB"))
