import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio

from gnethogs.window import GnethogsWindow


class GnethogsApp(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id="io.github.gnethogs",
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self.connect("activate", self._on_activate)

    def _on_activate(self, app):
        win = self.props.active_window
        if not win:
            win = GnethogsWindow(application=self)
        win.present()
