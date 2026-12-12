#!/bin/sh
# Bygger homedash_<version>_all.deb. Kör: sh packaging/build.sh 0.1.1
set -eu
VERSION=$1
cd "$(dirname "$0")/.."
ROOT=build/homedash
rm -rf build
install -d -m 755 "$ROOT/DEBIAN" "$ROOT/usr/lib/homedash/templates" "$ROOT/usr/lib/systemd/system" "$ROOT/usr/bin"
install -m 644 app.py calendars.py colors.py extras.py figure.py pet.py petview.py voice.py render.py screens.py show.py sources.py store.py training.py updates.py "$ROOT/usr/lib/homedash/"
install -m 644 templates/*.html "$ROOT/usr/lib/homedash/templates/"
install -m 644 packaging/homedash.service packaging/homedash-update.service packaging/homedash-update.path "$ROOT/usr/lib/systemd/system/"
echo "$VERSION" > "$ROOT/usr/lib/homedash/VERSION"
install -m 755 packaging/homedash-update packaging/homedash-enable-screen packaging/homedash-install-model "$ROOT/usr/bin/"

# Skärmbiblioteken, låsta till kända versioner
VENDOR="$ROOT/usr/lib/homedash/vendor"
WAVESHARE=https://raw.githubusercontent.com/waveshareteam/e-Paper/d28b3c4cfc78eef1c6cd6e6e3013654e449d2864/RaspberryPi_JetsonNano/python/lib/waveshare_epd
pip download --quiet --no-deps --only-binary=:all: --dest build/wheels inky==2.7.1 gpiodevice==0.1.0
for wheel in build/wheels/*.whl; do python3 -m zipfile -e "$wheel" "$VENDOR"; done
mkdir -p "$VENDOR/waveshare_epd"
: > "$VENDOR/waveshare_epd/__init__.py"
for file in epdconfig.py epd7in5b_V2.py epd7in5_V2.py epd7in3e.py; do
    curl -fsSL "$WAVESHARE/$file" -o "$VENDOR/waveshare_epd/$file"
done
install -m 755 packaging/postinst packaging/prerm "$ROOT/DEBIAN/"
cat > "$ROOT/DEBIAN/control" <<CONTROL
Package: homedash
Version: $VERSION
Architecture: all
Maintainer: lyzio <noreply@github.com>
Depends: python3, python3-flask, python3-requests, python3-pil, python3-icalendar, python3-recurring-ical-events, fonts-dejavu-core, python3-numpy, python3-libgpiod, python3-spidev, python3-smbus2, python3-gpiozero
Recommends: python3-lgpio
Description: Liten dashboard för hemmet, förberedd för e-ink
CONTROL
dpkg-deb --root-owner-group --build "$ROOT" "homedash_${VERSION}_all.deb"
