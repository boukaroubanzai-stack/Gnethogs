import os
from collections import deque
from dataclasses import dataclass, field

HISTORY_LENGTH = 60  # seconds of history for graphing


def _get_process_device(pid: int) -> str:
    """Detect the primary network device used by a process.

    Reads /proc/<pid>/net/route to find the default route interface.
    Falls back to the system default route if process-specific info unavailable.
    """
    for path in [f"/proc/{pid}/net/route", "/proc/net/route"]:
        try:
            with open(path) as f:
                for line in f:
                    fields = line.split()
                    # Default route: destination is 00000000
                    if len(fields) >= 2 and fields[1] == "00000000":
                        return fields[0]
        except (OSError, PermissionError):
            continue
    return "?"


@dataclass
class ProcessInfo:
    name: str
    pid: int
    uid: int
    device: str = "?"
    sent_rate: float = 0.0  # KB/s
    recv_rate: float = 0.0  # KB/s
    total_sent: float = 0.0  # KB
    total_recv: float = 0.0  # KB
    sent_history: deque = field(default_factory=lambda: deque(maxlen=HISTORY_LENGTH))
    recv_history: deque = field(default_factory=lambda: deque(maxlen=HISTORY_LENGTH))

    def update(self, sent_rate: float, recv_rate: float):
        self.sent_rate = sent_rate
        self.recv_rate = recv_rate
        self.total_sent += sent_rate
        self.total_recv += recv_rate
        self.sent_history.append(sent_rate)
        self.recv_history.append(recv_rate)


class ProcessStore:
    def __init__(self):
        self.processes: dict[int, ProcessInfo] = {}
        self.aggregate_sent: deque = deque(maxlen=HISTORY_LENGTH)
        self.aggregate_recv: deque = deque(maxlen=HISTORY_LENGTH)

    def update(self, entries: list[tuple[str, int, int, float, float]]):
        """Update store with a batch of parsed nethogs entries.

        Each entry is (name, pid, uid, sent_rate, recv_rate) in KB/s.
        """
        seen_pids = set()
        total_sent = 0.0
        total_recv = 0.0

        for name, pid, uid, sent_rate, recv_rate in entries:
            seen_pids.add(pid)
            total_sent += sent_rate
            total_recv += recv_rate

            if pid in self.processes:
                self.processes[pid].update(sent_rate, recv_rate)
                self.processes[pid].name = name
            else:
                device = _get_process_device(pid) if pid > 0 else "?"
                proc = ProcessInfo(name=name, pid=pid, uid=uid, device=device)
                proc.update(sent_rate, recv_rate)
                self.processes[pid] = proc

        # Mark stale processes with zero rates
        for pid, proc in self.processes.items():
            if pid not in seen_pids:
                proc.update(0.0, 0.0)

        self.aggregate_sent.append(total_sent)
        self.aggregate_recv.append(total_recv)

    def clear(self):
        self.processes.clear()
        self.aggregate_sent.clear()
        self.aggregate_recv.clear()
