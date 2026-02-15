import os
import shutil
import subprocess
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib, Gtk, Adw


def _parse_line(line: str) -> tuple[str, int, int, float, float] | None:
    """Parse a nethogs tracemode output line.

    Format: program/PID/uid\tsent\treceived
    Returns (name, pid, uid, sent_rate, recv_rate) or None if unparseable.
    """
    line = line.strip()
    if not line or line.startswith("Refreshing:"):
        return None

    parts = line.split("\t")
    if len(parts) != 3:
        return None

    try:
        sent_rate = float(parts[1])
        recv_rate = float(parts[2])
    except ValueError:
        return None

    id_part = parts[0]
    segments = id_part.rsplit("/", 2)
    if len(segments) < 3:
        name = id_part
        pid = 0
        uid = 0
    else:
        name = segments[0]
        try:
            pid = int(segments[1])
        except ValueError:
            pid = 0
        try:
            uid = int(segments[2])
        except ValueError:
            uid = 0

    return name, pid, uid, sent_rate, recv_rate


def _find_nethogs() -> str | None:
    """Find the nethogs binary, checking sbin paths too."""
    path = shutil.which("nethogs")
    if path:
        return path
    for d in ["/usr/sbin", "/sbin", "/usr/local/sbin"]:
        candidate = f"{d}/nethogs"
        if os.path.isfile(candidate):
            return candidate
    return None


def _check_nethogs_installed(password: str) -> bool:
    """Check if nethogs is installed using apt."""
    sudo_path = shutil.which("sudo")
    if not sudo_path:
        return False
    try:
        result = subprocess.run(
            [sudo_path, "-S", "apt", "list", "--installed"],
            input=password + "\n",
            capture_output=True,
            text=True,
            timeout=10,
        )
        return "nethogs" in result.stdout
    except (subprocess.TimeoutExpired, OSError):
        return False


