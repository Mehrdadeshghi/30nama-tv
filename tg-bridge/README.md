# 30nama Telegram-Brücke

Videos, die ihr in Telegram an euren eigenen Bot schickt oder weiterleitet, erscheinen in 30nama unter **„تلگرام“** und
laufen **direkt aus der Telegram-Cloud** auf dem Fernseher. Auf dem TV wird nichts gespeichert, das Handy kann danach aus
sein, und dieser Dienst speichert **keine Videos**, nur eine kleine Liste (Name, Größe, Nachrichten-ID).

```
Telegram ──MTProto──> tg-bridge (Docker, dieser Ordner) ──HTTP mit Range──> 30nama auf Samsung / LG
```

Warum kein „serverless“ Bot: Über die normale Bot-API darf ein Bot nur Dateien bis 20 MB laden. Größere Videos gehen nur
über MTProto, also ein Programm, das dauerhaft läuft. Dafür reicht jedes Gerät mit Docker, das immer an ist
(Home-Assistant-Rechner, Raspberry Pi, NAS oder ein VPS). Zu Hause ist am besten: Das Video geht dann direkt durchs Heimnetz.

## Einrichten (einmalig, ca. 10 Minuten)

1. **Bot anlegen:** In Telegram **@BotFather** öffnen → `/newbot` → Name und Benutzername wählen → den **Token** notieren.
2. **API-Zugang:** https://my.telegram.org → mit der eigenen Telefonnummer anmelden → *API development tools* → beliebige
   App anlegen → **api_id** und **api_hash** notieren.
3. **Auf dem Gerät mit Docker:**
   ```sh
   git clone https://github.com/Mehrdadeshghi/30nama-tv.git
   cd 30nama-tv/tg-bridge
   cp .env.example .env
   nano .env        # API_ID, API_HASH, BOT_TOKEN eintragen
   docker compose up -d --build
   docker compose logs -f     # zeigt "bot @… ready" und "listening on 8090"
   ```
4. **Am Fernseher:** 30nama → Seitenleiste **„تلگرام“** → Adresse eingeben, z. B. `http://192.168.1.10:8090`
   (IP des Geräts aus Schritt 3) → es erscheint ein QR-Code.
5. **QR-Code mit dem Handy scannen** → Telegram öffnet den Bot → **Start**. Der Fernseher ist verbunden, und dieser
   Telegram-Nutzer darf ab jetzt Videos schicken. Weitere Familienmitglieder: am Fernseher in „تلگرام“ auf **„افزودن نفر“**
   (Person hinzufügen) gehen und den QR-Code ebenfalls scannen, oder dem Bot `/start <ADMIN_CODE>` schicken, falls in `.env` gesetzt.

Danach: Video in Telegram an den Bot **weiterleiten** → nach wenigen Sekunden steht es auf jedem verbundenen Fernseher.
Vorspulen, Drehen und „Weiterschauen ab der letzten Stelle“ gehen wie bei den anderen Videos.

## Gut zu wissen

- Läuft der Dienst auf einem VPS statt zu Hause, besser mit Domain und HTTPS davor (z. B. nginx/Caddy), weil der
  Zugangsschlüssel des Fernsehers in der Adresse steht.
- Aktualisieren: `git pull && docker compose up -d --build`
- Tests: `pip install -r requirements.txt pytest pytest-aiohttp && python -m pytest -q`
