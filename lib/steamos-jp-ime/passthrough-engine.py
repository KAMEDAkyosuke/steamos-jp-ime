#!/usr/bin/env python3
"""IBus engine that commits non-ASCII characters from key events as text.

In Game Mode, Steam's on-screen keyboard composes Japanese itself and then
"types" each finished character by remapping a key to that character's
keysym. Wine passes such characters on as plain WM_CHAR messages, which some
games (e.g. Diablo IV) read through the ANSI code page, so they arrive as
"?" or garbage. With the game connected over XIM, the key reaches this engine
first: non-ASCII characters are committed as IME text (which Wine passes on
as an IME result string that the game reads as Unicode), everything else is
left for the game to handle normally.

Connects to the ibus daemon in $IBUS_ADDRESS, registers itself and becomes
the global engine.
"""

import os
import sys

import gi

gi.require_version("IBus", "1.0")
from gi.repository import GLib, GObject, IBus  # noqa: E402

ENGINE_NAME = "steamos-jp-passthrough"
DEBUG = bool(os.environ.get("STEAMOS_JP_IME_DEBUG"))


class PassthroughEngine(IBus.Engine):
    __gtype_name__ = "SteamOSJPPassthroughEngine"

    def do_process_key_event(self, keyval, keycode, state):
        try:
            return self._process_key(keyval, keycode, state)
        except Exception as e:  # noqa: BLE001 - never leave a key unanswered
            print(f"error handling key 0x{keyval:x}: {e}", file=sys.stderr, flush=True)
            return False

    def _process_key(self, keyval, keycode, state):
        # PyGObject returns the gunichar as a str ("\x00" when there is none).
        ch = IBus.keyval_to_unicode(keyval)
        if DEBUG:
            print(f"key keyval=0x{keyval:x} keycode={keycode} state=0x{state:x} char={ch!r}",
                  file=sys.stderr, flush=True)
        if not ch or ord(ch) < 0x80:
            return False
        if not state & IBus.ModifierType.RELEASE_MASK:
            self.commit_text(IBus.Text.new_from_string(ch))
        return True


def main():
    IBus.init()
    bus = IBus.Bus()
    if not bus.is_connected():
        print("cannot connect to ibus daemon", file=sys.stderr)
        return 1

    loop = GLib.MainLoop()
    bus.connect("disconnected", lambda *_: loop.quit())

    factory = IBus.Factory.new(bus.get_connection())
    factory.add_engine(ENGINE_NAME, GObject.type_from_name(PassthroughEngine.__gtype_name__))

    component = IBus.Component(
        name="org.steamos_jp_ime.Passthrough",
        description="steamos-jp-ime passthrough engine",
        version="0.1",
        license="MIT",
        author="steamos-jp-ime",
        homepage="https://github.com/KAMEDAkyosuke/steamos-jp-ime",
        command_line="",
        textdomain="",
    )
    component.add_engine(IBus.EngineDesc(
        name=ENGINE_NAME,
        longname="SteamOS JP passthrough",
        description="Commit characters typed by Steam's on-screen keyboard",
        language="ja",
        license="MIT",
        author="steamos-jp-ime",
        icon="",
        layout="us",
    ))
    bus.register_component(component)
    # ibus-daemon finds the factory for a component through this bus name.
    bus.request_name(component.get_name(), 0)
    # Selecting the engine makes ibus-daemon call back into our factory, so it
    # has to happen asynchronously once the main loop is running.
    status = {"code": 0}

    def selected(bus_, result):
        try:
            if not bus_.set_global_engine_async_finish(result):
                raise RuntimeError("rejected")
        except Exception as e:  # noqa: BLE001
            print(f"cannot select {ENGINE_NAME}: {e}", file=sys.stderr)
            status["code"] = 1
            loop.quit()

    GLib.idle_add(lambda: bus.set_global_engine_async(ENGINE_NAME, -1, None, selected) and False)
    loop.run()
    return status["code"]


if __name__ == "__main__":
    sys.exit(main())
