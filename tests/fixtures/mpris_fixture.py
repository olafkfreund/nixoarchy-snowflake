#!/usr/bin/env python3
"""Two independently controllable MPRIS players on the caller's session bus."""
import os
import signal
import sys
from pathlib import Path

from gi.repository import Gio, GLib
from PIL import Image

PREFIX = "org.mpris.MediaPlayer2"
PATH = "/org/mpris/MediaPlayer2"
PLAYER = PREFIX + ".Player"

XML = """<node>
  <interface name="org.mpris.MediaPlayer2.Player">
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="Metadata" type="a{sv}" access="read"/>
    <property name="CanControl" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <method name="Play"/><method name="Pause"/><method name="Next"/>
  </interface>
</node>"""


class Instance:
    def __init__(self, name, artist, titles, art, own=True):
        self.name = name
        self.artist = artist
        self.titles = titles
        self.art = art
        self.index = 0
        self.status = "Playing"
        flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        self.bus = Gio.DBusConnection.new_for_address_sync(os.environ["DBUS_SESSION_BUS_ADDRESS"], flags, None, None)
        interface = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
        self.bus.register_object(PATH, interface, self.call, self.read, None)
        self.own = own
        if own:
            self.claim()

    def claim(self):
        self.bus.call_sync(
            "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
            "RequestName", GLib.Variant("(su)", (PREFIX + "." + self.name, 0)),
            None, Gio.DBusCallFlags.NONE, 1000, None,
        )
        return GLib.SOURCE_REMOVE

    def read(self, connection, sender, path, interface, key):
        if key == "PlaybackStatus":
            return GLib.Variant("s", self.status)
        if key == "Metadata":
            fields = {
                "mpris:trackid": GLib.Variant("o", f"/track/{self.index}"),
                "xesam:title": GLib.Variant("s", self.titles[self.index]),
                "xesam:artist": GLib.Variant("as", [self.artist]),
                "xesam:album": GLib.Variant("s", "Fixture Sessions"),
                "xesam:asText": GLib.Variant("s", ("First line\nSecond line\n" * 20).strip()),
            }
            if self.art[self.index]:
                fields["mpris:artUrl"] = GLib.Variant("s", self.art[self.index])
            return GLib.Variant("a{sv}", fields)
        return GLib.Variant("b", True)

    def update(self):
        self.bus.emit_signal(
            None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
            GLib.Variant("(sa{sv}as)", (PLAYER, {
                "Metadata": self.read(None, None, None, None, "Metadata"),
                "PlaybackStatus": GLib.Variant("s", self.status),
            }, [])),
        )

    def next(self):
        self.index = (self.index + 1) % len(self.titles)
        self.update()
        return GLib.SOURCE_CONTINUE

    def call(self, connection, sender, path, interface, method, params, invocation):
        if method == "Next":
            self.next()
        else:
            self.status = "Playing" if method == "Play" else "Paused"
            self.update()
        print(self.name, method, self.titles[self.index], flush=True)
        invocation.return_value(GLib.Variant("()", ()))


def main(music):
    music.mkdir(parents=True, exist_ok=True)
    art = []
    for name, color in (("cover-a", "#388c9c"), ("cover-b", "#b25338")):
        path = music / (name + ".png")
        Image.new("RGB", (128, 128), color).save(path)
        art.append(path.as_uri())
    first = Instance("fixture.instance1", "The Signals", ("Blue Hour", "Quiet Track"), (art[0], ""))
    second = Instance("fixture.instance2", "The Satellites", ("Red Shift",), (art[1],), own=False)
    GLib.timeout_add(300, second.claim)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, first.next)
    print("MPRIS fixture ready", flush=True)
    GLib.MainLoop().run()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
