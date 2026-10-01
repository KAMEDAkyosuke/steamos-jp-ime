#!/bin/bash
# Installs steamos-jp-ime into ~/.local.
#
#   curl -fsSL https://raw.githubusercontent.com/KAMEDAkyosuke/steamos-jp-ime/main/install.sh | bash
#   or, from a checkout:  ./install.sh

set -euo pipefail

REPO_RAW="https://raw.githubusercontent.com/KAMEDAkyosuke/steamos-jp-ime/main"
PREFIX="${HOME}/.local"
FILES=(
    "bin/steamos-jp-ime"
    "lib/steamos-jp-ime/passthrough-engine.py"
)

missing=()
for f in /usr/bin/ibus-daemon /usr/lib/ibus/ibus-x11 /usr/bin/ibus /usr/bin/dbus-run-session; do
    [[ -x "$f" ]] || missing+=("$f")
done
python3 -c 'import gi; gi.require_version("IBus", "1.0")' 2>/dev/null || missing+=("python3 IBus bindings")
if ((${#missing[@]})); then
    echo "steamos-jp-ime: required components are missing: ${missing[*]}" >&2
    echo "This tool relies on the ibus packages shipped with SteamOS." >&2
    exit 1
fi

# Use the files next to this script only when it runs from a checkout, not
# when piped from curl (the current directory could contain anything).
src_dir=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
    src_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

for f in "${FILES[@]}"; do
    mkdir -p "$tmp/$(dirname "$f")"
    if [[ -n "$src_dir" && -f "$src_dir/$f" ]]; then
        cp "$src_dir/$f" "$tmp/$f"
    else
        curl -fsSL "$REPO_RAW/$f" -o "$tmp/$f"
    fi
done
for f in "${FILES[@]}"; do
    install -D -m 755 "$tmp/$f" "$PREFIX/$f"
done

TARGET="$PREFIX/bin/steamos-jp-ime"
echo "Installed: $TARGET ($("$TARGET" version))"
echo
echo "Add this to the game's Steam launch options (Properties > General):"
echo
echo "    $TARGET %command%"
echo
echo "If the launch options already contain %command%, put the path right before it."
