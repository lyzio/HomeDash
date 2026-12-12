# HomeDash

Liten dashboard för Raspberry Pi: billigaste laddningen idag och vädret från SMHI, förberedd för e-ink (800×480).

## Installera

Ladda ner `.deb`-filen från senaste releasen till din Pi och kör:

    sudo apt install ./homedash_*_all.deb

Öppna `http://<din-pi>:8080`, gå till **Admin** och välj pinkod direkt.

## Uppdatera

    sudo homedash-update

Inställningarna ligger i `/var/lib/homedash` och ligger kvar vid uppdatering.
