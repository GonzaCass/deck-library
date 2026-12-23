# End-to-end checks of the Steam Deck UI

They open the built UI (`deck-ui/dist`) at 1280×800 against a demo bridge with a throwaway home folder, so no real library is read or changed. They cover every sidebar section (content, no sideways scroll, no script or HTTP errors), library filters and search, the game page, favourites and settings through the bridge, controller keys (Q/E for L1/R1, arrows, Enter, Escape) and the ports catalogue.

```bash
cd deck-ui
npm ci
npm run build
npx playwright install chromium
npx playwright test
```

`npx playwright test` starts `python3 app.py bridge --demo` itself (set `PYTHON` to use another interpreter). To use a bridge that is already running, set `DECK_BRIDGE=<port>:<token>` from its first output line. Screenshots of each section land in `e2e/results/`.

Not covered here: installing a port (downloads), checking for updates (network), Steam shortcuts, game launch and LAN transfers with Deckstop. Those need a Steam Deck.
