# Technical reference and earlier setup notes

[Quick start](../README.md) · [Español](REFERENCE.es.md)

These notes collect the detailed documentation up to 1.2.2, including historical game setups and implementation decisions. For current installation and update instructions, use the quick start above; per-game requirements are maintained in [PORTS.md](PORTS.md).

# Deck Library

Native Linux app that gathers ports, applications and emulated games in one library and manages their Steam shortcuts, per-game settings and controller layouts on Steam Deck. The interface is available in English and Spanish (see [Language](#language)).

**English** · [Español](REFERENCE.es.md)

![Deck Library with a fictional demo library](../assets/screenshot.png)

![Game overview with fictional artwork](../assets/screenshot-game.png)

## Language

The interface comes in English and Spanish. Change it under **Settings → Covers and appearance → Idioma · Language** (Automatic, Español or English) and reopen the app. An existing installation keeps its current language; a new one follows the system language. `DECK_LIBRARY_LANG=en` or `es` overrides the saved choice for one run. Every interface string has an English translation, and a test fails when a new one is added without it.

## Install

In Steam Deck Desktop Mode, extract the archive and double-click **Instalar.sh**, choosing **Run / Ejecutar**. This installs the app and opens it. Alternatively, open a terminal in the extracted folder:

```sh
python3 install.py
```

Open **Deck Library** from the applications menu. On first launch it asks whether to add a desktop shortcut, pin it to the task bar and add it to Steam; Settings → Deck Library shortcuts changes these later. No sudo, ROM downloads, emulator installation or SteamOS filesystem changes. The app installs in `~/Applications/DeckLibrary` and keeps private data separately in `~/.local/share/deck-library`.

Requires Python 3.11+, PyGObject and GTK 3 (available on the Steam Deck used for validation). On other distributions install their `python3-gi`/GTK 3 packages. The core and its tests use only Python's standard library; no pip packages or network service needed.

## Open Deck Library directly from Steam

1. Install and open Deck Library in Desktop Mode. Finish the first-run assistant.
2. In Desktop Mode, click **Add to Steam** beside the top navigation tabs (also available under **Settings → Deck Library in Steam**).
3. If Steam is open, the app shows a persistent pending-changes banner. Finish your other changes, exit Steam once and wait for the banner to disappear. The background worker saves the shortcut and its Deck controls; no per-change restart dialog is shown.
4. Return to Gaming Mode, find **Deck Library** in Steam's library and press **Play**. The shortcut launches the native Linux app fullscreen, with `--gaming` and its navigation template.

Use the right trackpad and right trigger for pointer/click, the D-pad or stick for navigation, **A** to activate, **B** to go back and **LB/RB** to change sections (**X** opens the search keyboard with native controller input). **Steam + X** opens Steam's on-screen keyboard. Physical controller validation in Gaming Mode is still pending; automated tests cover the shortcut, template and 1280×800 interface.

### Add individual games to Steam

Open a game's cover and click the blue **Add to Steam** button. It changes to **Shortcut pending** while queued and **In Steam** after the shortcut is saved. Add several by clicking **Select**, marking covers and using the batch action. Save the queue by exiting Steam once after finishing, then reopen Steam or return to Gaming Mode. Each game gets its own shortcut and can be launched directly from Steam; opening Deck Library first is optional. The game files stay in their current locations.

For a game already in Steam, **Play** uses its existing Steam shortcut and controller identity. **More options → Files and Steam shortcut** provides editing, artwork and removal tools.

## Use

The first launch opens a four-step Spanish onboarding flow: welcome, installation/game detection, artwork provider and library handoff. Discovery runs in the background. Users can add a missing folder or configure an emulator instead of guessing where to start. Repeat onboarding from **Settings**.

The top tabs are **Home**, **Library**, **Port catalog**, **Updates** and **Settings**. Home shows installed ports, actual library totals, storage and discovery tools; choose Home or Library as the startup page under Covers and appearance. Library fills the window with 2:3 portrait cards, platform filters and search. Open a cover for the game overview: a highlighted **Play** button, blue **Add to Steam**, selectable settings cards and a fixed **Apply settings** action. Compact profile cards keep the name, summary, verification and rating visible. Select a card and expand **Profile details** for its objective, source, instructions and changes. Selecting or expanding never writes settings; applying saves them with a backup. The persistent **Controls**, **Content** and **Advanced** tabs open dedicated task pages. Settings cards use the full width and **Community** remains available in the same tab bar. **More options** contains import/export, artwork and shortcut tools. **Select** reveals batch controls only when needed. **Port catalog** uses landscape cards with game artwork, project names and installation actions. Reviewed ROM requirements appear on the card and in search: disc IDs such as SLUS/SCUS, region, revision or required update, depending on the project. Open the card for format details and its source. Unreviewed requirements say **ROM requirements unconfirmed**; this is not a claim of universal ROM compatibility. Colored tags distinguish systems and review status. Compatibility estimates keep their percentage and level text, with green, yellow, orange or red for high, medium, low or very low. **Compatibility guide** explains the ranges and every scoring weight inside the app. This is a heuristic index, not a measured success probability or FPS result. Use **Settings → Installations and folders** to add discovery folders.

Steam changes accumulate in a persistent banner and are saved when Steam closes. No restart prompt interrupts each change. Settings → Add Deck Library to Steam prepares a fullscreen Gaming Mode shortcut with Deck navigation controls. The library also offers portrait cards, thumbnails in list view, platform groups and a read-only conflict report. See [Deck interface](DECK-INTERFACE.md) and [optional community server](../community/README.md). Physical Gaming Mode validation remains a separate check.

### Artwork providers and motion

Automatic artwork uses a personal SteamGridDB API key when configured, then Libretro for supported retro systems and Wikipedia PageImages as a fallback. No account is required for the fallback providers. Only exact normalized matches or explicitly documented edition aliases are auto-selected. A game page offers online search, result selection, a source link and a local file alternative. Wikipedia images may represent a shared article rather than the exact edition's box. SteamGridDB requests static 600x900 community grids; a valid personal API key is required.

All image requests run off the GTK thread and download into private local storage. Remote responses and image sizes are bounded. Failed lookups leave readable placeholder cards. API keys, downloaded images and personal libraries are excluded from public releases and preset/feedback exports. Only game names are sent to artwork search providers. Offline use remains available with cached artwork. Game-page entrances, profile-card states, expanding change previews, task navigation, icon hover feedback and inline save confirmations have bounded animations. They respect the animation preference; no motion loop runs while the app is idle.

References: [SteamGridDB API v2](https://www.steamgriddb.com/api/v2), [Libretro thumbnail service](https://thumbnails.libretro.com/), [MediaWiki PageImages API](https://www.mediawiki.org/wiki/Extension:PageImages#API).

### Supported games and apps

- Existing Linux ports/AppImages/scripts, including Quiver's saved executable selection.
- EmuDeck launchers: Switch/Eden, Wii/GameCube/Dolphin, PS1/DuckStation, PS2/PCSX2, PSP/PPSSPP, Nintendo 3DS/Azahar and Wii U/Cemu.
- Any other emulator/app via a custom command with arguments. Paths with spaces are supported. Commands are passed as argument arrays, never evaluated by a shell.
- Existing WiiCompiled installations in WheelWizard Flatpak use the compiled game directly, not the setup tool.
- Windows games need a configured Wine/Proton launcher (for example a script from Lutris/Heroic); selecting a raw `.exe` is diagnosed rather than pretending it will work.

The automatic scanner deliberately skips updates, DLC, firmware, keys, duplicates and setup programs. It does not cover every emulator's file formats automatically. Manual/custom entries cover the rest; emulators and legal game files must already be installed. Adding an entry is not a promise of emulator compatibility.

### Mods and a game that stays loading

Switch entries have **Usar mods de Eden**. Turning it off builds an isolated configuration using the same NAND, keys, saved games and controller settings, with an empty mod directory. It doesn't remove mods or overwrite Eden's main config. This makes a base-game comparison possible when a mod fails to boot. New entries retain Eden mods by default. The local Mario Kart 8 shortcut uses CTGP again; the no-mod comparison remains available. Managed Eden launches skip AppImage self-update prompts using the bundled updater's `DISABLE_AUTO_UPDATES=1` option; opening Eden normally keeps its existing update preference. Isolated profiles copy the existing lsfg-vk configuration when present.

### Gaming Mode

Generated launchers preserve Steam Input identity and the current display/session. They strip inherited loader/runtime variables before launching native apps or Flatpak and raise a low file-descriptor limit. They never hardcode a physical DISPLAY or send a remote session to the Deck's screen. Native shortcuts disable desktop-layout injection while Steam is running the game.

This addresses common launch-environment problems; a damaged/misconfigured Flatpak graphics extension or a mod/emulator crash still needs diagnosis. Failures show an error instead of silently closing. **Use diagnostics; don't delete saved games to troubleshoot.**

## Features

### Remove Steam shortcuts

The red **Delete** button at the top of a game offers **Library entry only** (keeps files, saves and the Steam shortcut) or **Game and data** (shows exact paths and requires another confirmation before permanent deletion). Restore hidden games from **Tools → Hidden games**. Detection keeps them hidden. Full removal supports managed ports, exclusive port folders in configured roots, verified Prism instances and local ROM files. Shared emulator data, external originals and saves outside the previewed paths are kept. Unverified installations and multi-file playlist formats must be deleted through their launcher.

**Remove from Steam** is on each game page and in the selection bar. It deletes the shortcut from `shortcuts.vdf`, moves its grid images to `grid/.deck-library-backups`, forgets its controller layouts and renumbers the remaining shortcuts. Games, files and saves are not touched, and a timestamped backup of `shortcuts.vdf` is written first. Like additions, removals are queued while Steam is open and applied once it is closed. Shortcuts that disappear from Steam are also dropped from the library on the next scan.

### Controller layouts (DualSense and others)

Steam keeps the Steam Input layout of a non-Steam shortcut in one `configset_controller_<family>.vdf` per controller family. A shortcut that only has an entry for the Deck itself gets a desktop/browser layout when a DualSense, DualShock, Xbox or Switch Pro pad is connected, so the game sees no XInput device. New shortcuts now receive the gamepad template for every family that has none; existing choices are kept. **Controller → Assign controller layout** on a game page replaces the saved layout for that shortcut (a backup of each changed file is kept). Writes need Steam closed. This can be disabled with `fix_controllers` in `settings.json`.

### Updates

The **Updates** page checks, at most every six hours: Deck Library releases on GitHub, the preset catalog, ports installed through Quiver (`version.txt` against the latest release of their repository) and Project-2099. Everything uses HTTPS with size limits. Deck Library can install its own update: the release must include `DeckLibrary-X.Y.Z.tar.gz` and its `.sha256`; the archive is verified, extracted with path checks and installed with `install.py`. Automatic installation of Deck Library updates is on by default and can be switched off on the page; it only runs in Desktop Mode and asks for a restart. Ports installed from the catalog can also update automatically (off by default). Ports installed by Quiver are only reported; Quiver applies them. GitHub allows 60 anonymous API requests per hour; set `GITHUB_TOKEN` to raise the limit. The catalog defaults to `presets/catalog.json` in this repository.

### Port catalog

**Port catalog** merges four sources: Quiver's public lists (`tgeorgiadis/quiver-community-app-catalog`), GithubLauncher's list (`SirDiabo/GHLAppList`, which includes Rexglue/Xbox 360 and system emulators and marks AI-assisted projects), a few built-in recommendations and the user's own repositories (about 255 ports). Both launchers use the same data model, so ports installed by either one (`apps.json`, `Apps/`, `version.txt`, `selected_executable.txt`) are found in any folder under `~/ports` or `~/Applications` and checked for updates. Each entry shows its icon, or box art found by platform, plus category, source and notes; the list can be filtered by category and source.

**Add repository** accepts any GitHub address or `owner/repo`, checks its latest release for a Linux build and keeps it in `custom_ports` of `settings.json`. Extra list files can be added with `catalog_sources` (raw.githubusercontent.com URLs in Quiver's or GithubLauncher's format).

**Install** downloads the latest release asset for Linux x86_64 (AppImage, tar.gz/tar.xz/tar.bz2/tar.zst, ZIP or a bare executable), checks the SHA-256 that GitHub publishes for the asset, extracts it with path and link checks into `~/ports/<folder>` and registers the version, so the library lists it and the updates page can detect new releases. Portable Windows ZIPs and standalone executables are supported through an isolated Proton prefix per port. Setup/MSI installers and source-only projects need an explicit integration; catalog data cannot inject installation scripts. When several executables are possible none is chosen and the game can be added by hand. Updating moves the previous folder to `~/ports/.deck-library-replaced` instead of deleting it.

Originals and ports share a library card, with **ROM found** when the original file is still available. Both entries and files remain intact; **View original** opens the emulated entry and **Show separately** reverses the association. Integrated adapters let users select and validate missing ROM/disc/BIOS files. Other projects identify their own setup assistant or manual preparation. Port details offer **Install with Proton** for portable Windows packages, including x86 releases. The [reviewed projects and requirements](PORTS.md#proyectos-revisados-el-21-de-octubre-de-2026) distinguish package support from gameplay validation.

The recommended Spider-Man entries (`alexbeavs-ps1-ports/spider-man-recomp`, `spider-man-2-enter-electro-recomp`) are setup kits: the user supplies a USA disc (SLUS-00875 and SLUS-01378 Rev 1) and a BIOS, and the kit generates and compiles the game on first start. SteamOS ships no compiler or headers, so these ports run inside the **KDE SDK 6.11 Flatpak** (CMake, Ninja, GCC, Python 3, SDL3/Vulkan/X11/Wayland/ALSA headers). Deck Library asks before installing it once for the user from Flathub (no root, no change to SteamOS), detects kits after installation (`CMakeLists.txt` next to `README-SETUP.txt`) and starts them through `flatpak run --devel` with network, display, audio, input devices and the home folder. A missing SDK is reported as a blocking diagnostic. Installed kits must live under the home folder, which is the only user data the sandbox mounts. Each kit card also compares its requirements with what is already on the Deck: the BIOS is searched by exact SHA-256 in the EmuDeck `bios` folder whatever the file is called, and the disc is checked by Redump-style name against the PlayStation library (a name check only; the kit's wizard verifies the exact dump hash). The kits are pinned to the USA executables, so a PAL disc cannot be used without a separate port. Once a kit has been generated and compiled (its wizard, or `psxrecomp_cli.py generate` and `rebuild` inside the SDK), the library entry points to the built game and keeps the same id.

### Automatic port setup

Everything needed to make a port playable is scripted and starts from **Set up** in the catalog (it also runs right after **Install**). Deck Library finds the disc in the library by the serial inside its `SYSTEM.CNF` (BIN, ISO or CUE; the file name does not matter) and the BIOS by exact SHA-256 in the EmuDeck folder, shows what it found and asks before doing anything:

- **Recompilation kits** (Spider-Man, Spider-Man 2): `verify-disc`, `generate` and `rebuild` of the kit's own CLI inside the KDE SDK Flatpak, then the BIOS choice is stored in `build/bios.cfg`. The entry then starts the built game.
- **OpenPete** (Spyro the Dragon, downloaded from openpete.com and checked against the SHA-256 the site publishes): the AppImage is unpacked once, its game module is pre-built from the disc inside the SDK and the entry starts it in fullscreen with `--disc`.
- **CTR Turbocharged** (ctr.cmzi.uk; the site publishes no hash, only a size, which is checked): the raw MODE2/2352 BIN is copied as `ctr-u.bin` to `~/.local/share/ctr-turbocharged/assets`. On first start the game asks for an optional font (choose *Use Luckiest Guy*) and a graphics preset.

Ports published on their own site are found by reading its page (`resolve_web`); downloads are limited to the hosts `dl.openpete.com` and `ctr.cmzi.uk`, and updates are detected by comparing the published version.

### Zelda ports

Three more built-in entries use the same **Set up** flow:

- **Minish Cap** (Project Picori, `999sian/tmc`): the GBA ROM is found by SHA-1 in `~/Emulation/roms/gba` whatever its file name (USA, Europe or Japan) and copied next to the binary as `baserom.gba`, `baserom_eu.gba` or `baserom_jp.gba`. The European ROM carries Spanish text.
- **A Link to the Past** (`snesrev/zelda3`, pinned commit, built from source): the USA 1.0 ROM is found by SHA-1 in `~/Emulation/roms/snes` (a 512-byte copier header is stripped), Pillow and PyYAML are installed into a local folder, `make` runs inside the KDE SDK and the executable starts there with `SDL_AUDIODRIVER=pulseaudio` (SDL otherwise tries JACK first inside the sandbox and gives up). The aspect ratio is set to 16:10. The game was never released in Spanish.
- **Wind Waker HD** (`ZeldaWWHDRecomp/ZeldaWWHDRecomp`, AppImage verified against the release's SHA-256): the Wii U disc (`.wux`, `.wud` or Cemu `.wua`) is taken from the library. For `.wux`/`.wud` the disc key (matched by the `[USA, WUD]`/`[EUR, WUD]` comment) and the Wii U common key come from Cemu's `keys.txt` in EmuDeck's `bios` folder, are written to private (0600) files in a temporary folder only while the port's own setup runs, and are deleted afterwards; they are never logged or stored. The USA disc includes Spanish.

**Settings → Apply maximum settings for Steam Deck** is the app's one-click maximum-quality profile. It raises DuckStation (5x, PGXP), Dolphin (3x, 16x anisotropic), Azahar (3x, large screen with the small one visible, swap on L4/R4, async shaders) and Eden (async shaders, 16x anisotropic) to what the 1280x800 screen supports, keeping a backup of every file and skipping a running emulator.

Per-game defaults: Eden's Breath of the Wild gets Latin American Spanish, 1x resolution with FSR and normal GPU accuracy; Azahar gets Spanish console language, 3x, large-screen layout (both screens visible) and an app-owned Steam Input layout where L4 sends F9 (swap screens) and R4 F10 (layout) for 3DS shortcuts; Wind Waker HD runs with `WWHD_` environment options (Spanish, 16:10, picture-in-picture GamePad, interpolation, FXAA); Picori with the European ROM uses Spanish and 5x internal scale; the PS1 kits get 4x supersampling, PGXP and the kit's own PGXP / fast-loading / CD-speed mods (the kits' runtime has no frame interpolation or widescreen).

A Link to the Past in Spanish: `deck_library.patching.apply_ups` applies the fan translation's UPS patch (all three CRC32s verified); the result is recognised by SHA-1, built with `restool.py --extract-dialogue` / `--languages=es` and selected with `Language = es`. For the PS1 kits, `psx.deck.display` is a built-in plugin package (framework plugin API: `psx_mod_set_frame_interpolation(0)` with motion-adaptive blending, `psx_mod_set_fixed_display_aspect(16, 10)`) added to the kit's `runtime.cmake` with a backup; it needs the kit to be rebuilt.

Steam artwork: the game detail page has **Steam artwork**, backed by `deck_library.steamart` (SteamGridDB API, vertical and horizontal covers, hero, logo with its position JSON, and icon, in the file layout Decky's SteamGridDB plugin writes). Existing files are kept unless a slot is explicitly replaced, replaced files are backed up, images are validated by magic bytes (PNG/JPEG/WebP, 20 MB limit) and written through the same Steam-closed queue as shortcuts. **Settings → Complete artwork for all Steam shortcuts** (`steamart.complete_missing`) fills only empty slots for every shortcut and reports per game. The app needs the user's own SteamGridDB key; the key embedded in Decky's plugin is reserved for it by its author.

UI: top navigation, portrait game cards, distinct action colours, visible focus and finite transitions (`deck_library/motion.py`: fades, staggered card entrance, slide between library and detail, toasts), all disabled by the animations switch. The per-game settings dialog starts with the emulator's current values read from its own files. `deck_library/wiiupdate.py` updates a Quiver-managed WiiCompiled in place (SHA-256 from the GitHub digest, `install --game`, rollback of the previous setup tool).

A per-game guide (requirements, what the app sets, limits, how to revert) is in [docs/PORTS.md](PORTS.md) (Spanish). `ports.build_spanish_zelda3` applies a UPS translation patch found in Downloads or the SNES ROM folder when its result has the SHA-1 zelda3 expects.

None of these ports exists for A Link Between Worlds, Breath of the Wild or Skyward Sword; those stay emulated.

### Library view

The toolbar filters by platform and by **type** (ports, emulator games, Minecraft instances, Steam shortcuts, custom). Having a port installed does not hide the emulated copy of the same game; **Settings → Originals and ports** lists the ones that share a page and lets you show them separately or send the original to the trash. A catalog port keeps a single library entry with a stable id, an imported Steam shortcut that a managed entry owns is not listed twice, and Minecraft instances are matched with their shortcut by name.

### Per-game settings

**Game settings** edits the allowlisted options of an emulator for one game: resolution, anti-aliasing, texture filtering, PGXP and other fixes, FPS limit, overclock and disc speed-up for DuckStation (`gamesettings/<SERIAL>.ini`); internal resolution and EFB options for Dolphin; Eden and Prism options use the same form. Controls start from the effective value (the game file, else the emulator-wide setting), only changed options are written, and every save keeps a backup that **Restaurar anteriores** reverts. Files are patched line by line, so repeated keys, patches and cheats stay as they were. The DuckStation serial is read from `SYSTEM.CNF` in BIN/ISO/CUE images; for CHD it must be entered in the game's identifier field. DuckStation per-game patches and cheats are not editable yet.

## Steam data and backups

Only the selected Steam account is edited. Existing games, app IDs, tags, artwork and unrelated fields are preserved. Matching legacy shortcuts are updated; repeat additions do not create duplicates. A binary KeyValues parser validates the file before any writes. Each changed library gets a timestamped backup beside `shortcuts.vdf`; writes are atomic and refused while Steam is running or a concurrent edit is detected.

Queued changes and logs stay private. A user service performs deferred writes where systemd is available; outside Steam a detached worker is the fallback. If launched inside Steam and neither service nor worker can detach safely, exit Steam and run `./launch.sh sync --no-wait` from Desktop Mode to finish the saved queue.

## Local / GitHub community presets

GTA IV Complete Edition installations in Steam also expose **GTA IV fix**: a pinned FusionFix 4.0.5/DXVK recipe with SHA-256 verification, complete backups and restore. It keeps the game closed and preserves existing graphics/FPS choices. One Steam Deck OLED user confirmed the resulting experience; sustained FPS were not measured. See [the GTA IV instructions and button API](GTAIV.md).

The [DMC3 Crimson Steam launch notes](DMC3-CRIMSON.md) document a separate, locally boot-tested wrapper and Steam API compatibility fix. This is an integration guide; Crimson installation is not yet a button in Deck Library.

The [Spider-Man: Shattered Dimensions Steam Deck notes](SPIDER-MAN-SHATTERED-DIMENSIONS.md) record the user-confirmed Windows/Proton setup for audio, voices and controls. It is a guide until Deck Library supports Windows/Proton presets.

Game details expose recommended profiles, a change preview, apply/backup/restore, allowlisted export, JSON import and local feedback export. A user-provided HTTPS raw GitHub catalog can be downloaded without write credentials. An optional self-hosted SQLite service supports own accounts, real star ratings and comments. Sharing a profile is explicit and moderated. See [the portable preset format](PRESETS.md).

The initial catalog includes WiiCompiled, Eden profiles for Smash, Mario Kart 8 and three Mario Party games, plus a Prism instance preset with Steam Input recommendations. Profiles explicitly distinguish proposals, boot checks and user confirmations; hardware/version matching does not imply universal FPS or compatibility.

Switch games without a bundled or imported title-specific profile offer three proposals: **Balanced**, **Performance** and **Compatibility**. They use the included profiles as references and require a Title ID; declared compatibility is Eden 0.2.1. Choose a card, expand **View changes** if needed and press **Apply settings**. This saves a backup and writes the profile without opening the game. **Play** is a separate action. **Undo** restores the configuration before the latest application. Existing title-specific profiles keep priority, and each card displays its author's declared testing status. Performance still needs validation per game.

## Discovery, covers and setup

Portrait covers are the default view; list view is available. Local Steam, Quiver, Eden and Prism images and privately downloaded provider artwork are reused. Custom local covers can be selected. Public release artwork uses fictional placeholders; downloaded game artwork is not shipped.

**Settings → Installations and folders** reads EmuDeck paths without executing its settings script, offers manual paths and emulator executable selection, and discovers Prism instances by their folder IDs. Microsoft account files are never read or shared.

**Prepare Mario Kart Wii** uses the official pinned setup 0.2.33 and an optional KDE SDK 6.11 sandbox to compile a supplied PAL RMCP01 image in its own private installation. It applies the known source-level F12 exit fix, stabilizes toolkit links, rebuilds and applies the confirmed 1.5× baseline. It needs Internet and around 20 GB of temporary space; progress and cancellation are visible. Other recompilation projects are not automatically supported by this wizard.

Switch details inventory base, updates, DLC and LayeredFS mods. User-supplied PFS0 NSPs can be hash-validated and registered in Eden's NAND without deleting the originals; ZIP mods are installed with path validation and previous-mod backups. Valid emulator keys/firmware remain the user's responsibility. Registering updates in NAND avoids relying on asynchronous library scanning for direct CLI boots. Native/default and manually chosen Eden config paths are supported; not every Flatpak/AppImage combination was integration-tested.

## Development

```sh
python3 -m unittest discover -s tests -v
./launch.sh scan                     # read-only, prints local paths; don't publish the output
./launch.sh check ENTRY_ID           # local diagnostics
./launch.sh sync --no-wait            # saves only if Steam is already closed
```

GTK is imported only for the graphical interface. Core tests don't require a display. The repository contains code, artwork and documentation only. Do not commit library files, logs, profiles, ROMs, keys, firmware or personal Steam data. Public CI checks the core on Linux.

## Status

Version **1.2.2**. Core tests cover binary Steam preservation, malformed/concurrent writes, command quoting, discovery, launch errors and mod isolation. Desktop and Gaming Mode require separate integration validation; test results are recorded in `docs/VALIDATION.md`. Source and downloadable releases: [GonzaCass/deck-library](https://github.com/GonzaCass/deck-library).

Version 1.0 covers the catalog with install and uninstall, the library, per-game settings, Steam integration and the English and Spanish interface, all covered by automated tests. **Not yet validated:** navigation with a physical gamepad in Gaming Mode and playing an installed port from start to finish; see `docs/V1-CHECKLIST.md` (in Spanish). Release history: [docs/CHANGELOG.md](CHANGELOG.md) and the [published releases](https://github.com/GonzaCass/deck-library/releases).

## Project-2099

The Project-2099 adapter prepares a supplied Xbox 360 ISO (or a ZIP/7z containing one) using the pinned official Beta 4.1 installer under Proton. PS3 images are rejected before downloads. Includes a proposed 720p / 60 FPS profile, Steam shortcuts and installed-port discovery. Gameplay validation remains pending. [Spanish version](#español).

## Community accounts and update progress

**Community → My account → Create account / Sign in** opens the configured Keycloak device authorization page in the browser. The desktop app never asks for the account password. Anonymous browsing works without an account; writing requires a session. **Share my settings → Review my settings → Publish profile** exports only allowlisted values and submits the reviewed profile for moderation. Each user can leave one editable 1–5 star rating and comment per public profile. An unrated proposal is labelled **Sin valoraciones**. The server includes the packaged profiles as proposals, without inventing reviews or performance measurements.

Eden cards offer **Balanced**, **Performance** (0.75×) and **Quality** (1.5×), plus compatibility profiles. Title-specific settings keep their original values in the balanced card. These are proposals, not universal performance guarantees. Known emulator-version checks still apply.

Catalog and update rows show download progress, percentage and estimated time from measured bytes. Compilation shows its current phase without an invented completion percentage. Completed/error state stays in that port's row during the current session. Completed installs invalidate stale update notices. Tab changes reuse the existing library and catalog; native SDL2 input supplements Steam's navigation template in Gaming Mode.

## Port management

Discovery identifies installed variants before offering another installation. The library offers reversible hiding or confirmed trashing of original disc images, with shared-file checks. Downloads have inline cancellation/dismissal. The catalog combines the current Quiver API, legacy lists and an independent curated list, tracks real addition/release dates and includes a bundled factual fallback index. Sources: [Quiver API client](https://github.com/tgeorgiadis/quiver-launcher/blob/main/Services/QuiverCatalogClient.cs), [independent list](https://github.com/Sebastrion/awesome-unofficial-pc-ports).

Project-2099 updates download verified installer/payload assets from the official release, install in a temporary folder, preserve UserData and retain the complete old installation. Beta 5 changes engines; old renderer settings and mods stay in that backup. Game shortcut Proton arguments are preserved. The update button does not launch the game. Live Beta 5 gameplay validation is pending; automated tests exercise staging, backup, preservation and failure recovery using a simulated installer.

Included playtested profiles are labelled with their actual test level and take precedence over custom imports in the primary cards. Portrait artwork fills its canvas without side bands.

### Accounts inside the app

Open **Account** (the account icon in the top bar), or **Community → My account** from a game. **Sign in** and **Create account** open Deck Library’s account forms inside the app. Registration requires email verification on the public service. Password recovery is available from the sign-in form. Browsing profiles does not require an account.

Keycloak handles passwords, registration requirements and recovery. Its forms run in a separate, ephemeral WebKit process; the application receives only its own revocable community session. Sessions are checked when opening Account; expired sessions are cleared. Closing the access panel cancels polling and closes the embedded browser.

On Steam Deck the embedded view reuses an installed GNOME Flatpak runtime when available. Otherwise the app offers to install the component from Flathub, or continue in the browser. The app selects X11 when available for GTK embedding; an explicit Wayland override uses the browser fallback. In Gaming Mode, use the D-pad/stick to move, A to select, B to cancel access and **Steam + X** for the keyboard. Physical controller navigation still needs confirmation on the Deck.

### Controller navigation

The focused game has a bright border and a highlighted title/card. The left stick and D-pad navigate the actual rows and columns; A opens the game, B returns to the same card, X opens the search keyboard and LB/RB change tabs. The right stick scrolls the current view. Moving through the library keeps the focused card visible and does not check games for batch operations. Focus survives artwork refreshes.

Deck Library’s Steam Deck layout now uses native gamepad input on both sticks, with mouse control on the right trackpad. Upgrading refreshes only Deck Library’s existing template, with a backup; it does not change Steam configsets or other games’ layouts. Close and reopen Deck Library from Steam to reload its layout. A custom layout remains selected if you chose one. The physical controls still require confirmation on the Deck; automated coverage includes a real SDL virtual controller driving the GTK interface.

### Focus and button indicators

The focus marker now follows every control: Play, profiles, settings, menus and dialogs. It is restored when the game view refreshes. **B / Circle** closes the current menu or dialog, returns from a game section to its overview and then returns to the library. Button badges show both Deck and PlayStation names (**A / Cross**, **B / Circle**) with contextual actions. Secondary hints adapt to compact windows; dialogs keep Select and Back visible. The marker follows logical focus, so it does not depend on the desktop theme’s button focus style.

### Catalog metadata

The current public Quiver API supplies game titles, project names, descriptions and artwork. Catalog rows show the game title first and the port name underneath; search matches either name. Current API metadata takes priority over older lists. Portrait artwork supports larger files, falls back to project icons and exact game/platform artwork, and retries failed downloads after one hour. The catalog cache refreshes once on upgrade to load the additional metadata. Projects from independent lists may lack these fields.

### Single-window workflows

Notices, confirmations, artwork, local file selection, account, community and setup tools are pages inside the main application window. They create no secondary GTK windows and do not resize the Gaming Mode surface. Action buttons remain outside the scrolling body. Back/B/Circle returns through nested tasks and restores focus. Tasks that explicitly disable closing cannot be cancelled with Back. Existing synchronous task handlers use a GLib loop on the embedded page; rendering and background work continue. Launcher failures are recorded locally and shown inside Deck Library when it is running or next opened, without launching a system error dialog.

The header includes **Add to Steam**, using the existing pending Steam queue. The header scrolls horizontally on compact windows. Explicit actions that open Steam, emulator settings, external documentation or an external sign-in fallback still open their respective applications.

### Port details and independent game identities

Catalog cards open an internal detail page rather than starting installation. The page identifies the original game separately from the port, shows source descriptions, requirements and available release metadata, and exposes installation/update as explicit actions. Transfer controls remain outside the clickable card body.

The [independent list](https://github.com/Sebastrion/awesome-unofficial-pc-ports) stores game identities in HTML summary headings. The parser now retains them and each project description, without leaking one heading into another. Exact identities can reuse artwork and console metadata from Quiver’s public games endpoint. Platform artwork lookup also supports GBA, Nintendo 64, Super Nintendo and Xbox. Tools and unknown games are not matched by project-name guesses. The catalog cache refreshes once after upgrading.

### Charcoal styling and Deck interactions

Panels use neutral charcoal surfaces, softly rounded corners, fewer permanent borders and no decorative shadows. Primary action colors and explicit controller focus remain visible. The update badge has independent active/inactive tab styles and tested text contrast above 4.5:1.

Search fields advertise X / Square for the keyboard. GTK text entries use INHIBIT_OSK; the Steam keyboard is requested explicitly through the same keyboard URI used by SDL, from X, the search icon or A on a text field. Physical text input remains available. [GTK input hints](https://docs.gtk.org/gtk3/flags.InputHints.html), [SDL keyboard implementation](https://github.com/libsdl-org/SDL/blob/SDL2/src/video/x11/SDL_x11keyboard.c).

GTK kinetic touch scrolling is enabled, with a capture-phase drag fallback for touches exposed as mouse events by Steam. The fallback claims a gesture only after a movement threshold, so short taps remain available to buttons. Focus scrolling uses content coordinates and the full card bounds, including its caption, instead of the already-scrolled viewport coordinates.

Completed changes and errors use a larger, dismissible eight-second notice inside the main window. Transient progress remains inline. Physical validation of SteamOS keyboard hints and touch translation is still required.

Integrated profiles occupy the relevant Equilibrado/Rendimiento/Calidad slots and retain their original settings. WiiCompiled’s confirmed Quality profile remains the default selection; two lower-resolution variants are explicit untested proposals. Verification requires an exact match of the bundled game, adapter, settings and test metadata. An imported author's claim is shown separately and cannot inherit the integrated verification label.

Community profiles have a dedicated, always-expanded preview with ratings and links to details/comments. Additional local and compatibility profiles are visible in a separate section. Profile changes remain close to the three primary cards. Community browsing stacks its panes on compact displays.

## Installing, uninstalling and review

- **Several games per release:** when a project publishes one AppImage per game, the app installs all of them and each appears in the library under its own name. OpenRA uses this today (Red Alert, Tiberian Dawn and Dune 2000). Anyone who already had OpenRA with a single game sees **Install all games** in the catalog.
- **Uninstall:** each installed port has **Uninstall** in the catalog and on its page. The folder moves to `~/ports/.deck-library-removed` (saves stored inside it go with it and can be recovered from there; nothing is deleted), the game leaves the library and, if it was in Steam, its shortcut, artwork and controller layout are removed.
- **Review:** every catalog card says **Reviewed** (built-in recommendations and projects with a reviewed recipe) or **Unreviewed** (external lists). The first install of an unreviewed port asks for confirmation once.
- **Nested archives and multi-tool packages:** a ZIP that only wraps a tar.gz is opened, and when a package ships several tools the project's launcher is chosen.
- The 1.0 conditions and their status are in [docs/V1-CHECKLIST.md](V1-CHECKLIST.md) (in Spanish).

## Account, updates and Steam artwork

- **Account:** while nobody is signed in, the top bar shows **Sign up or sign in** and each game page repeats the button next to "Share my settings". Once signed in, the bar shows the user name. The session is stored in `~/.local/share/deck-library/community-session.json` (mode 0600) and survives closing and reopening the app, until the user signs out or the service rejects it.
- **Community settings:** a game page shows Deck Library's three standard profiles on top, with the verified mark where it applies. The community section lists only profiles people uploaded; the profiles Deck Library already ships are not repeated there. "Other profiles" is left for ones the user imported or saved.
- **Updates:** each port shows the first lines of its notes, and **What's new** opens with the gamepad (collapsible sections now take focus and open with A, including **Update options** and the cover provider).
- **Floating labels:** with a gamepad (Gaming Mode) tooltips are turned off, because without a mouse they stayed stuck over the page that opened under the idle pointer; with a mouse, a game's full name only appears when the title is cut off.
- **Opening a game:** no banner covers the game page any more; the button says "Opening…" and the footer names the game. A game that is in Steam is opened through Steam, which may show its own "Starting game" notice while it starts.
- **Icon and Steam artwork:** Deck Library ships a new icon and its own artwork (portrait cover, banner, background and logo) for its Steam shortcut; it is applied when the shortcut is added and, in Desktop Mode, to the existing one, and it only fills empty slots: an image the user chose is never replaced. The icon and five Steam artwork slots use the Deck Library PNG pack. `tools/import_art.py` imports the archive without changing the original PNGs; see the [artwork map](ARTWORK.md).

## References

[WiiCompiled](https://github.com/patchzyy/Wiicompiled), [Eden](https://git.eden-emu.dev/eden-emu/eden), [Flatpak launch/extension implementation](https://github.com/flatpak/flatpak/blob/main/common/flatpak-run.c). This project is independent of Valve, EmuDeck, Quiver and those emulators.
