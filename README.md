<h1 align="center">Deck Library</h1>

<p align="center">
  <img src="assets/steam/banner.png" alt="Deck Library" width="720">
</p>

<p align="center">Ports, emulated games and Minecraft instances. One library for Steam Deck.</p>

<p align="center">
  <a href="https://github.com/GonzaCass/deck-library/releases/latest"><img src="https://img.shields.io/github/v/release/GonzaCass/deck-library?style=flat-square&amp;color=7764d8" alt="Latest release"></a>
  <a href="https://github.com/GonzaCass/deck-library/actions/workflows/test.yml"><img src="https://github.com/GonzaCass/deck-library/actions/workflows/test.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-4b9f82?style=flat-square" alt="MIT license"></a>
</p>

<p align="center">
  <a href="https://github.com/GonzaCass/deck-library/releases/latest"><strong>Download</strong></a> ·
  <a href="LEEME.md">Español</a> ·
  <a href="docs/README.md">Documentation</a> ·
  <a href="https://github.com/GonzaCass/deck-library/issues">Report an issue</a>
</p>

## 🎮 One place for your games

- **My games:** EmuDeck games, installed ports and Prism Launcher instances, with covers and filters by console.
- **Get ports:** browse, install and update supported projects. Each port says which files it needs, where they go and what is missing.
- **PC:** receive games and saves over the home network with [Deckstop for Windows](docs/DECKSTOP.md).
- **PS5:** send your games, BIOS files, Switch keys and firmware [straight to a PS5](docs/PS5.md) with homebrew emulators or ports, install or update its homebrew, and keep copies of its saves for each user.
- **Requests:** ask for a game or a port and report problems from the app.
- **Game page:** profiles, covers, Steam shortcut, controller, files and repairs for each game. [Windows compatibility](docs/COMPATIBILITY.md).
- **Tools:** extract ISO and NUP files, convert XCI or NSP, find duplicates and manage folders and Steam shortcuts.

![Home with fictional demo games](assets/screenshots/en/home.png)

<details>
<summary>More screenshots</summary>

![My games](assets/screenshots/en/library.png)

![Get ports](assets/screenshots/en/ports.png)

![Game page](assets/screenshots/en/game.png)

![Send games to a PS5](assets/screenshots/en/ps5-games.png)

![Copies of the saves of each user of a PS5](assets/screenshots/en/ps5-saves.png)

![Install homebrew on a PS5](assets/screenshots/en/ps5-install.png)

![Requests](assets/screenshots/en/requests.png)

![Tools](assets/screenshots/en/tools.png)

</details>

## 🚀 Install

1. Switch the Deck to **Desktop Mode** and download the archive from [the latest release](https://github.com/GonzaCass/deck-library/releases/latest).
2. Extract it, open the folder and double-click **Instalar.sh**. Choose **Run**.
3. Open **Deck Library** and choose **Find my games**.
4. To change the desktop, task bar and Steam shortcuts, open **Settings → Tools → Deck Library shortcuts**.

If the file opens as text, run `python3 install.py` in that folder. Requires Python 3.11+, included in SteamOS, and 600 MB of free space. No sudo or pip installation is needed on the validated Steam Deck setup.

## 🎬 Video tutorial

[![Video: Deck Library tutorial by MG TUTORIALES](https://i.ytimg.com/vi/Yh_-cPddPZA/hqdefault.jpg)](https://www.youtube.com/watch?v=Yh_-cPddPZA)

[**How to install compiled games on the Steam Deck with Deck Library**](https://www.youtube.com/watch?v=Yh_-cPddPZA), a Spanish-language video by [MG TUTORIALES](https://www.youtube.com/@moisesgb7753). Thanks to Moises for the tutorial.

## 🕹️ Use it from Steam

1. In Desktop Mode, open **Settings → Tools → Deck Library shortcuts** and add it to Steam.
2. If Steam is open, the change waits until Steam closes.
3. Return to **Gaming Mode**, find **Deck Library** in Steam and press **Play**.

To add a game instead, open its cover and choose **Add to Steam**. Each game can then launch directly from Steam.

**Controls:** left stick or D-pad to move · A to select · B to go back · X to search · Y for favorites · L1/R1 to change section · SELECT to fold the menu. The bottom bar shows the buttons for Xbox, PlayStation or Nintendo controllers. Touch and trackpad also work.

## 🔄 Already installed?

Open Deck Library in **Desktop Mode** and look at **Updates**. With automatic updates on, the new version installs by itself; close the app and open it again. Running the installer from the latest release does the same. The library, profiles, settings and account are kept.

The app and desktop icon update with the installation. Previous official Steam artwork is refreshed automatically; custom images and pending manual choices stay intact. Steam changes are saved when Steam closes, with backups.

<details>
<summary>Original files, compatibility and accounts</summary>

Ports may require a specific ROM, disc revision, BIOS or extracted game files. The app detects supported originals or asks for their location. It does not include game files.

The compatibility percentage is a metadata-based index, not measured gameplay performance. Each port’s **Compatibility** section explains the available evidence; the catalog percentage remains an estimate.

An account is needed to publish or rate community settings. The local library and local profiles can be used without signing in. Some projects still require manual preparation; [requirements and supported routes](docs/PORTS.md) describe those cases.

</details>

## 📖 More

[Documentation](docs/README.md) · [Promo images](https://github.com/GonzaCass/deck-library/tree/main/promo) · [Ports and requirements](docs/PORTS.md) · [Profiles](docs/PRESETS.md) · [Release notes](docs/CHANGELOG.md) · [Validation](docs/VALIDATION.md)

Found a problem? **Requests → Report a problem** sends it from the app. A [GitHub issue](https://github.com/GonzaCass/deck-library/issues) also works.

[MIT license](LICENSE). Independent project; not affiliated with Valve or the emulator and port projects it integrates.
