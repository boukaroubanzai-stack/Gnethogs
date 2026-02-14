import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GObject, Pango


def _format_rate(kbps: float) -> str:
    if kbps >= 1024:
        return f"{kbps / 1024:.1f} MB/s"
    if kbps >= 1:
        return f"{kbps:.1f} KB/s"
    return f"{kbps * 1024:.0f} B/s"


def _format_total(kb: float) -> str:
    if kb >= 1024 * 1024:
        return f"{kb / (1024 * 1024):.1f} GB"
    if kb >= 1024:
        return f"{kb / 1024:.1f} MB"
    return f"{kb:.1f} KB"


# Column definitions: (title, width, expand)
COLUMNS = [
    ("Process", 200, True),
    ("PID", 60, False),
    ("Device", 100, False),
    ("Sent/s", 80, False),
    ("Recv/s", 80, False),
    ("Total Sent", 80, False),
    ("Total Recv", 80, False),
]


class _ProcessRow:
    """Holds references to labels in a single row."""
    __slots__ = ("row", "name", "pid", "device", "sent_rate", "recv_rate",
                 "total_sent", "total_recv", "pid_value")

    def __init__(self):
        self.row = Gtk.ListBoxRow()
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        box.set_margin_top(2)
        box.set_margin_bottom(2)

        self.name = self._make_label(COLUMNS[0][1], expand=True, ellipsize=True)
        self.pid = self._make_label(COLUMNS[1][1])
        self.device = self._make_label(COLUMNS[2][1])
        self.sent_rate = self._make_label(COLUMNS[3][1])
        self.recv_rate = self._make_label(COLUMNS[4][1])
        self.total_sent = self._make_label(COLUMNS[5][1])
        self.total_recv = self._make_label(COLUMNS[6][1])
        self.pid_value = 0

        for label in [self.name, self.pid, self.device, self.sent_rate,
                      self.recv_rate, self.total_sent, self.total_recv]:
            box.append(label)

        self.row.set_child(box)

    @staticmethod
    def _make_label(width, expand=False, ellipsize=False):
        label = Gtk.Label(xalign=0)
        label.set_margin_start(6)
        label.set_margin_end(6)
        if expand:
            label.set_hexpand(True)
        else:
            label.set_size_request(width, -1)
        if ellipsize:
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_width_chars(1)
        return label

    def update(self, proc):
        self.name.set_text(proc.name)
        self.pid.set_text(str(proc.pid))
        self.pid_value = proc.pid
        self.device.set_text(proc.device)
        self.sent_rate.set_text(_format_rate(proc.sent_rate))
        self.recv_rate.set_text(_format_rate(proc.recv_rate))
        self.total_sent.set_text(_format_total(proc.total_sent))
        self.total_recv.set_text(_format_total(proc.total_recv))


class ProcessListView(Gtk.Box):
    """Process list using ListBox with direct label updates."""

    __gtype_name__ = "ProcessListView"
    __gsignals__ = {
        "process-selected": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
    }

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._rows: dict[int, _ProcessRow] = {}
        self._filter_text = ""
        self._sort_key = "recv_rate"
        self._sort_reverse = True

        # Header row
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        header_box.add_css_class("toolbar")
        header_box.set_margin_top(2)
        header_box.set_margin_bottom(2)

        for title, width, expand in COLUMNS:
            btn = Gtk.Button(label=title)
            btn.set_has_frame(False)
            if expand:
                btn.set_hexpand(True)
            else:
                btn.set_size_request(width, -1)
            btn.connect("clicked", self._on_header_clicked, title)
            header_box.append(btn)

        self.append(header_box)

        # Separator
        self.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        # Scrollable list
        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.connect("row-selected", self._on_row_selected)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)
        scrolled.set_child(self._listbox)
        self.append(scrolled)

    def set_filter_text(self, text: str):
        self._filter_text = text.lower()

    def update_from_store(self, store):
        """Sync the list with ProcessStore data — updates labels directly."""
        seen = set()
        procs = list(store.processes.values())

        # Filter
        if self._filter_text:
            procs = [p for p in procs if self._filter_text in p.name.lower()]

        # Sort
        sort_attr = self._sort_key
        procs.sort(key=lambda p: getattr(p, sort_attr, 0), reverse=self._sort_reverse)

        # Update or create rows
        for proc in procs:
            seen.add(proc.pid)
            if proc.pid in self._rows:
                self._rows[proc.pid].update(proc)
            else:
                row = _ProcessRow()
                row.update(proc)
                self._rows[proc.pid] = row
                self._listbox.append(row.row)

        # Remove stale rows
        to_remove = [pid for pid in self._rows if pid not in seen]
        for pid in to_remove:
            row = self._rows.pop(pid)
            self._listbox.remove(row.row)

    def _on_header_clicked(self, button, title):
        key_map = {
            "Process": "name",
            "PID": "pid",
            "Device": "device",
            "Sent/s": "sent_rate",
            "Recv/s": "recv_rate",
            "Total Sent": "total_sent",
            "Total Recv": "total_recv",
        }
        key = key_map.get(title, "recv_rate")
        if self._sort_key == key:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_key = key
            self._sort_reverse = key not in ("name", "device", "pid")

    def _on_row_selected(self, listbox, row):
        if row is None:
            self.emit("process-selected", -1)
            return
        # Find pid from our rows dict
        for pid, proc_row in self._rows.items():
            if proc_row.row is row:
                self.emit("process-selected", pid)
                return
        self.emit("process-selected", -1)
