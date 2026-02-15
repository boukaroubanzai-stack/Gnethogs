# gnethogs

A GNOME desktop application for monitoring per-process network bandwidth usage, built on top of [nethogs](https://github.com/raboof/nethogs).

![GTK4 + libadwaita](https://img.shields.io/badge/GTK4-libadwaita-blue)
![Python 3.13](https://img.shields.io/badge/Python-3.13-green)

## Features

- **Live process list** with per-second updates for sent/received rates and totals
- **Per-process device detection** showing which network interface each process uses
- **Real-time bandwidth graph** with aggregate and per-process overlay
- **TCP and UDP** traffic capture
- **Search/filter** processes by name
- **Sortable columns** (Process, PID, Device, Sent/s, Recv/s, Total Sent, Total Recv)
- **Network device selector** to monitor specific interfaces
- **High-bandwidth notifications** with configurable threshold
- **Sudo password dialog** with auto-install flow if nethogs is missing

## Requirements

- Python 3.10+
- GTK4 and libadwaita
- PyGObject (gi)
- nethogs

### Install dependencies (Debian/Ubuntu)

```bash
sudo apt install python3 python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 nethogs
```

## Usage

```bash
python3 run.py
```

Or use the launcher script:

```bash
./gnethogs.sh
```

Click **Start**, enter your sudo password, and the process list will populate with live network traffic data.

## Compiling

You can compile to a standalone binary using [Nuitka](https://nuitka.net/):

```bash
pip install nuitka
sudo apt install patchelf
python3 -m nuitka --standalone --output-filename=gnethogs --include-package=gnethogs run.py
./run.dist/gnethogs
```

## Architecture

```
gnethogs/
  app.py            - Adw.Application entry point
  window.py         - Main window layout
  model.py          - Process data model with device detection
  nethogs.py        - Subprocess manager, parser, sudo/install flow
  notifications.py  - High-bandwidth desktop alerts
  widgets/
    process_list.py - Live-updating process list (ListBox)
    graph.py        - Cairo bandwidth graph
    search_bar.py   - Search/filter bar
```

## License

MIT
