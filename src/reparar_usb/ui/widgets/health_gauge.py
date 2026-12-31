"""Medidor circular visual de salud (0–100%) dibujado con QPainter."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget


class HealthGauge(QWidget):
    """Indicador circular de salud con semáforo de color."""

    def __init__(self, caption: str = "Salud", size: int = 124, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._score = 0
        self._caption = caption
        self.setFixedSize(size, size)

    def set_score(self, score: int, caption: str | None = None) -> None:
        self._score = max(0, min(100, int(score)))
        if caption is not None:
            self._caption = caption
        self.update()

    def _score_color(self) -> QColor:
        if self._score >= 80:
            return QColor("#16a34a")
        if self._score >= 50:
            return QColor("#d97706")
        return QColor("#dc2626")

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        margin = 12
        rect = QRectF(margin, margin, self.width() - 2 * margin, self.height() - 2 * margin)

        # Pista de fondo
        bg_pen = QPen(QColor("#e2e8f0"), 10, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(bg_pen)
        painter.drawArc(rect, 0, 360 * 16)

        # Arco de progreso
        color = self._score_color()
        fg_pen = QPen(color, 10, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(fg_pen)
        span = -int((self._score / 100.0) * 360 * 16)
        painter.drawArc(rect, 90 * 16, span)

        # Texto de porcentaje
        painter.setPen(color)
        score_font = QFont("Segoe UI", 20, QFont.Weight.Bold)
        painter.setFont(score_font)
        painter.drawText(
            QRectF(0, self.height() * 0.24, self.width(), self.height() * 0.36),
            Qt.AlignmentFlag.AlignCenter,
            f"{self._score}%",
        )

        # Etiqueta inferior
        painter.setPen(QColor("#64748b"))
        cap_font = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        painter.setFont(cap_font)
        painter.drawText(
            QRectF(0, self.height() * 0.58, self.width(), self.height() * 0.24),
            Qt.AlignmentFlag.AlignCenter,
            self._caption,
        )
