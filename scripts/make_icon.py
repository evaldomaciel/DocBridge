"""Desenha o ícone do DocBridge (documento + seta) e grava docbridge.png e docbridge.ico em src/docbridge/resources.

Uso: python scripts/make_icon.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QPolygonF

OUT = Path(__file__).resolve().parents[1] / "src" / "docbridge" / "resources"
SIZES = [16, 24, 32, 48, 64, 128, 256]


def draw(size: int) -> QImage:
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 256

    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(QColor("#1f5fa8")))
    p.drawRoundedRect(QRectF(8 * s, 8 * s, 240 * s, 240 * s), 44 * s, 44 * s)

    page = QPainterPath()
    page.moveTo(64 * s, 40 * s)
    page.lineTo(150 * s, 40 * s)
    page.lineTo(192 * s, 82 * s)
    page.lineTo(192 * s, 216 * s)
    page.lineTo(64 * s, 216 * s)
    page.closeSubpath()
    p.setBrush(QBrush(QColor("#ffffff")))
    p.drawPath(page)
    p.setBrush(QBrush(QColor("#c9d9ee")))
    p.drawPolygon(QPolygonF([QPointF(150 * s, 40 * s), QPointF(150 * s, 82 * s), QPointF(192 * s, 82 * s)]))

    if size >= 32:
        pen = QPen(QColor("#9bb4d4"), max(1.0, 10 * s), Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        for y in (112, 140):
            p.drawLine(QPointF(86 * s, y * s), QPointF(170 * s, y * s))
        p.setPen(Qt.NoPen)

    p.setBrush(QBrush(QColor("#f28c28")))
    arrow = QPolygonF(
        [
            QPointF(96 * s, 166 * s),
            QPointF(176 * s, 166 * s),
            QPointF(176 * s, 146 * s),
            QPointF(226 * s, 184 * s),
            QPointF(176 * s, 222 * s),
            QPointF(176 * s, 202 * s),
            QPointF(96 * s, 202 * s),
        ]
    )
    p.drawPolygon(arrow)
    p.end()
    return image


def write_ico(path: Path, images: list[QImage]) -> None:
    """ICO com várias resoluções (PNG embutido em cada entrada, aceito desde o Windows Vista)."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    blobs = []
    for image in images:
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        image.save(buffer, "PNG")
        blobs.append((image.width(), bytes(data)))
    header = (0).to_bytes(2, "little") + (1).to_bytes(2, "little") + len(blobs).to_bytes(2, "little")
    offset = 6 + 16 * len(blobs)
    entries, payload = b"", b""
    for size, blob in blobs:
        dim = 0 if size >= 256 else size
        entries += bytes([dim, dim, 0, 0]) + (1).to_bytes(2, "little") + (32).to_bytes(2, "little")
        entries += len(blob).to_bytes(4, "little") + (offset + len(payload)).to_bytes(4, "little")
        payload += blob
    path.write_bytes(header + entries + payload)


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)  # noqa: F841 - QPainter precisa de app
    OUT.mkdir(parents=True, exist_ok=True)
    draw(256).save(str(OUT / "docbridge.png"), "PNG")
    write_ico(OUT / "docbridge.ico", [draw(size) for size in SIZES])
    print("gravado em", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
