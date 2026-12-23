# Screenshots — 2.0.0

Captured at 1280×800 with a temporary library of fictional games, original vector
covers and sample update data. **Get ports** shows the public catalog and its covers.
The images do not represent gameplay validation or a personal library.

## English

[Home](../assets/screenshots/en/home.png) · [My games](../assets/screenshots/en/library.png) · [Get ports](../assets/screenshots/en/ports.png) · [Game page](../assets/screenshots/en/game.png) · [Updates](../assets/screenshots/en/updates.png) · [Send from PC](../assets/screenshots/en/sync.png) · [Requests](../assets/screenshots/en/requests.png) · [Settings](../assets/screenshots/en/settings.png) · [Tools](../assets/screenshots/en/tools.png)

## Español

Capturas a 1280×800 con una biblioteca temporal de juegos ficticios, carátulas
vectoriales originales y datos de actualización de ejemplo. **Conseguir ports** muestra
el catálogo público y sus carátulas. Las imágenes no representan pruebas de juego ni una
biblioteca personal.

[Inicio](../assets/screenshots/es/home.png) · [Mis juegos](../assets/screenshots/es/library.png) · [Conseguir ports](../assets/screenshots/es/ports.png) · [Ficha del juego](../assets/screenshots/es/game.png) · [Actualizaciones](../assets/screenshots/es/updates.png) · [Pasar desde la PC](../assets/screenshots/es/sync.png) · [Solicitudes](../assets/screenshots/es/requests.png) · [Ajustes](../assets/screenshots/es/settings.png) · [Herramientas](../assets/screenshots/es/tools.png)

## Reproduce

From the repository, on Linux with Python, Node and `rsvg-convert`:

```sh
cd deck-ui && npm ci && npm run build && cd ..
python3 tools/preview_ui.py --language en --port 47832 &   # prints the port and token
python3 tools/preview_ui.py --language es --port 47831 &
cd deck-ui && node scripts/capture.mjs en=47832:TOKEN es=47831:TOKEN
```
