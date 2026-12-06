from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication

from live_subtitles.app import LiveSubtitlesController


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    app = QApplication(sys.argv)
    app.setApplicationName("Live Subtitles")

    controller = LiveSubtitlesController()
    app.aboutToQuit.connect(controller.shutdown)
    controller.window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
