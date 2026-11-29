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

- **Library:** discover EmuDeck games, installed ports and Prism Launcher instances, with portrait covers and platform filters.
- **Ports:** browse, install and update supported projects. Check original-file requirements and choose missing files during setup.
- **Windows compatibility:** inspect runtime components, prepare missing dependencies in the game’s prefix and use Proton recommendations from confirmed profiles. [Details](docs/COMPATIBILITY.md).
- **Game settings:** compare compact profiles, expand their details and apply changes with a backup.
- **Community:** share per-game settings, ratings and comments from the app.
- **Validated games:** gameplay reports tied to a repository and version, with known limitations. Compare alternative ports from the catalog and check whether the installed variant was tested.
- **Help:** follow the first-use guide and prepare a bug report.
- **Steam:** add individual games or Deck Library itself, with artwork and controller navigation in Gaming Mode.

Gameplay reports are under **More (•••) → Verified**. The guide and bug reports are under **More → Help**. Community profiles are inside each game; registration and sign-in are under **Account**. Game-specific repairs appear in the game details.

![Library with fictional demo games](assets/screenshots/en/library.png)

<details>
<summary>See the game settings view</summary>

![Game settings with fictional demo artwork](assets/screenshots/en/game.png)


![Update notes with fictional demo data](assets/screenshots/en/updates.png)

</details>

## 🚀 Install

1. Switch the Deck to **Desktop Mode** and download the archive from [the latest release](https://github.com/GonzaCass/deck-library/releases/latest).
2. Extract it, open the folder and double-click **Instalar.sh**. Choose **Run**.
3. Complete the setup assistant and review the detected games.
4. On first launch, Deck Library asks whether to add a desktop shortcut, pin it to the task bar and add it to Steam. This can be changed later in **Settings → Deck Library shortcuts**.

If the file opens as text, run `python3 install.py` in that folder. Requires Python 3.11+ and GTK 3/PyGObject. No sudo or pip installation is needed on the validated Steam Deck setup.

## 🎬 Video tutorial

[![Video: Deck Library tutorial by MG TUTORIALES](https://i.ytimg.com/vi/Yh_-cPddPZA/hqdefault.jpg)](https://www.youtube.com/watch?v=Yh_-cPddPZA)

[**How to install compiled games on the Steam Deck with Deck Library**](https://www.youtube.com/watch?v=Yh_-cPddPZA), a Spanish-language video by [MG TUTORIALES](https://www.youtube.com/@moisesgb7753). Thanks to Moises for the tutorial.

## 🕹️ Use it from Steam

1. In Desktop Mode, open **More (•••) → Add to Steam**. This action appears only while Deck Library has no shortcut or pending addition.
2. If Steam is open, changes stay in the pending banner. Exit Steam once to save them.
3. Return to **Gaming Mode**, find **Deck Library** in Steam and press **Play**.

To add a game instead, open its cover and choose **Add to Steam**. Each game can then launch directly from Steam.

**Controls:** left stick/D-pad to move · right stick to scroll · bumpers to change tabs. The bottom bar shows confirm, back and keyboard buttons for the selected controller layout. Touch and trackpad also work.

## 🔄 Already installed?

Open Deck Library in **Desktop Mode**. Update checks run automatically; **Updates** shows their status and expandable release notes. Preferences are under **Settings → Automatic updates**. Automatic app installation is enabled by default in Desktop Mode; reopen the app after installation. Re-running the latest installer is also supported and keeps the library, profiles and settings.

The app and desktop icon update with the installation. Previous official Steam artwork is refreshed automatically; custom images and pending manual choices stay intact. Steam changes are saved when Steam closes, with backups.

<details>
<summary>Original files, compatibility and accounts</summary>

Ports may require a specific ROM, disc revision, BIOS or extracted game files. The app detects supported originals or asks for their location. It does not include game files.

The compatibility percentage is a metadata-based index, not measured gameplay performance. Each port’s **Compatibility** section explains the available evidence; the catalog percentage remains an estimate.

An account is needed to publish or rate community settings. The local library and local profiles can be used without signing in. Some projects still require manual preparation; [requirements and supported routes](docs/PORTS.md) describe those cases.

</details>

## 📖 More

[Documentation](docs/README.md) · [Promo images](https://github.com/GonzaCass/deck-library/tree/main/promo) · [Ports and requirements](docs/PORTS.md) · [Profiles](docs/PRESETS.md) · [Release notes](docs/CHANGELOG.md) · [Validation](docs/VALIDATION.md)

Found a problem? **More → Help → Report a problem** prepares a redacted diagnostic preview and a ZIP to attach to a [GitHub issue](https://github.com/GonzaCass/deck-library/issues). Sending diagnostics to the project is optional. Review the contents before sharing.

[MIT license](LICENSE). Independent project; not affiliated with Valve or the emulator and port projects it integrates.
