# Deck Library artwork

`deck-ui/scripts/render-art.mjs` draws the icon and the Steam artwork from one vector mark: the half ring and button of the Deck, with three books in the gap.

| Use | File |
| --- | --- |
| Desktop icon | `assets/icon.svg` |
| Window and Steam icon | `assets/icon.png`, `assets/steam/icon.png`, `deck-ui/public/app-icon.png`, `deck-ui/src-tauri/icons` |
| Mark without background | `assets/brand.png` |
| Steam logo, portrait, horizontal capsule and hero | `assets/steam/logo.png`, `portrait.png`, `banner.png`, `hero.png` |

Adding Deck Library to Steam fills empty artwork slots. The installer also replaces previous official artwork, recognized by the exact SHA-256 hashes in `assets/steam/previous-defaults.json`. Custom images and pending manual choices are preserved, and an absent or invalid history never authorizes a replacement. Only shortcuts managed by Deck Library change; their launch commands and controls stay untouched. Artwork is written with Steam closed, and previous files are backed up in the account's `grid/.deck-library-backups` directory.

Before changing the drawing, add the hashes of the current `assets/steam` images to `previous-defaults.json`. Then run, from `deck-ui`:

```sh
node scripts/render-art.mjs
```

`icon.ico` is made from `icon.png` with any converter that writes several sizes.

## Español

`deck-ui/scripts/render-art.mjs` dibuja el icono y el arte de Steam a partir de una sola figura vectorial: el medio aro y el botón de la Deck, con tres libros en el corte.

El instalador actualiza el icono del escritorio y renueva el arte oficial anterior de Steam, reconocido por su SHA-256. Se conservan las imágenes personalizadas y las elecciones manuales pendientes. Los cambios se guardan con Steam cerrado y con respaldo de los archivos anteriores.
