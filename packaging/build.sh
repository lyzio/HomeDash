#!/bin/sh
# Bygger homedash_<version>_all.deb. Kör: sh packaging/build.sh 0.1.1
set -eu
VERSION=$1
cd "$(dirname "$0")/.."
ROOT=build/homedash
rm -rf build
install -d -m 755 "$ROOT/DEBIAN" "$ROOT/usr/lib/homedash/templates" "$ROOT/usr/lib/systemd/system" "$ROOT/usr/bin"
install -m 644 app.py render.py sources.py store.py "$ROOT/usr/lib/homedash/"
install -m 644 templates/*.html "$ROOT/usr/lib/homedash/templates/"
install -m 644 packaging/homedash.service "$ROOT/usr/lib/systemd/system/"
install -m 755 packaging/homedash-update "$ROOT/usr/bin/"
install -m 755 packaging/postinst packaging/prerm "$ROOT/DEBIAN/"
cat > "$ROOT/DEBIAN/control" <<CONTROL
Package: homedash
Version: $VERSION
Architecture: all
Maintainer: lyzio <noreply@github.com>
Depends: python3, python3-flask, python3-requests, python3-pil, fonts-dejavu-core
Description: Liten dashboard för hemmet, förberedd för e-ink
CONTROL
dpkg-deb --root-owner-group --build "$ROOT" "homedash_${VERSION}_all.deb"