def _install_nethogs(password: str) -> tuple[bool, str]:
    """Install nethogs using sudo apt install. Returns (success, message)."""
    sudo_path = shutil.which("sudo")
    if not sudo_path:
        return False, "sudo is not available."
    try:
        result = subprocess.run(
            [sudo_path, "-S", "apt", "install", "-y", "nethogs"],
            input=password + "\n",
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode == 0:
            return True, "nethogs installed successfully."
        return False, f"Installation failed:\n{result.stderr.strip()}"
    except subprocess.TimeoutExpired:
        return False, "Installation timed out."
    except OSError as e:
        return False, f"Installation error: {e}"


def _prompt_password(parent_window, callback):
    """Show a password dialog and call callback(password) or callback(None) on cancel."""
    dialog = Adw.MessageDialog.new(parent_window, "Authentication Required")
    dialog.set_body("nethogs requires root privileges.\nEnter your password for sudo:")

    entry = Gtk.PasswordEntry()
    entry.set_show_peek_icon(True)
    entry.set_hexpand(True)
    dialog.set_extra_child(entry)

    dialog.add_response("cancel", "Cancel")
    dialog.add_response("authenticate", "Authenticate")
    dialog.set_response_appearance("authenticate", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response("authenticate")
    dialog.set_close_response("cancel")

    responded = False

    def submit_password():
        nonlocal responded
        if responded:
            return
        responded = True
        password = entry.get_text()
        dialog.close()
        if password:
            callback(password)
        else:
            callback(None)

    entry.connect("activate", lambda e: submit_password())

    def on_response(dialog, response):
        nonlocal responded
        if responded:
            return
        responded = True
        password = entry.get_text()
        dialog.close()
        if response == "authenticate" and password:
            callback(password)
        else:
            callback(None)

    dialog.connect("response", on_response)
    dialog.present()


def _prompt_install(parent_window, callback):
    """Ask the user if they want to install nethogs."""
    dialog = Adw.MessageDialog.new(parent_window, "nethogs Not Installed")
    dialog.set_body("nethogs was not found on your system.\nWould you like to install it?")

    dialog.add_response("cancel", "Cancel")
    dialog.add_response("install", "Install")
    dialog.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response("install")
    dialog.set_close_response("cancel")

    def on_response(dialog, response):
        dialog.close()
        callback(response == "install")

    dialog.connect("response", on_response)
    dialog.present()


class NethogsRunner:
    """Runs nethogs as a subprocess and delivers parsed data via callback."""

    def __init__(self, on_data, on_error):
        self._on_data = on_data
        self._on_error = on_error
        self._process: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None
        self._stopping = False
        self._parent_window = None

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self, parent_window, device=None):
        if self.running:
            return
        self._parent_window = parent_window
        self._device = device
        _prompt_password(parent_window, self._on_password)

    def _on_password(self, password):
        if password is None:
            GLib.idle_add(self._on_error, "Authentication cancelled.")
            return

        self._password = password
        nethogs_path = _find_nethogs()

        if nethogs_path:
            self._launch_nethogs(password, nethogs_path)
        else:
            # Check via apt in a thread to avoid blocking UI
            threading.Thread(
                target=self._check_and_offer_install,
                args=(password,),
                daemon=True,
            ).start()

    def _check_and_offer_install(self, password):
        installed = _check_nethogs_installed(password)
        if installed:
            # Installed but not found in expected paths — unusual
            GLib.idle_add(
                self._on_error,
                "nethogs is installed but could not be found in PATH.",
            )
        else:
            GLib.idle_add(self._ask_to_install, password)

    def _ask_to_install(self, password):
        def on_choice(wants_install):
            if wants_install:
                threading.Thread(
                    target=self._do_install,
                    args=(password,),
                    daemon=True,
                ).start()
            else:
                self._on_error("nethogs is required to monitor network traffic.")

        _prompt_install(self._parent_window, on_choice)

    def _do_install(self, password):
        success, message = _install_nethogs(password)
        if success:
            nethogs_path = _find_nethogs()
            if nethogs_path:
                GLib.idle_add(self._launch_nethogs, password, nethogs_path)
            else:
                GLib.idle_add(
                    self._on_error,
                    "nethogs was installed but could not be found.",
                )
        else:
            GLib.idle_add(self._on_error, message)

    def _launch_nethogs(self, password, nethogs_path):
        self._stopping = False

        sudo_path = shutil.which("sudo")
        if not sudo_path:
            self._on_error("sudo is not available on this system.")
            return

        cmd = [sudo_path, "-S", nethogs_path, "-t", "-C", "-d", "1"]
        if self._device:
            cmd.append(self._device)

        try:
            self._process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        except OSError as e:
            self._on_error(f"Failed to start nethogs: {e}")
            return

        # Send password to sudo via stdin
        try:
            self._process.stdin.write(password + "\n")
            self._process.stdin.flush()
        except OSError:
            pass

        self._thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stopping = True
        if self._process:
            try:
                self._process.terminate()
                self._process.wait(timeout=3)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    self._process.kill()
                except ProcessLookupError:
                    pass
            self._process = None

    def _reader_loop(self):
        proc = self._process
        if not proc or not proc.stdout:
            return

        batch: list[tuple[str, int, int, float, float]] = []
        got_data = False

        for line in proc.stdout:
            if self._stopping:
                break

            stripped = line.strip()
            if not stripped or stripped.startswith("Refreshing:"):
                if batch:
                    got_data = True
                    data = batch.copy()
                    batch.clear()
                    GLib.idle_add(self._on_data, data)
                continue

            parsed = _parse_line(line)
            if parsed:
                batch.append(parsed)

        # Process ended
        if not self._stopping and proc.poll() is not None and proc.poll() != 0:
            stderr = ""
            if proc.stderr:
                stderr = proc.stderr.read()
            # Filter out sudo password prompt
            lines = [l for l in stderr.strip().splitlines()
                     if not l.startswith("[sudo]")]
            stderr_clean = "\n".join(lines)

            if not got_data and ("incorrect password" in stderr.lower()
                                or "sorry" in stderr.lower()):
                msg = "Authentication failed. Wrong password?"
            else:
                msg = f"nethogs exited with code {proc.poll()}"
                if stderr_clean:
                    msg += f"\n{stderr_clean}"
            GLib.idle_add(self._on_error, msg)
