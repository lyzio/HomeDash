# HomeDash

Liten dashboard för Raspberry Pi: laddpris, väder från SMHI, träning från Intervals och dagens kalender, förberedd för e-ink (800×480).

## Installera

Ladda ner `.deb`-filen från senaste releasen till din Pi och kör:

    sudo apt install ./homedash_*_all.deb

Öppna `http://<din-pi>`, gå till `/admin` och välj pinkod direkt.

Admin finns på `http://<din-pi>/admin`. Data hämtas i bakgrunden: laddpris och kalender var 10:e minut,
träning var 15:e, väder var 30:e och tema varje timme.

## Uppdatera

Tryck **Uppdatera** under Admin, eller kör:

    sudo homedash-update

I **Admin** väljer du vilket fält i laddningens JSON som blir pris och namn, och skriver egen rubrik.

Inställningar och senast hämtad data ligger i `/var/lib/homedash` och finns kvar vid uppdatering och om nätet går ner.
