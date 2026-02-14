import time

from gi.repository import Gio


class BandwidthNotifier:
    """Sends desktop notifications when a process exceeds a bandwidth threshold."""

    def __init__(self, app: Gio.Application, threshold_kbps: float = 1024.0, cooldown: float = 60.0):
        self._app = app
        self.threshold_kbps = threshold_kbps  # KB/s
        self.cooldown = cooldown  # seconds between alerts per PID
        self._last_alert: dict[int, float] = {}

    def check(self, processes: dict):
        now = time.monotonic()
        for pid, proc in processes.items():
            total_rate = proc.sent_rate + proc.recv_rate
            if total_rate < self.threshold_kbps:
                continue

            last = self._last_alert.get(pid, 0)
            if now - last < self.cooldown:
                continue

            self._last_alert[pid] = now
            self._send(proc.name, pid, total_rate)

    def _send(self, name: str, pid: int, rate_kbps: float):
        rate_str = _format_rate(rate_kbps)
        notif = Gio.Notification.new("High bandwidth usage")
        notif.set_body(f"{name} (PID {pid}) is using {rate_str}")
        self._app.send_notification(f"gnethogs-{pid}", notif)


def _format_rate(kbps: float) -> str:
    if kbps >= 1024:
        return f"{kbps / 1024:.1f} MB/s"
    return f"{kbps:.1f} KB/s"
