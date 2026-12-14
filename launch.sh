#!/usr/bin/env bash
set -euo pipefail
base="$(cd "$(dirname "$0")" && pwd)"

ui_mode="${DECK_LIBRARY_UI_MODE:-}"
if [ -z "$ui_mode" ] && [ "${DECK_LIBRARY_GTK:-0}" != "1" ]; then
    settings_file="${DECK_LIBRARY_DATA_DIR:-$HOME/.local/share/deck-library}/settings.json"
    if [ -f "$settings_file" ] && grep -qE '"ui_mode"\s*:\s*"legacy"' "$settings_file"; then
        ui_mode="legacy"
    else
        ui_mode="modern"
    fi
fi

if [ "${DECK_LIBRARY_GTK:-0}" != "1" ] && [ "$ui_mode" != "legacy" ]; then
    export DECK_LIBRARY_APP="$base/app.py"
    if [ -n "${SteamAppId:-}${SteamGameId:-}" ]; then
        export WEBKIT_DISABLE_DMABUF_RENDERER="${WEBKIT_DISABLE_DMABUF_RENDERER:-1}"
    fi
    for bin in "$base/appdir/AppRun" "$base/deck-library" "$base/DeckLibrary.AppImage" "$base/deck-ui/src-tauri/target/release/deck-library"; do
        if [ -x "$bin" ]; then
            exec "$bin" "$@"
        fi
    done
fi

if [ -n "${DISPLAY:-}" ]; then
    export GDK_BACKEND="${GDK_BACKEND:-x11}"
fi
exec /usr/bin/python3 "$base/app.py" "$@"
