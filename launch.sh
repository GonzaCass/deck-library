#!/bin/sh
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
# Prefer the 60fps Rust + Tauri v2 Steam Deck UI when bundled alongside app.py
if [ "${DECK_LIBRARY_GTK:-0}" != "1" ]; then
    export DECK_LIBRARY_APP="$base/app.py"
    if [ -n "${SteamAppId:-}${SteamGameId:-}" ]; then
        export WEBKIT_DISABLE_DMABUF_RENDERER="${WEBKIT_DISABLE_DMABUF_RENDERER:-1}"
    fi
    for bin in "$base/deck-library" "$base/DeckLibrary.AppImage" "$base/deck-ui/src-tauri/target/release/deck-library"; do
        if [ -x "$bin" ]; then
            exec "$bin" "$@"
        fi
    done
fi
if [ -n "${DISPLAY:-}" ]; then
    export GDK_BACKEND="${GDK_BACKEND:-x11}"
fi
exec /usr/bin/python3 "$base/app.py" "$@"
