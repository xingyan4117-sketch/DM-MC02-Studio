import contextlib
import io
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from widgets import AttitudeIndicator, CompassWidget


class WidgetPaintTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _render_widget(self, widget):
        widget.resize(900, 700)
        image = QImage(widget.size(), QImage.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        try:
            widget.render(painter, QPoint(0, 0))
        finally:
            painter.end()

    def test_attitude_indicator_paints_without_qt_override_errors(self):
        widget = AttitudeIndicator()
        stderr = io.StringIO()

        with contextlib.redirect_stderr(stderr):
            self._render_widget(widget)

        self.assertNotIn("Error calling Python override", stderr.getvalue())

    def test_compass_paints_without_qt_override_errors(self):
        widget = CompassWidget()
        stderr = io.StringIO()

        with contextlib.redirect_stderr(stderr):
            self._render_widget(widget)

        self.assertNotIn("Error calling Python override", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
