#!/usr/bin/env python3
import sys

from gnethogs.app import GnethogsApp


def main():
    app = GnethogsApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
