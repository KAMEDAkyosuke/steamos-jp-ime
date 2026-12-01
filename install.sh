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
    "lib/steamos-jp-ime/controller.py"
    "lib/steamos-jp-ime/stick-keyboard.py"
    "lib/steamos-jp-ime/mozc_client.py"
    "lib/steamos-jp-ime/build-mozc.sh"
    "lib/steamos-jp-ime/mozc/ibus-engine-mozc-wrapper"
    "lib/steamos-jp-ime/mozc/mozc-helper-wrapper"
    "lib/steamos-jp-ime/mozc/ibus_config.textproto"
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
    mode=755
    [[ "$f" == *.textproto || "$f" == */controller.py || "$f" == */mozc_client.py ]] && mode=644
    install -D -m "$mode" "$tmp/$f" "$PREFIX/$f"
done

TARGET="$PREFIX/bin/steamos-jp-ime"
echo "Installed: $TARGET ($("$TARGET" version))"

# Mozc (for --mozc) is built here; it is not needed for plain use, so a
# failure only disables --mozc.
MOZC_DIR="$PREFIX/lib/steamos-jp-ime/mozc"
want="$(sed -n 's/^readonly MOZC_COMMIT="\(.*\)"$/\1/p' "$PREFIX/lib/steamos-jp-ime/build-mozc.sh")"
if [[ -x "$MOZC_DIR/ibus-engine-mozc" && -x "$MOZC_DIR/mozc_emacs_helper" \
      && "$(cat "$MOZC_DIR/VERSION" 2>/dev/null)" == "$want" ]]; then
    echo "Mozc is up to date."
else
    echo
    echo "Building Mozc. This takes several minutes and downloads about 2 GB (removed afterwards)."
    if "$PREFIX/lib/steamos-jp-ime/build-mozc.sh" "$MOZC_DIR"; then
        echo "Mozc is ready."
    else
        echo "Mozc could not be built; --mozc will not work. Everything else does." >&2
    fi
fi

echo
echo "Add this to the game's Steam launch options (Properties > General):"
echo
echo "    $TARGET %command%"
echo
echo "To convert with Mozc instead of Anthy while the game runs:"
echo
echo "    $TARGET --mozc %command%"
echo
echo "If the launch options already contain %command%, put the path right before it."
