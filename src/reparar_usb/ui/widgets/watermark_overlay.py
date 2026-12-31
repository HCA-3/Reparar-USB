"""Marca de agua visual HCA-3 fija en la esquina inferior derecha sin bloquear clics."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from reparar_usb.config import resolve_asset_path


class WatermarkOverlay(QWidget):
    """Superpone el logo HCA-3 como marca de agua translúcida en una esquina de la ventana."""

    def __init__(
        self,
        parent: QWidget,
        image_path: Path | None = None,
        width_px: int = 122,
        opacity: float = 0.24,
        margin: int = 18,
    ) -> None:
        super().__init__(parent)
        self._opacity = max(0.05, min(1.0, opacity))
        self._margin = margin
        self._pixmap = QPixmap()

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("background: transparent;")

        path = image_path or resolve_asset_path("logo_hca3_watermark.png")
        if path.exists():
            raw = QPixmap(str(path))
            if not raw.isNull():
                self._pixmap = raw.scaledToWidth(
                    width_px,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self.setFixedSize(self._pixmap.size())
                self.reposition()
                return

        self.hide()

    @property
    def has_image(self) -> bool:
        return not self._pixmap.isNull()

    def reposition(self) -> None:
        parent = self.parentWidget()
        if not parent or self._pixmap.isNull():
            return
        x = max(8, parent.width() - self.width() - self._margin)
        y = max(8, parent.height() - self.height() - self._margin)
        self.move(x, y)
        self.raise_()

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._pixmap.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(self._opacity)
        painter.drawPixmap(0, 0, self._pixmap)
