# Screenshots — 2.7.0

Captured at 1280×800 with a temporary library of fictional games, original vector
covers and sample update data. **Get ports** shows the public catalog and its covers.
The PS5 is a sample one, with public homebrew, invented users and the public catalogue.
The images do not represent gameplay validation or a personal library.

## English

[Home](../assets/screenshots/en/home.png) · [My games](../assets/screenshots/en/library.png) · [Get ports](../assets/screenshots/en/ports.png) · [Game page](../assets/screenshots/en/game.png) · [Updates](../assets/screenshots/en/updates.png) · [PC](../assets/screenshots/en/sync.png) · [PS5 games](../assets/screenshots/en/ps5-games.png) · [PS5 saves](../assets/screenshots/en/ps5-saves.png) · [PS5 install](../assets/screenshots/en/ps5-install.png) · [PS5 updates](../assets/screenshots/en/ps5-updates.png) · [What changed](../assets/screenshots/en/notes.png) · [Requests](../assets/screenshots/en/requests.png) · [Settings](../assets/screenshots/en/settings.png) · [Tools](../assets/screenshots/en/tools.png)

## Español

Capturas a 1280×800 con una biblioteca temporal de juegos ficticios, carátulas
vectoriales originales y datos de actualización de ejemplo. **Conseguir ports** muestra
el catálogo público y sus carátulas. La PS5 es de ejemplo, con homebrews públicos, usuarios inventados y
el catálogo público. Las imágenes no representan pruebas de juego ni una
biblioteca personal.

[Inicio](../assets/screenshots/es/home.png) · [Mis juegos](../assets/screenshots/es/library.png) · [Conseguir ports](../assets/screenshots/es/ports.png) · [Ficha del juego](../assets/screenshots/es/game.png) · [Actualizaciones](../assets/screenshots/es/updates.png) · [PC](../assets/screenshots/es/sync.png) · [Juegos para la PS5](../assets/screenshots/es/ps5-games.png) · [Partidas de la PS5](../assets/screenshots/es/ps5-saves.png) · [Instalar en la PS5](../assets/screenshots/es/ps5-install.png) · [Actualizar en la PS5](../assets/screenshots/es/ps5-updates.png) · [Cambios de una versión](../assets/screenshots/es/notes.png) · [Solicitudes](../assets/screenshots/es/requests.png) · [Ajustes](../assets/screenshots/es/settings.png) · [Herramientas](../assets/screenshots/es/tools.png)

## Reproduce

From the repository, on Linux with Python, Node and `rsvg-convert`:

```sh
cd deck-ui && npm ci && npm run build && cd ..
python3 tools/preview_ui.py --ps5 --language en --port 47832 &   # prints the port and token
python3 tools/preview_ui.py --ps5 --language es --port 47831 &
cd deck-ui && node scripts/capture.mjs en=47832:TOKEN es=47831:TOKEN
```
