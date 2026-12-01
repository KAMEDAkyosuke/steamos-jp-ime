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

If $STEAMOS_JP_IME_COMMIT_SOCKET is set, text written to that unix socket is
committed to the focused input context (used by the stick keyboard). The
socket replies "ok", or "no-focus" when no input context has the focus. Each
newline in the text is sent as a press of the Enter key, and each "\\b" as a
press of BackSpace. While no client window is focused ibus-daemon focuses its
own fallback context, so "ok" can still mean the text went nowhere.
"""

import os
import sys

import gi

gi.require_version("IBus", "1.0")
from gi.repository import Gio, GLib, GObject, IBus  # noqa: E402

ENGINE_NAME = "steamos-jp-passthrough"
DEBUG = bool(os.environ.get("STEAMOS_JP_IME_DEBUG"))
COMMIT_SOCKET = os.environ.get("STEAMOS_JP_IME_COMMIT_SOCKET")
MAX_COMMIT_BYTES = 64 * 1024


class PassthroughEngine(IBus.Engine):
    __gtype_name__ = "SteamOSJPPassthroughEngine"

    # The engine instance whose input context has the focus, if any.
    focused = None

    def do_focus_in(self):
        if DEBUG:
            print(f"focus in {id(self):x}", file=sys.stderr, flush=True)
        PassthroughEngine.focused = self

    def do_focus_out(self):
        if DEBUG:
            print(f"focus out {id(self):x}", file=sys.stderr, flush=True)
        if PassthroughEngine.focused is self:
            PassthroughEngine.focused = None

    def do_destroy(self):
        if PassthroughEngine.focused is self:
            PassthroughEngine.focused = None
        IBus.Engine.do_destroy(self)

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


# Control characters in the text that are sent as key presses instead:
# character -> (keyval, evdev key code; IBus key codes are evdev codes).
CONTROL_KEYS = {
    "\n": (IBus.KEY_Return, 28),
    "\b": (IBus.KEY_BackSpace, 14),
}


def commit_with_keys(engine, text):
    """Commit text, turning each character in CONTROL_KEYS into a key press."""
    part = []

    def flush():
        if part:
            engine.commit_text(IBus.Text.new_from_string("".join(part)))
            part.clear()

    for ch in text:
        if ch in CONTROL_KEYS:
            flush()
            keyval, keycode = CONTROL_KEYS[ch]
            engine.forward_key_event(keyval, keycode, 0)
            engine.forward_key_event(keyval, keycode, IBus.ModifierType.RELEASE_MASK)
        else:
            part.append(ch)
    flush()


def start_commit_server(path):
    """Commit whatever is written to the unix socket at path."""
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    service = Gio.SocketService()
    old = os.umask(0o077)
    try:
        service.add_address(Gio.UnixSocketAddress.new(path), Gio.SocketType.STREAM,
                            Gio.SocketProtocol.DEFAULT, None)
    finally:
        os.umask(old)

    def incoming(_service, conn, _source):
        try:
            stream = conn.get_input_stream()
            data = b""
            while len(data) <= MAX_COMMIT_BYTES:
                chunk = stream.read_bytes(4096, None).get_data()
                if not chunk:
                    break
                data += chunk
            text = data[:MAX_COMMIT_BYTES].decode("utf-8", "replace")
            engine = PassthroughEngine.focused
            if not text:
                reply = b"empty\n"
            elif engine is None:
                reply = b"no-focus\n"
            else:
                commit_with_keys(engine, text)
                reply = b"ok\n"
            if DEBUG:
                print(f"commit {text!r}: {reply.decode().strip()}", file=sys.stderr, flush=True)
            conn.get_output_stream().write_all(reply, None)
            conn.close(None)
        except GLib.Error as e:
            print(f"commit socket: {e.message}", file=sys.stderr, flush=True)
        return True

    service.connect("incoming", incoming)
    service.start()
    return service


def main():
    IBus.init()
    bus = IBus.Bus()
    if not bus.is_connected():
        print("cannot connect to ibus daemon", file=sys.stderr)
        return 1

    loop = GLib.MainLoop()
    bus.connect("disconnected", lambda *_: loop.quit())
    # systemd stops us with SIGTERM; quit cleanly so the socket is removed.
    import signal
    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: loop.quit() or False)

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
    service = start_commit_server(COMMIT_SOCKET) if COMMIT_SOCKET else None
    loop.run()
    if service:
        service.stop()
        try:
            os.unlink(COMMIT_SOCKET)
        except FileNotFoundError:
            pass
    return status["code"]


if __name__ == "__main__":
    sys.exit(main())
