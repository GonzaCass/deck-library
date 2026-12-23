#!/usr/bin/env bash
set -euo pipefail
base="$(cd "$(dirname "$0")" && pwd)"

export DECK_LIBRARY_APP="$base/app.py"
if [ -n "${SteamAppId:-}${SteamGameId:-}" ]; then
    export WEBKIT_DISABLE_DMABUF_RENDERER="${WEBKIT_DISABLE_DMABUF_RENDERER:-1}"
fi
for bin in "$base/appdir/AppRun" "$base/deck-library" "$base/DeckLibrary.AppImage" "$base/deck-ui/src-tauri/target/release/deck-library"; do
    if [ -x "$bin" ]; then
        exec "$bin" "$@"
    fi
done

# Source checkouts and packages without the compiled window.
if [ -n "${DISPLAY:-}" ]; then
    export GDK_BACKEND="${GDK_BACKEND:-x11}"
fi
exec /usr/bin/python3 "$base/app.py" "$@"
