"""Marks printed on the controller, drawn once with Qt into one grey image."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen

CELL = 128
SPOTS = {"up": (0, -1), "right": (1, 0), "down": (0, 1), "left": (-1, 0)}
LETTERS = {"up": "Y", "right": "B", "down": "A", "left": "X"}


def display_font(pixels, weight=QFont.Weight.Bold):
    font = QFont("Bahnschrift")
    font.setPixelSize(round(pixels))
    font.setWeight(weight)
    return font


def draw_name(p, rect, color, plus=None):
    """GP++, where each plus is drawn as a D-pad, in a colour of its own if there is one."""
    h = rect.height()
    font = display_font(h * 1.18)
    p.setFont(font)
    p.setPen(QColor(color))
    letters = p.fontMetrics().horizontalAdvance("GP")
    arm, gap = h * 0.60, h * 0.16
    x = rect.center().x() - (letters + 2 * (gap + arm)) / 2
    p.drawText(QRectF(x, rect.top() - h * 0.3, letters + 4, h * 1.6), Qt.AlignmentFlag.AlignCenter, "GP")
    x += letters
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(plus or color))
    for _ in range(2):
        x += gap
        cy, t = rect.center().y() + h * 0.04, arm * 0.34
        p.drawRoundedRect(QRectF(x, cy - t / 2, arm, t), t * 0.28, t * 0.28)
        p.drawRoundedRect(QRectF(x + (arm - t) / 2, cy - arm / 2, t, arm), t * 0.28, t * 0.28)
        x += arm


def _mark(p, look, side):
    white = QColor("white")
    if look == "xbox":
        p.setPen(white)
        p.setFont(display_font(100))
        p.drawText(QRectF(0, 0, CELL, CELL), Qt.AlignmentFlag.AlignCenter, LETTERS[side])
        return
    if look == "ps":
        p.setPen(QPen(white, 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.MiterJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if side == "up":
            p.drawPolygon([QPointF(64, 24), QPointF(104, 94), QPointF(24, 94)])
        elif side == "right":
            p.drawEllipse(QPointF(64, 64), 38, 38)
        elif side == "down":
            p.drawLine(QPointF(32, 32), QPointF(96, 96))
            p.drawLine(QPointF(96, 32), QPointF(32, 96))
        else:
            p.drawRect(QRectF(30, 30, 68, 68))
        return
    for name, (dx, dy) in SPOTS.items():  # position mark: the filled dot is this button
        spot = QPointF(64 + dx * 34, 64 + dy * 34)
        p.setPen(QPen(white, 5) if name != side else Qt.PenStyle.NoPen)
        p.setBrush(white if name == side else Qt.BrushStyle.NoBrush)
        p.drawEllipse(spot, *((17, 17) if name == side else (10, 10)))


def atlas():
    w, h = CELL * 4, CELL * 4
    image = QImage(w, h, QImage.Format.Format_Grayscale8)
    image.fill(0)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    uv = {}
    for row, look in enumerate(("generic", "xbox", "ps")):
        for col, side in enumerate(SPOTS):
            p.save()
            p.translate(col * CELL, row * CELL)
            _mark(p, look, side)
            p.restore()
            m = 1.5  # keep neighbours out when the texture is shrunk
            uv[f"{look}_{side}"] = ((col * CELL + m) / w, ((row + 1) * CELL - m) / h,
                                    ((col + 1) * CELL - m) / w, (row * CELL + m) / h)
    top = 3 * CELL
    draw_name(p, QRectF(0, top + 24, w, 80), "white")
    uv["logo"] = (0.12, (top + CELL - 1) / h, 0.88, (top + 1) / h)
    p.end()
    stride, bits = image.bytesPerLine(), bytes(image.constBits())
    pixels = b"".join(bits[y * stride:y * stride + w] for y in range(h))
    return w, h, pixels, uv
