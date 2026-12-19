"""Bounded local photo preview for the unpositioned-photo dock."""
from qgis.PyQt.QtCore import Qt, QSize, QEvent
from qgis.PyQt.QtGui import QImageReader, QPixmap
from qgis.PyQt.QtWidgets import QWidget, QVBoxLayout, QLabel, QSizePolicy
from qgis.core import QgsProject
from .photo_paths import resolve_photo
from .i18n import tr


class PendingPreview(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.pixmap = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(tr('Selected photo'), self)
        self.title.setWordWrap(True)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.image = QLabel(self)
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setTextFormat(Qt.TextFormat.PlainText)
        self.image.setMinimumSize(180, 130)
        self.image.setMaximumHeight(300)
        self.image.installEventFilter(self)
        self.image.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.title)
        layout.addWidget(self.image, 1)
        self.clear()

    def clear(self):
        self.pixmap = None
        self.title.setText(tr('Selected photo'))
        self.image.clear()
        self.image.setText(tr('Select a photo from the list to preview it.'))

    def load(self, reference, source):
        self.clear()
        self.title.setText(reference)
        try:
            path, remote = resolve_photo(reference, QgsProject.instance().fileName(), source)
            if remote or path is None or not path.is_file():
                self.image.setText(tr('A local image is required for this preview.'))
                return
            reader = QImageReader(str(path))
            reader.setAutoTransform(True)
            size = reader.size()
            if not size.isValid():
                self.image.setText(tr('The image could not be read.'))
                return
            if size.width() > 1200 or size.height() > 1200:
                reader.setScaledSize(size.scaled(QSize(1200, 1200), Qt.AspectRatioMode.KeepAspectRatio))
            image = reader.read()
            if image.isNull():
                self.image.setText(tr('The image could not be read.'))
                return
            self.pixmap = QPixmap.fromImage(image)
            self.fit_image()
        except (ValueError, OSError, RuntimeError):
            self.image.setText(tr('The image could not be read.'))

    def fit_image(self):
        if self.pixmap is not None:
            self.image.setPixmap(self.pixmap.scaled(self.image.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                   Qt.TransformationMode.SmoothTransformation))

    def eventFilter(self, watched, event):
        if watched is self.image and event.type() == QEvent.Type.Resize:
            self.fit_image()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_image()
