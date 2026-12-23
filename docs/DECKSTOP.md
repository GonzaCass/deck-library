# Deckstop integration

[Español](#español)

This preview connects Deck Library to [Deckstop for Windows](https://github.com/GonzaCass/deckstop) on the same local network.

1. Open **Send from PC** in Deck Library and select **Generate code**. In Deckstop, open **Steam Deck** and enter the address and code.
2. In Deckstop, select **Send to Steam Deck** from a game or port. Choose the Deck Library folder or a custom destination.
3. To carry progress across devices, choose the actual save folders on both systems. For a shared emulator folder, select the mode that matches saves to the ROM filename. If both sides change the same file, choose which version to keep in Deckstop.

A supported ROM still needs an emulator or core on SteamOS. Ports need a compatible build and any original data required by the project. The receiver runs while Deck Library is open.

The folders to mirror are chosen in Deckstop and travel from the PC to the Deck. New games appear in the library when the transfer ends. Saves for EmuDeck go to the folders its emulators use. Saves that are only sorted by console are kept in `~/DeckLibrary/partidas`, because no emulator reads them from there. A replaced save or setting is backed up first.

### Install the branch preview

Download this branch as a ZIP from GitHub, extract it on the Deck, and run `Instalar.sh` in Desktop Mode. Close Deck Library before updating. The installer keeps the existing library and settings.

## Español

Esta versión preliminar vincula Deck Library con [Deckstop para Windows](https://github.com/GonzaCass/deckstop) en la misma red local.

1. En Deck Library, abrir **Pasar desde la PC** y elegir **Generar código**. En Deckstop, entrar a **Steam Deck** e ingresar la dirección y el código.
2. En la ficha de un juego o port en Deckstop, elegir **Enviar a Steam Deck**. Usar la carpeta de Deck Library o seleccionar otro destino.
3. Para continuar una partida entre equipos, elegir las carpetas de guardados que usa cada emulador. Si la carpeta es compartida, usar el modo que filtra los guardados por el nombre de la ROM. Si el mismo archivo cambió en ambos equipos, elegir qué versión conservar desde Deckstop.

Las ROMs compatibles requieren un emulador o núcleo en SteamOS. Cada port requiere una compilación compatible y los datos originales que pida su proyecto. La recepción funciona mientras Deck Library está abierta.

Las carpetas del espejo se eligen en Deckstop y van de la PC a la Deck. Los juegos nuevos aparecen en la biblioteca al terminar. Las partidas para EmuDeck van a las carpetas que usan sus emuladores. Las que solo están ordenadas por consola quedan en `~/DeckLibrary/partidas`, porque ningún emulador las lee de ahí. Antes de reemplazar una partida o un ajuste se guarda una copia.

### Instalar la versión de esta rama

Descargar esta rama como ZIP desde GitHub, extraerla en la Deck y ejecutar `Instalar.sh` en modo Escritorio. Cerrar Deck Library antes de actualizar. El instalador conserva la biblioteca y los ajustes existentes.
