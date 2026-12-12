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

## Rutor

Under Admin → Allmänt väljer du två till fem rutor (laddpris, väder, träning, kalender, gubben,
spotpris, nedräkning, egen JSON, RSS) och
ordningen. Samma upplägg gäller på webben och e-ink.

Under Admin → Färger väljer du färg för varje värde, webben och e-ink var för sig. Kalendrarnas
färger väljs under Kalendrar.

## Gubben

Gå till `http://<din-pi>/pet`, välj gubbe (Hermes, vikingen, kaffeälskaren eller konstnären) och lägg
ett ägg. Byter du senare kommer den nya vid nästa kläckning. Sidan kräver ingen pinkod.


- En vecka går måndag till söndag. Baren är full vid 90 träningsminuter från Intervals.
  En manuell matning ger en fjärdedel, högst en per dag.
- Ägget kläcks en måndag efter minst en vecka. Sedan fyra klarade veckor per stadie, upp till stadie 5.
- Missad vecka: sur veckan efter, och tillväxten förskjuts två veckor. Två missade veckor i rad: den dör
  och måste återupplivas för hand (börjar om som ägg).
- Vacation mode pausar hunger och tillväxt.
- En fullvuxen gubbe dör av ålder vid nyår, och ett nytt ägg läggs.

För att en liten språkmodell ska skriva meningarna (annars används färdiga):

    curl -LsSf https://llama.app/install.sh | sh     # utan sudo
    sudo homedash-install-model

## E-ink-skärm

Inky Impression 7.3", Waveshare 7.3" (E), 7.5" (B) och 7.5" svartvit är förberedda, men inte provade mot
riktig hårdvara.

1. Montera skärmen med Pi:n avstängd.
2. Kör `sudo homedash-enable-screen inky` (eller `waveshare`) och sedan `sudo reboot`.
3. Välj skärmen under Admin, fliken E-ink.

Andra skärmar kan hämta bilden från `/bild.png`, även i 800×600:
`/bild.png?skarm=bw&storlek=800x600` (`skarm`: `inky6`, `bwr` eller `bw`).

Paketet innehåller skärmbiblioteken från [Pimoroni](https://github.com/pimoroni/inky) och
[Waveshare](https://github.com/waveshareteam/e-Paper), båda under MIT-licens.
