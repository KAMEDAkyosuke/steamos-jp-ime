#!/bin/bash
# Removes steamos-jp-ime from ~/.local and its settings.
# Remember to remove the path from your games' Steam launch options as well.

set -u

PREFIX="${HOME}/.local"

if [[ -x "$PREFIX/bin/steamos-jp-ime" ]]; then
    "$PREFIX/bin/steamos-jp-ime" stop >/dev/null 2>&1
    "$PREFIX/bin/steamos-jp-ime" mozc off >/dev/null 2>&1
fi

rm -f "$PREFIX/bin/steamos-jp-ime"
rm -rf "$PREFIX/lib/steamos-jp-ime"
rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/steamos-jp-ime"
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/dconf/steamos_jp_ime"
rm -rf "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/steamos-jp-ime"

echo "steamos-jp-ime has been removed."
echo "Remove '$PREFIX/bin/steamos-jp-ime' from the Steam launch options of your games."
