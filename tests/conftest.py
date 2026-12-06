import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

_SESSION_APP: QApplication | None = None


@pytest.fixture(scope="session", autouse=True)
def _qt_session_app():
    global _SESSION_APP
    app = QApplication.instance()
    if app is None:
        _SESSION_APP = QApplication([])
    else:
        _SESSION_APP = app
    yield _SESSION_APP
    for w in list(QApplication.topLevelWidgets()):
        w.close()
    QApplication.processEvents()
