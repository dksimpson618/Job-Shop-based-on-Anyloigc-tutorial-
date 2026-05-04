"""visualization/items.py

QGraphicsScene 에 올라가는 개별 아이템 클래스들.

PalletItem      : 이동 애니메이션을 가진 팔레트 아이콘 (QGraphicsObject)
ForkliftItem    : 이동 애니메이션을 가진 지게차 아이콘 (QGraphicsObject)
TruckItem       : 이동 애니메이션을 가진 트럭 아이콘 (QGraphicsObject)
CNCMachineItem  : 고정 위치 CNC 기계 (idle/busy 색상 변환) — Phase 5
RackCellItem    : rack 의 개별 셀 (빈/점유 상태 색상 변환)
NodeAreaItem    : receivingDock / forkliftParking 노드 영역
PathLineItem    : 노드 간 경로 점선
"""

from __future__ import annotations

from PyQt6.QtCore import (
    QPointF, QRectF, Qt,
    QPropertyAnimation, QEasingCurve, QAbstractAnimation,
)
from PyQt6.QtGui import QColor, QPen, QBrush, QFont, QPainter
from PyQt6.QtWidgets import (
    QGraphicsObject,
    QGraphicsRectItem,
    QGraphicsLineItem,
    QGraphicsTextItem,
)

import config


# ── 색상 팔레트 ───────────────────────────────────────────────────────────────

COLOR_PALLET_FILL      = QColor("#F5C518")
COLOR_PALLET_BORDER    = QColor("#8B6914")
COLOR_CELL_FREE        = QColor("#EDE8DC")
COLOR_CELL_OCCUPIED    = QColor("#8B4513")
COLOR_CELL_BORDER      = QColor("#A09070")
COLOR_NODE_DOCK        = QColor("#A8D8A8")
COLOR_NODE_PARKING     = QColor("#A8C8E8")
COLOR_PATH             = QColor("#888888")
COLOR_RACK_BG          = QColor("#D0C8B8")
COLOR_FORKLIFT_BODY    = QColor("#FF8C00")
COLOR_FORKLIFT_FORK    = QColor("#CC6600")
COLOR_FORKLIFT_BORDER  = QColor("#994400")
COLOR_TRUCK_BODY       = QColor("#2255AA")   # 짙은 파란색 차체
COLOR_TRUCK_CABIN      = QColor("#3366CC")   # 캐빈 (약간 밝은 파란색)
COLOR_TRUCK_WHEEL      = QColor("#222222")   # 바퀴
COLOR_TRUCK_BORDER     = QColor("#112244")
COLOR_EXIT_NODE        = QColor("#D0D0D0")   # exitNode 영역 (회색)
COLOR_CNC_IDLE         = QColor("#B8C8D8")   # CNC 대기 (연한 회색-파랑)
COLOR_CNC_BUSY         = QColor("#FFA500")   # CNC 가공 중 (주황)
COLOR_CNC_BORDER       = QColor("#445566")   # CNC 외곽선
COLOR_CNC_DETAIL       = QColor("#666666")   # CNC 디테일 (스핀들 등)


# ─────────────────────────────────────────────────────────────────────────────
# PalletItem — 애니메이션이 있는 팔레트 아이콘
# ─────────────────────────────────────────────────────────────────────────────

class PalletItem(QGraphicsObject):
    """
    씬 위를 이동하는 Pallet 아이콘.

    QGraphicsObject = QObject + QGraphicsItem 이므로
    pos 가 Qt property 로 노출되어 QPropertyAnimation 으로 보간 가능하다.
    """

    W: int = config.PALLET_ITEM_W
    H: int = config.PALLET_ITEM_H

    def __init__(self, pallet_id: int, parent=None):
        super().__init__(parent)
        self.pallet_id = pallet_id
        self._animation: QPropertyAnimation | None = None
        self.setZValue(10)
        self.setToolTip(f"Pallet #{pallet_id}")

    # ── QGraphicsItem 필수 메서드 ─────────────────────────────────────────

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self.W, self.H)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 팔레트 몸통
        painter.setBrush(QBrush(COLOR_PALLET_FILL))
        painter.setPen(QPen(COLOR_PALLET_BORDER, 1.2))
        painter.drawRoundedRect(self.boundingRect(), 2, 2)

        # 수평선 2개 (팔레트 판 모양 표현)
        painter.setPen(QPen(COLOR_PALLET_BORDER, 0.8))
        third = self.H / 3
        painter.drawLine(
            QPointF(2, third), QPointF(self.W - 2, third)
        )
        painter.drawLine(
            QPointF(2, third * 2), QPointF(self.W - 2, third * 2)
        )

        # ID 텍스트
        painter.setPen(QPen(QColor("#333333")))
        painter.setFont(QFont("Arial", 4))
        painter.drawText(
            self.boundingRect(),
            Qt.AlignmentFlag.AlignCenter,
            str(self.pallet_id),
        )

    # ── 애니메이션 ────────────────────────────────────────────────────────

    def animate_to(
        self,
        target: QPointF,
        duration_ms: int = 800,
        on_finished=None,
    ) -> None:
        """
        현재 위치에서 target 까지 duration_ms 동안 이동 애니메이션을 실행한다.

        on_finished 콜백이 있으면 애니메이션 완료 시 호출한다.
        """
        if (
            self._animation is not None
            and self._animation.state() == QAbstractAnimation.State.Running
        ):
            self._animation.stop()

        anim = QPropertyAnimation(self, b"pos", self)
        anim.setStartValue(self.pos())
        anim.setEndValue(target)
        anim.setDuration(duration_ms)
        anim.setEasingCurve(QEasingCurve.Type.InOutQuad)

        if on_finished:
            anim.finished.connect(on_finished)

        self._animation = anim
        anim.start()

    def stop_animation(self) -> None:
        if self._animation is not None:
            self._animation.stop()


