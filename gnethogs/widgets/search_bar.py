import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GObject


class ProcessSearchBar(Gtk.SearchBar):
    """Search bar for filtering the process list."""

    __gtype_name__ = "ProcessSearchBar"
    __gsignals__ = {
        "search-changed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self):
        super().__init__()
        self._entry = Gtk.SearchEntry()
        self._entry.set_hexpand(True)
        self._entry.set_placeholder_text("Filter processes...")
        self._entry.connect("search-changed", self._on_search_changed)
        self.set_child(self._entry)
        self.connect_entry(self._entry)

    def _on_search_changed(self, entry):
        self.emit("search-changed", entry.get_text())
