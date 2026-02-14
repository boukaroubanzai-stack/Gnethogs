import math

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GObject


def _format_rate(kbps: float) -> str:
    if kbps >= 1024:
        return f"{kbps / 1024:.1f} MB/s"
    if kbps >= 1:
        return f"{kbps:.1f} KB/s"
    return f"{kbps * 1024:.0f} B/s"


class BandwidthGraph(Gtk.DrawingArea):
    """Live bandwidth graph using Cairo."""

    __gtype_name__ = "BandwidthGraph"

    selected_pid = GObject.Property(type=int, default=-1)

    def __init__(self):
        super().__init__()
        self._store = None
        self.set_content_width(400)
        self.set_content_height(180)
        self.set_draw_func(self._draw)

    def set_store(self, store):
        self._store = store

    def _draw(self, area, cr: cairo.Context, width: int, height: int):
        if not self._store:
            return

        # Margins
        left = 60
        right = 10
        top = 10
        bottom = 25
        gw = width - left - right
        gh = height - top - bottom

        if gw <= 0 or gh <= 0:
            return

        # Determine data
        agg_sent = list(self._store.aggregate_sent)
        agg_recv = list(self._store.aggregate_recv)

        # Find max for Y scale
        all_values = agg_sent + agg_recv
        sel_sent = []
        sel_recv = []
        pid = self.selected_pid
        if pid >= 0 and pid in self._store.processes:
            proc = self._store.processes[pid]
            sel_sent = list(proc.sent_history)
            sel_recv = list(proc.recv_history)
            all_values += sel_sent + sel_recv

        max_val = max(all_values) if all_values else 1.0
        # Round up to a nice number
        if max_val > 0:
            exp = math.floor(math.log10(max_val)) if max_val >= 1 else 0
            base = 10 ** exp
            max_val = math.ceil(max_val / base) * base
        max_val = max(max_val, 1.0)

        # Background
        style = self.get_style_context()
        cr.set_source_rgba(0.15, 0.15, 0.15, 1.0)
        cr.rectangle(left, top, gw, gh)
        cr.fill()

        # Grid lines & Y labels
        cr.set_source_rgba(0.3, 0.3, 0.3, 1.0)
        cr.set_line_width(0.5)
        for i in range(5):
            y = top + gh - (i / 4) * gh
            cr.move_to(left, y)
            cr.line_to(left + gw, y)
            cr.stroke()

            val = (i / 4) * max_val
            label = _format_rate(val)
            cr.set_source_rgba(0.7, 0.7, 0.7, 1.0)
            cr.set_font_size(10)
            extents = cr.text_extents(label)
            cr.move_to(left - extents.width - 5, y + extents.height / 2)
            cr.show_text(label)
            cr.set_source_rgba(0.3, 0.3, 0.3, 1.0)

        # Time labels
        cr.set_source_rgba(0.7, 0.7, 0.7, 1.0)
        cr.set_font_size(10)
        for sec in [0, 15, 30, 45, 60]:
            x = left + gw - (sec / 60) * gw
            label = f"-{sec}s"
            extents = cr.text_extents(label)
            cr.move_to(x - extents.width / 2, height - 3)
            cr.show_text(label)

        def draw_series(data, color, alpha=0.7):
            if not data:
                return
            n = len(data)
            cr.set_source_rgba(*color, alpha)
            cr.set_line_width(1.5)
            for i, val in enumerate(data):
                x = left + gw - (n - 1 - i) / max(59, 1) * gw
                y = top + gh - (val / max_val) * gh
                if i == 0:
                    cr.move_to(x, y)
                else:
                    cr.line_to(x, y)
            cr.stroke()

        # Draw aggregate
        draw_series(agg_sent, (0.3, 0.7, 1.0), 0.6)  # blue = sent
        draw_series(agg_recv, (0.3, 0.9, 0.4), 0.6)  # green = recv

        # Draw selected process overlay
        if sel_sent or sel_recv:
            draw_series(sel_sent, (0.3, 0.7, 1.0), 1.0)
            draw_series(sel_recv, (0.3, 0.9, 0.4), 1.0)

        # Legend
        cr.set_font_size(10)
        lx = left + 10
        ly = top + 15
        cr.set_source_rgba(0.3, 0.7, 1.0, 1.0)
        cr.rectangle(lx, ly - 8, 12, 8)
        cr.fill()
        cr.set_source_rgba(0.8, 0.8, 0.8, 1.0)
        cr.move_to(lx + 16, ly)
        cr.show_text("Sent")

        cr.set_source_rgba(0.3, 0.9, 0.4, 1.0)
        cr.rectangle(lx + 55, ly - 8, 12, 8)
        cr.fill()
        cr.set_source_rgba(0.8, 0.8, 0.8, 1.0)
        cr.move_to(lx + 71, ly)
        cr.show_text("Received")