# ─────────────────────────────────────────────────────────────────────────────
# ForkliftItem — 애니메이션이 있는 지게차 아이콘
# ─────────────────────────────────────────────────────────────────────────────

class ForkliftItem(QGraphicsObject):
    """
    씬 위를 이동하는 지게차 아이콘.

    외형: 주황색 차체(직사각형) + 앞쪽 포크 2개 + ID 숫자
    """

    W: int = config.FORKLIFT_ITEM_W
    H: int = config.FORKLIFT_ITEM_H

    def __init__(self, forklift_id: int, parent=None):
        super().__init__(parent)
        self.forklift_id = forklift_id
        self._animation: QPropertyAnimation | None = None
        self.setZValue(11)
        self.setToolTip(f"Forklift #{forklift_id}")

    def boundingRect(self) -> QRectF:
        fork_len = 5
        return QRectF(0, 0, self.W + fork_len, self.H)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        fork_len = 5
        body_w   = self.W
        body_h   = self.H

        # 차체 (주황색 직사각형)
        painter.setBrush(QBrush(COLOR_FORKLIFT_BODY))
        painter.setPen(QPen(COLOR_FORKLIFT_BORDER, 1.2))
        painter.drawRoundedRect(QRectF(0, 0, body_w, body_h), 2, 2)

        # 포크 2개 (차체 오른쪽에 얇은 직사각형)
        fork_w    = fork_len
        fork_h    = max(2, body_h // 5)
        fork_gap  = body_h // 4
        fork_y1   = fork_gap
        fork_y2   = body_h - fork_gap - fork_h

        painter.setBrush(QBrush(COLOR_FORKLIFT_FORK))
        painter.setPen(QPen(COLOR_FORKLIFT_BORDER, 0.8))
        painter.drawRect(QRectF(body_w, fork_y1, fork_w, fork_h))
        painter.drawRect(QRectF(body_w, fork_y2, fork_w, fork_h))

        # ID 텍스트
        painter.setPen(QPen(QColor("#FFFFFF")))
        painter.setFont(QFont("Arial", 4, QFont.Weight.Bold))
        painter.drawText(
            QRectF(0, 0, body_w, body_h),
            Qt.AlignmentFlag.AlignCenter,
            str(self.forklift_id),
        )

    def animate_to(
        self,
        target: QPointF,
        duration_ms: int = None,
        on_finished=None,
    ) -> None:
        """현재 위치에서 target 까지 이동 애니메이션을 실행한다."""
        if duration_ms is None:
            duration_ms = config.ANIM_FORKLIFT_MS

        if (
            self._animation is not None
            and self._animation.state() == QAbstractAnimation.State.Running
        ):
            self._animation.stop()

        anim = QPropertyAnimation(self, b"pos", self)
        anim.setStartValue(self.pos())
        anim.setEndValue(target)
        anim.setDuration(duration_ms)
        anim.setEasingCurve(QEasingCurve.Type.InOutQuad)

        if on_finished:
            anim.finished.connect(on_finished)

        self._animation = anim
        anim.start()

    def stop_animation(self) -> None:
        if self._animation is not None:
            self._animation.stop()


# ─────────────────────────────────────────────────────────────────────────────
# TruckItem — 애니메이션이 있는 트럭 아이콘
# ─────────────────────────────────────────────────────────────────────────────

class TruckItem(QGraphicsObject):
    """
    씬 위를 이동하는 트럭 아이콘.

    외형: 짙은 파란색 적재함 + 캐빈 + 바퀴 4개 + "T{id}" 텍스트
    """

    W: int = config.TRUCK_ITEM_W   # 50
    H: int = config.TRUCK_ITEM_H   # 22

    def __init__(self, truck_id: int, parent=None):
        super().__init__(parent)
        self.truck_id  = truck_id
        self._animation: QPropertyAnimation | None = None
        self.setZValue(12)
        self.setToolTip(f"Truck #{truck_id}")

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self.W, self.H)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.W, self.H
        cabin_w   = w * 0.30
        cargo_w   = w - cabin_w
        wheel_r   = h * 0.18
        wheel_y   = h - wheel_r           # 바퀴 중심 y

        # 적재함 (파란색 직사각형)
        painter.setBrush(QBrush(COLOR_TRUCK_BODY))
        painter.setPen(QPen(COLOR_TRUCK_BORDER, 1.0))
        painter.drawRect(QRectF(0, 0, cargo_w, h - wheel_r * 0.6))

        # 캐빈 (약간 밝은 파란색, 오른쪽)
        painter.setBrush(QBrush(COLOR_TRUCK_CABIN))
        painter.drawRoundedRect(
            QRectF(cargo_w, 0, cabin_w, h - wheel_r * 0.6), 2, 2
        )

        # 바퀴 4개
        painter.setBrush(QBrush(COLOR_TRUCK_WHEEL))
        painter.setPen(QPen(COLOR_TRUCK_BORDER, 0.5))
        for wx in [cargo_w * 0.20, cargo_w * 0.65, cargo_w + cabin_w * 0.35, w - wheel_r]:
            painter.drawEllipse(
                QPointF(wx, wheel_y),
                wheel_r, wheel_r,
            )

        # ID 텍스트
        painter.setPen(QPen(QColor("#FFFFFF")))
        painter.setFont(QFont("Arial", 4, QFont.Weight.Bold))
        painter.drawText(
            QRectF(0, 0, cargo_w, h - wheel_r * 0.6),
            Qt.AlignmentFlag.AlignCenter,
            f"T{self.truck_id}",
        )

    def animate_to(
        self,
        target: QPointF,
        duration_ms: int = None,
        on_finished=None,
    ) -> None:
        if duration_ms is None:
            duration_ms = config.ANIM_TRUCK_MS

        if (
            self._animation is not None
            and self._animation.state() == QAbstractAnimation.State.Running
        ):
            self._animation.stop()

        anim = QPropertyAnimation(self, b"pos", self)
        anim.setStartValue(self.pos())
        anim.setEndValue(target)
        anim.setDuration(duration_ms)
        anim.setEasingCurve(QEasingCurve.Type.InOutQuad)

        if on_finished:
            anim.finished.connect(on_finished)

        self._animation = anim
        anim.start()

    def stop_animation(self) -> None:
        if self._animation is not None:
            self._animation.stop()


