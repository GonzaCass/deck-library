# Deckstop integration

[Español](#español)

Deck Library connects to [Deckstop for Windows](https://github.com/GonzaCass/deckstop) on the same local network.

1. Open **PC** in Deck Library and select **Generate code**. In Deckstop, open **Steam Deck** and enter the address and code.
2. In Deckstop, select **Send to Steam Deck** from a game or port. Choose the Deck Library folder or a custom destination.
3. To carry progress across devices, choose the actual save folders on both systems. For a shared emulator folder, select the mode that matches saves to the ROM filename. If both sides change the same file, choose which version to keep in Deckstop.

A supported ROM still needs an emulator or core on SteamOS. Ports need a compatible build and any original data required by the project. The receiver runs while Deck Library is open.

The folders to mirror are chosen in Deckstop and travel from the PC to the Deck. New games appear in the library when the transfer ends. Saves for EmuDeck go to the folders its emulators use. Saves that are only sorted by console are kept in `~/DeckLibrary/partidas`, because no emulator reads them from there. A replaced save or setting is backed up first.

While Deck Library is open, a linked PC can also list and read the original games, BIOS files, Switch keys and firmware of the Deck, so Deckstop 2.2 or later can pass them to a PS5. It cannot change or delete them. A PC that is not linked cannot see them. The Deck can also [send them on its own](PS5.md).

## Español

Deck Library se vincula con [Deckstop para Windows](https://github.com/GonzaCass/deckstop) en la misma red local.

1. En Deck Library, abrir **PC** y elegir **Generar código**. En Deckstop, entrar a **Steam Deck** e ingresar la dirección y el código.
2. En la ficha de un juego o port en Deckstop, elegir **Enviar a Steam Deck**. Usar la carpeta de Deck Library o seleccionar otro destino.
3. Para continuar una partida entre equipos, elegir las carpetas de guardados que usa cada emulador. Si la carpeta es compartida, usar el modo que filtra los guardados por el nombre de la ROM. Si el mismo archivo cambió en ambos equipos, elegir qué versión conservar desde Deckstop.

Las ROMs compatibles requieren un emulador o núcleo en SteamOS. Cada port requiere una compilación compatible y los datos originales que pida su proyecto. La recepción funciona mientras Deck Library está abierta.

Las carpetas del espejo se eligen en Deckstop y van de la PC a la Deck. Los juegos nuevos aparecen en la biblioteca al terminar. Las partidas para EmuDeck van a las carpetas que usan sus emuladores. Las que solo están ordenadas por consola quedan en `~/DeckLibrary/partidas`, porque ningún emulador las lee de ahí. Antes de reemplazar una partida o un ajuste se guarda una copia.

Mientras Deck Library está abierta, una PC vinculada también puede listar y leer los juegos originales, las BIOS, las claves y el firmware de Switch de la Deck, para que Deckstop 2.2 o posterior los pase a una PS5. No puede cambiarlos ni borrarlos. Una PC sin vincular no los ve. La Deck también puede [enviarlos por su cuenta](PS5.md#español).
