# HomeDash

Liten dashboard för Raspberry Pi: billigaste laddningen idag och vädret från SMHI, förberedd för e-ink (800×480).

## Installera

Ladda ner `.deb`-filen från senaste releasen till din Pi och kör:

    sudo apt install ./homedash_*_all.deb

Öppna `http://<din-pi>:8080`, gå till **Admin** och välj pinkod direkt.

## Uppdatera

    sudo homedash-update

I **Admin** väljer du vilket fält i laddningens JSON som blir pris och namn, och skriver egen rubrik.

Inställningar och senast hämtad data ligger i `/var/lib/homedash` och finns kvar vid uppdatering och om nätet går ner.