# ─────────────────────────────────────────────────────────────────────────────
# CNCMachineItem — Phase 5: 고정 위치 CNC 기계
# ─────────────────────────────────────────────────────────────────────────────

class CNCMachineItem(QGraphicsObject):
    """
    고정 위치에 배치되는 CNC 기계 표시 아이템.

    상태에 따라 배경색이 변한다:
      IDLE → 연한 회색-파랑
      BUSY → 주황색 (가공 중 표시)
    """

    W: int = config.CNC_ITEM_W
    H: int = config.CNC_ITEM_H

    def __init__(self, cnc_id: int, parent=None):
        super().__init__(parent)
        self.cnc_id           = cnc_id
        self._busy: bool      = False
        self._pallet_id: int | None = None
        self.setZValue(3)
        self.setToolTip(f"CNC {cnc_id + 1} (idle)")

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self.W, self.H)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 본체 (둥근 직사각형) — 상태색
        body_color = COLOR_CNC_BUSY if self._busy else COLOR_CNC_IDLE
        painter.setBrush(QBrush(body_color))
        painter.setPen(QPen(COLOR_CNC_BORDER, 1.5))
        painter.drawRoundedRect(QRectF(0, 0, self.W, self.H), 4, 4)

        # 상단 디테일 — 스핀들 영역
        head_h = self.H * 0.30
        painter.setBrush(QBrush(COLOR_CNC_DETAIL))
        painter.setPen(QPen(COLOR_CNC_BORDER, 0.8))
        painter.drawRect(QRectF(self.W * 0.15, 4, self.W * 0.70, head_h))

        # BUSY 표시기 (점멸 대신 작은 빨간 원)
        if self._busy:
            painter.setBrush(QBrush(QColor("#FF3030")))
            painter.setPen(QPen(QColor("#990000"), 0.5))
            painter.drawEllipse(
                QPointF(self.W - 8, 8),
                3.0, 3.0,
            )

        # ID 텍스트
        painter.setPen(QPen(QColor("#222222")))
        painter.setFont(QFont("Arial", 8, QFont.Weight.Bold))
        painter.drawText(
            QRectF(0, head_h + 4, self.W, self.H - head_h - 4),
            Qt.AlignmentFlag.AlignCenter,
            f"CNC {self.cnc_id + 1}",
        )

    def set_busy(self, busy: bool, pallet_id: int | None = None) -> None:
        self._busy      = busy
        self._pallet_id = pallet_id if busy else None
        if busy:
            self.setToolTip(f"CNC {self.cnc_id + 1} (processing pallet #{pallet_id})")
        else:
            self.setToolTip(f"CNC {self.cnc_id + 1} (idle)")
        self.update()


