# Games, homebrew and saved pages on a PS5

[Español](#español)

Deck Library copies games and the files emulators need from the Deck to a PS5 on the same network. It also installs and updates the homebrew apps and `.elf` files of the console, and opens the pages they serve. A PC is not needed.

The PS5 has to run homebrew already, with an FTP server on port 2121. Emulators and ports are read from `/data/homebrew`. Deck Library does not unlock a console, and it does not include games, BIOS files, keys or firmware.

1. Start the FTP server on the PS5.
2. In Deck Library, open **PS5** in the menu and select **Search**. Leave the address empty to look for the console on the network, or enter it, for example `192.168.1.30`.
3. In **Games**, choose where the games will be played, select them and choose **Send the selected ones**.
4. For BIOS files, Switch keys and firmware, open **BIOS, keys and firmware** in the same section. It lists only what the installed emulators do not have yet.

| Console | Emulator on the PS5 |
| --- | --- |
| PlayStation | SwanStationPS5 |
| PlayStation 2 | PS5SX2 |
| PSP | PS5SXP, PSP5 |
| Switch | ProsperoEden |
| Switch 2 | Mariachii |
| GameCube, Wii | Porpoise |
| Nintendo 64 | Mupen64Plus |
| Super Nintendo | Snes9x |
| NES | FCEUmm |
| Game Boy Advance | PS5GBAX |
| Game Boy, Game Boy Color | GBCXY |
| Mega Drive, Master System, Game Gear, Mega-CD | Genesis Plus GX |
| Dreamcast | PSFlyCast |
| PC Engine, PC Engine CD | Beetle PCE |
| Neo Geo | FBNeo |

Ports that need one game are listed too, with the edition each one asks for. The game is recognised by its contents, not by its name.

- Nothing on the PS5 is replaced. A game appears under its name only when it is complete, and a cancelled transfer leaves nothing half copied.
- A Switch game travels with its newest update and its DLC. A disc with tracks travels with all of them.
- Some FTP servers do not say how much space is free. If the PS5 fills up, the transfer stops and says so.
- Files go to the internal storage. If ProsperoEden uses a folder on another drive, copy them by hand.
- Whether a game runs depends on the emulator. Saves are copied from the PS5 to the Deck, not the other way.

![Games to send to the PS5](../assets/screenshots/en/ps5-games.png)

### Copies of the saves

![Saves of each user of the PS5](../assets/screenshots/en/ps5-saves.png)

**Saves** keeps copies of the saves of the PS5 on the Deck, apart for each user of the console. It covers the PS5 and PS4 games of each one, and homebrew apps, which use the same saves for every user.

- Choose the user, select the games and choose **Copy the selected ones**, or copy all of them. Close the games on the PS5 first.
- Each copy is a new one and never replaces another. A file that did not change takes no extra space.
- Copies are in `~/.local/share/deck-library/ps5-saves`, with a `version.json` that names the user, the game and the date of each save.
- The PS5 encrypts the saves of its games. The copy only works for the same console and the same user, and Deck Library cannot put it back yet.
- A backup that the console makes by itself of the same save is not copied.

### Install homebrew and .elf files

![Homebrew that can be installed](../assets/screenshots/en/ps5-install.png)

**Install** lists what can be added, by type. Homebrew comes from the open catalogue of [ProsperoStore](https://prosperostore.net), and `.elf` files from the [list Payload Manager uses](https://github.com/itsPLK/ps5-payloads-mirror).

- Each file is downloaded from the GitHub release of its project and must match the SHA-256 of the list.
- Only native apps are offered. Other stores are left out, because each one brings its own list.
- An app whose title ID is already on the console is shown as installed and is not touched. Two different apps can share a title ID; the list names the one that is there.
- `.elf` files need Payload Manager on the PS5. They are not set to load at start-up.

### Updates

![New versions of what the PS5 has](../assets/screenshots/en/ps5-updates.png)

![What changed in a version, in large text](../assets/screenshots/en/notes.png)

**Updates** compares the installed apps and `.elf` files with the versions their projects publish. For an app that is in the ProsperoStore catalogue, the version reviewed there is used, even when the app does not say which project it comes from. Apps that are not there and do not say it are listed without a version to install. **See changes** shows the notes of each version.

- Saves and settings are kept. The replaced version stays on the PS5, to go back to it from the same page.
- Before updating a homebrew app, its files are compared with the new version and only the ones that changed are sent. Each one is checked on the PS5 before it is used.
- Close the app on the PS5 before updating it. An updated `.elf` is used the next time it is loaded.
- Files that patch the system or load others, such as kstuff, etaHEN, ShadowMountPlus or an ELF loader, are never installed or updated from here. The right build depends on the firmware.

### Pages

Some `.elf` files and homebrew apps serve a page, such as the one of Payload Manager. The ones that are open appear at the top of the PS5 section and open in the browser. They are remembered under **Pages**, where they can be forgotten. If one is missing, search every port there; it can take a minute.

## Español

Deck Library copia juegos, y los archivos que piden los emuladores, de la Deck a una PS5 en la misma red. También instala y actualiza los homebrews y archivos `.elf` de la consola, y abre las páginas que levantan. No hace falta una PC.

La PS5 ya tiene que poder abrir homebrews, con un servidor FTP en el puerto 2121. Los emuladores y ports se leen de `/data/homebrew`. Deck Library no desbloquea consolas, y no incluye juegos, BIOS, claves ni firmware.

1. Activar el servidor FTP en la PS5.
2. En Deck Library, abrir **PS5** en el menú y elegir **Buscar**. Dejar la dirección vacía para buscar la consola en la red, o escribirla, por ejemplo `192.168.1.30`.
3. En **Juegos**, elegir dónde se van a jugar, marcar los juegos y elegir **Pasar los marcados**.
4. Para las BIOS, las claves y el firmware de Switch, abrir **BIOS, claves y firmware** en la misma sección. Muestra solo lo que los emuladores instalados todavía no tienen.

La tabla de arriba indica qué emulador usa cada consola. También aparecen los ports que necesitan un juego, con la edición que pide cada uno. El juego se reconoce por su contenido, no por su nombre.

- No se reemplaza nada en la PS5. Un juego aparece con su nombre recién cuando está completo, y un envío cancelado no deja nada a medias.
- Un juego de Switch viaja con su última actualización y sus DLC. Un disco con pistas viaja con todas.
- Algunos servidores FTP no informan el espacio libre. Si la PS5 se llena, el envío se detiene y lo avisa.
- Los archivos van al almacenamiento interno. Si ProsperoEden usa una carpeta de otro disco, hay que copiarlos a mano.
- Que un juego funcione depende del emulador. Las partidas se copian de la PS5 a la Deck, no al revés.

![Juegos para pasar a la PS5](../assets/screenshots/es/ps5-games.png)

### Copias de las partidas

![Partidas de cada usuario de la PS5](../assets/screenshots/es/ps5-saves.png)

**Partidas** guarda en la Deck copias de las partidas de la PS5, separadas por usuario de la consola. Incluye los juegos de PS5 y PS4 de cada uno, y los homebrews, que usan las mismas partidas para todos los usuarios.

- Elegir el usuario, marcar los juegos y elegir **Copiar las marcadas**, o copiarlas todas. Cerrar antes los juegos en la PS5.
- Cada copia es nueva y nunca reemplaza a otra. Un archivo que no cambió no ocupa espacio de más.
- Las copias están en `~/.local/share/deck-library/ps5-saves`, con un `version.json` que indica el usuario, el juego y la fecha de cada partida.
- La PS5 cifra las partidas de sus juegos. La copia sirve solo para la misma consola y el mismo usuario, y Deck Library todavía no puede devolverla.
- El respaldo que la consola hace por su cuenta de la misma partida no se copia.

### Instalar homebrews y archivos .elf

![Homebrews que se pueden instalar](../assets/screenshots/es/ps5-install.png)

**Instalar** muestra lo que se puede agregar, por tipo. Los homebrews salen del catálogo abierto de [ProsperoStore](https://prosperostore.net) y los archivos `.elf`, de la [lista que usa Payload Manager](https://github.com/itsPLK/ps5-payloads-mirror).

- Cada archivo se descarga de la versión publicada por su proyecto en GitHub y tiene que coincidir con el SHA-256 de la lista.
- Solo se ofrecen aplicaciones nativas. Las otras tiendas quedan afuera, porque cada una trae su propia lista.
- Una aplicación cuyo identificador ya está en la consola aparece como instalada y no se toca. Dos aplicaciones distintas pueden compartir identificador; la lista nombra la que está.
- Los archivos `.elf` necesitan Payload Manager en la PS5. No quedan para cargarse solos al encenderla.

### Actualizaciones

![Versiones nuevas de lo que tiene la PS5](../assets/screenshots/es/ps5-updates.png)

![Los cambios de una versión, en letra grande](../assets/screenshots/es/notes.png)

**Actualizaciones** compara las aplicaciones y los archivos `.elf` instalados con las versiones que publican sus proyectos. Si una aplicación está en el catálogo de ProsperoStore, se usa la versión revisada de ahí, aunque la aplicación no diga de qué proyecto viene. Las que no están en el catálogo ni lo dicen aparecen sin una versión para instalar. **Ver cambios** muestra las notas de cada versión.

- Las partidas y los ajustes se conservan. La versión reemplazada queda en la PS5, para volver a ella desde la misma página.
- Antes de actualizar un homebrew, se comparan sus archivos con la versión nueva y se envían solo los que cambiaron. Cada uno se comprueba en la PS5 antes de usarlo.
- Cerrar la aplicación en la PS5 antes de actualizarla. Un `.elf` actualizado se usa la próxima vez que se carga.
- Los archivos que modifican el sistema o cargan otros, como kstuff, etaHEN, ShadowMountPlus o un cargador de ELF, nunca se instalan ni se actualizan desde acá. La versión correcta depende del firmware.

### Sitios

Algunos archivos `.elf` y homebrews levantan una página, como la de Payload Manager. Las que están abiertas aparecen arriba en la sección PS5 y se abren en el navegador. Quedan guardadas en **Sitios**, donde se pueden olvidar. Si falta alguna, buscar ahí en todos los puertos; puede tardar un minuto.
