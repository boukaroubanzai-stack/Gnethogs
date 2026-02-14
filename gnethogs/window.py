import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib, GObject

from gnethogs.model import ProcessStore
from gnethogs.nethogs import NethogsRunner
from gnethogs.notifications import BandwidthNotifier
from gnethogs.widgets.graph import BandwidthGraph
from gnethogs.widgets.process_list import ProcessListView
from gnethogs.widgets.search_bar import ProcessSearchBar


class GnethogsWindow(Adw.ApplicationWindow):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title("gnethogs")
        self.set_default_size(800, 600)

        self.connect("close-request", self._on_close_request)

        self._store = ProcessStore()
        self._runner = NethogsRunner(on_data=self._on_data, on_error=self._on_error)
        self._notifier = None  # initialized lazily after app is set
        self._refresh_id = None

        # Root box
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        # Header bar
        header = Adw.HeaderBar()

        # Search toggle
        self._search_button = Gtk.ToggleButton(icon_name="system-search-symbolic")
        self._search_button.set_tooltip_text("Search processes")
        header.pack_end(self._search_button)

        # Start/stop button
        self._toggle_button = Gtk.Button(label="Start")
        self._toggle_button.add_css_class("suggested-action")
        self._toggle_button.connect("clicked", self._on_toggle_clicked)
        header.pack_start(self._toggle_button)

        # Device selector
        devices = self._get_network_devices()
        device_strings = Gtk.StringList.new(["All devices"] + devices)
        self._device_dropdown = Gtk.DropDown.new(device_strings, None)
        self._device_dropdown.set_tooltip_text("Network device")
        header.pack_start(self._device_dropdown)

        # Threshold spin (in header menu)
        threshold_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        threshold_box.set_margin_start(10)
        threshold_box.set_margin_end(10)
        threshold_box.set_margin_top(6)
        threshold_box.set_margin_bottom(6)
        threshold_label = Gtk.Label(label="Alert threshold (KB/s)")
        threshold_label.set_xalign(0)
        self._threshold_spin = Gtk.SpinButton.new_with_range(0, 102400, 128)
        self._threshold_spin.set_value(1024)
        self._threshold_spin.connect("value-changed", self._on_threshold_changed)
        threshold_box.append(threshold_label)
        threshold_box.append(self._threshold_spin)

        menu_button = Gtk.MenuButton(icon_name="open-menu-symbolic")
        popover = Gtk.Popover()
        popover.set_child(threshold_box)
        menu_button.set_popover(popover)
        header.pack_end(menu_button)

        root.append(header)

        # Search bar
        self._search_bar = ProcessSearchBar()
        self._search_button.bind_property(
            "active", self._search_bar, "search-mode-enabled",
            GObject.BindingFlags.BIDIRECTIONAL,
        )
        self._search_bar.connect("search-changed", self._on_search_changed)
        root.append(self._search_bar)

        # Content stack: status page vs main content
        self._stack = Gtk.Stack()
        self._stack.set_vexpand(True)
        self._stack.set_hexpand(True)

        # Status page (shown when no data)
        self._status_page = Adw.StatusPage()
        self._status_page.set_icon_name("network-idle-symbolic")
        self._status_page.set_title("No Data")
        self._status_page.set_description("Click Start to begin monitoring.")
        self._stack.add_named(self._status_page, "status")

        # Data view
        data_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        self._graph = BandwidthGraph()
        self._graph.set_store(self._store)
        frame_graph = Gtk.Frame()
        frame_graph.set_margin_start(6)
        frame_graph.set_margin_end(6)
        frame_graph.set_margin_top(6)
        frame_graph.set_child(self._graph)
        data_box.append(frame_graph)

        self._process_list = ProcessListView()
        self._process_list.set_vexpand(True)
        self._process_list.connect("process-selected", self._on_process_selected)
        data_box.append(self._process_list)

        self._stack.add_named(data_box, "data")

        root.append(self._stack)

        self._stack.set_visible_child_name("status")

        self.set_content(root)

    @staticmethod
    def _get_network_devices():
        """List network devices from /sys/class/net/, excluding loopback."""
        try:
            devices = os.listdir("/sys/class/net/")
            return sorted(d for d in devices if d != "lo")
        except OSError:
            return []

    def _get_selected_device(self):
        """Return the selected device name, or None for all devices."""
        idx = self._device_dropdown.get_selected()
        if idx == 0:
            return None
        item = self._device_dropdown.get_model().get_string(idx)
        return item

    def _on_toggle_clicked(self, button):
        if self._runner.running:
            self._stop_monitoring()
        else:
            self._start_monitoring()

    def _start_monitoring(self):
        if not self._notifier:
            self._notifier = BandwidthNotifier(self.get_application())
        self._runner.start(parent_window=self, device=self._get_selected_device())
        self._toggle_button.set_label("Stop")
        self._toggle_button.remove_css_class("suggested-action")
        self._toggle_button.add_css_class("destructive-action")
        self._refresh_id = GLib.timeout_add(1000, self._refresh_ui)

    def _stop_monitoring(self):
        self._runner.stop()
        self._toggle_button.set_label("Start")
        self._toggle_button.remove_css_class("destructive-action")
        self._toggle_button.add_css_class("suggested-action")
        if self._refresh_id:
            GLib.source_remove(self._refresh_id)
            self._refresh_id = None

    def _on_data(self, entries):
        self._store.update(entries)
        self._stack.set_visible_child_name("data")

    def _on_error(self, message):
        self._stop_monitoring()
        self._status_page.set_title("Error")
        self._status_page.set_description(message)
        self._stack.set_visible_child_name("status")

    def _refresh_ui(self):
        self._process_list.update_from_store(self._store)
        self._graph.queue_draw()
        if self._notifier:
            self._notifier.check(self._store.processes)
        return True  # keep timer running

    def _on_search_changed(self, search_bar, text):
        self._process_list.set_filter_text(text)

    def _on_process_selected(self, list_view, pid):
        self._graph.selected_pid = pid

    def _on_threshold_changed(self, spin):
        if self._notifier:
            self._notifier.threshold_kbps = spin.get_value()

    def _on_close_request(self, window):
        self._runner.stop()
        if self._refresh_id:
            GLib.source_remove(self._refresh_id)
        return False