# ─────────────────────────────────────────────────────────────────────────────
# RackCellItem — 개별 rack 셀
# ─────────────────────────────────────────────────────────────────────────────

class RackCellItem(QGraphicsRectItem):
    """
    rack 의 단일 셀.
    점유 상태에 따라 배경색이 변한다.
    """

    def __init__(
        self,
        rack_idx: int,
        bay: int,
        shelf: int,
        x: float, y: float,
        w: float = config.CELL_W,
        h: float = config.CELL_H,
        parent=None,
    ):
        super().__init__(x, y, w, h, parent)
        self.rack_idx = rack_idx
        self.bay      = bay
        self.shelf    = shelf
        self.occupied = False

        self.setPen(QPen(COLOR_CELL_BORDER, 0.8))
        self._refresh()
        self.setToolTip(f"Rack {rack_idx}  Bay {bay}  Shelf {shelf}\n(empty)")

    def set_occupied(self, pallet_id: int) -> None:
        self.occupied = True
        self._refresh()
        self.setToolTip(
            f"Rack {self.rack_idx}  Bay {self.bay}  Shelf {self.shelf}\n"
            f"Pallet #{pallet_id}"
        )

    def set_free(self) -> None:
        self.occupied = False
        self._refresh()
        self.setToolTip(
            f"Rack {self.rack_idx}  Bay {self.bay}  Shelf {self.shelf}\n(empty)"
        )

    def _refresh(self) -> None:
        color = COLOR_CELL_OCCUPIED if self.occupied else COLOR_CELL_FREE
        self.setBrush(QBrush(color))

    @property
    def cell_center(self) -> QPointF:
        r = self.rect()
        return QPointF(r.x() + r.width() / 2, r.y() + r.height() / 2)


# ─────────────────────────────────────────────────────────────────────────────
# NodeAreaItem — receivingDock / forkliftParking 노드 표시
# ─────────────────────────────────────────────────────────────────────────────

class NodeAreaItem(QGraphicsRectItem):
    """네트워크 노드 영역(사각형 + 라벨)."""

    def __init__(
        self,
        x: float, y: float, w: float, h: float,
        label: str,
        color: QColor,
        parent=None,
    ):
        super().__init__(x, y, w, h, parent)
        self.setZValue(0)
        self.setBrush(QBrush(color))
        self.setPen(QPen(color.darker(150), 1.5))

        # 라벨 (노드 중앙)
        text = QGraphicsTextItem(label, self)
        text.setDefaultTextColor(QColor("#1A3A1A"))
        text.setFont(QFont("Arial", 8, QFont.Weight.Bold))
        tw = text.boundingRect().width()
        th = text.boundingRect().height()
        text.setPos(x + (w - tw) / 2, y + (h - th) / 2)

    @property
    def center(self) -> QPointF:
        r = self.rect()
        return QPointF(r.x() + r.width() / 2, r.y() + r.height() / 2)


# ─────────────────────────────────────────────────────────────────────────────
# PathLineItem — 노드 간 경로 점선
# ─────────────────────────────────────────────────────────────────────────────

class PathLineItem(QGraphicsLineItem):
    """노드 간 이동 경로를 점선으로 표시한다."""

    def __init__(self, x1: float, y1: float, x2: float, y2: float, parent=None):
        super().__init__(x1, y1, x2, y2, parent)
        pen = QPen(COLOR_PATH, 1.5)
        pen.setStyle(Qt.PenStyle.DashLine)
        self.setPen(pen)
        self.setZValue(1)
