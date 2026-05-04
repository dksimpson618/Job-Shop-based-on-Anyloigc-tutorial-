"""visualization/scene.py

JobShopScene : QGraphicsScene 서브클래스.
  - 공장 바닥 레이아웃(노드, rack, 경로, CNC 기계)을 정적으로 그린다.
  - SimulationThread 의 시그널을 슬롯으로 받아 PalletItem / ForkliftItem / TruckItem
    / CNCMachineItem 을 생성·이동·삭제한다.

Phase 5: CNC 기계 추가, rack→CNC 운반, CNC 가공 애니메이션.
"""

from __future__ import annotations

from PyQt6.QtCore import QPointF, pyqtSlot
from PyQt6.QtGui import QColor, QBrush, QPen, QFont
from PyQt6.QtWidgets import QGraphicsScene, QGraphicsRectItem, QGraphicsTextItem

from visualization.items import (
    PalletItem, ForkliftItem, TruckItem, CNCMachineItem,
    RackCellItem, NodeAreaItem, PathLineItem,
    COLOR_NODE_DOCK, COLOR_NODE_PARKING, COLOR_RACK_BG, COLOR_EXIT_NODE,
)
from simulation.engine import SimSignals
import config


class JobShopScene(QGraphicsScene):
    """
    씬 좌표계: 좌상단 (0,0), x 오른쪽, y 아래.

    주요 영역
    ──────────
    exitNode        : 좌측 상단 (트럭 진입/진출)
    receivingDock   : 좌측 중앙
    Storage (rack)  : 중앙
    forkliftParking : 우측 중앙
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSceneRect(0, 0, config.SCENE_W, config.SCENE_H)
        self.setBackgroundBrush(QBrush(QColor("#F0EDE8")))

        # 정적 아이템
        self._cells: dict[tuple, RackCellItem] = {}
        self._cncs:  dict[int, CNCMachineItem] = {}

        # 동적 아이템 — 팔레트
        self._pallets:      dict[int, PalletItem]           = {}
        self._pallet_cell:  dict[int, tuple[int, int, int]] = {}
        self._pending_store: dict[tuple[int, int, int], int] = {}

        # 동적 아이템 — 지게차
        self._forklifts: dict[int, ForkliftItem] = {}
        # forklift 가 운반 중인 pallet 매핑 (CNC 운반 중 forklift_id → pallet_id)
        self._forklift_pallet: dict[int, int] = {}

        # 동적 아이템 — 트럭
        self._trucks: dict[int, TruckItem] = {}

        self._build_layout()

    # ─────────────────────────────────────────────────────────────────────────
    # 1. 정적 레이아웃 구성
    # ─────────────────────────────────────────────────────────────────────────

    def _build_layout(self) -> None:
        self._draw_floor()
        self._draw_exit_node()
        self._draw_nodes()
        self._draw_rack()
        self._draw_cncs()
        self._draw_paths()
        self._draw_forklifts()
        self._draw_title()

    def _draw_floor(self) -> None:
        border = QGraphicsRectItem(10, 10, config.SCENE_W - 20, config.SCENE_H - 20)
        border.setBrush(QBrush(QColor("#E8E4DE")))
        border.setPen(QPen(QColor("#BBAA99"), 1.5))
        border.setZValue(-1)
        self.addItem(border)

    def _draw_exit_node(self) -> None:
        """트럭 진입/진출 지점 (dock 위쪽)."""
        ex, ey, ew, eh = config.EXIT_NODE_RECT
        exit_node = NodeAreaItem(ex, ey, ew, eh, "exitNode", COLOR_EXIT_NODE)
        self.addItem(exit_node)

        # 라벨 (하단)
        t = QGraphicsTextItem("exitNode")
        t.setDefaultTextColor(QColor("#666666"))
        t.setFont(QFont("Arial", 7))
        tw = t.boundingRect().width()
        t.setPos(ex + (ew - tw) / 2, ey + eh + 2)
        self.addItem(t)

        # exitNode 하단 → dock 상단 점선 경로
        dx, dy, dw, dh = config.DOCK_RECT
        truck_path = PathLineItem(
            ex + ew / 2, ey + eh,
            dx + dw / 2, dy,
        )
        self.addItem(truck_path)

    def _draw_nodes(self) -> None:
        dx, dy, dw, dh = config.DOCK_RECT
        dock = NodeAreaItem(dx, dy, dw, dh, "receiving\nDock", COLOR_NODE_DOCK)
        self.addItem(dock)

        px, py, pw, ph = config.PARKING_RECT
        parking = NodeAreaItem(px, py, pw, ph, "forklift\nParking", COLOR_NODE_PARKING)
        self.addItem(parking)

        for label, x, w in [
            ("receivingDock", dx, dw),
            ("forkliftParking", px, pw),
        ]:
            t = QGraphicsTextItem(label)
            t.setDefaultTextColor(QColor("#555555"))
            t.setFont(QFont("Arial", 7))
            tw = t.boundingRect().width()
            t.setPos(x + (w - tw) / 2, dy + dh + 4)
            self.addItem(t)

    def _draw_rack(self) -> None:
        rack_total_w = 2 * config.RACK_BAYS * config.CELL_W + config.AISLE_W
        rack_total_h = config.RACK_SHELVES * config.CELL_H

        bg = QGraphicsRectItem(
            config.RACK_ORIGIN_X - 5, config.RACK_ORIGIN_Y - 5,
            rack_total_w + 10, rack_total_h + 10,
        )
        bg.setBrush(QBrush(COLOR_RACK_BG))
        bg.setPen(QPen(QColor("#9A8878"), 1))
        bg.setZValue(0)
        self.addItem(bg)

        aisle_x = config.RACK_ORIGIN_X + config.RACK_BAYS * config.CELL_W
        aisle_bg = QGraphicsRectItem(
            aisle_x, config.RACK_ORIGIN_Y,
            config.AISLE_W, rack_total_h,
        )
        aisle_bg.setBrush(QBrush(QColor("#C8BFB0")))
        aisle_bg.setPen(QPen(QColor("#9A8878"), 0))
        aisle_bg.setZValue(1)
        self.addItem(aisle_bg)

        for rack_idx in range(2):
            for bay in range(config.RACK_BAYS):
                for shelf in range(config.RACK_SHELVES):
                    cx, cy = self._cell_to_scene(rack_idx, bay, shelf)
                    cell = RackCellItem(
                        rack_idx, bay, shelf, cx, cy,
                        config.CELL_W, config.CELL_H,
                    )
                    cell.setZValue(2)
                    self.addItem(cell)
                    self._cells[(rack_idx, bay, shelf)] = cell

        for rack_idx in range(2):
            lx = (
                config.RACK_ORIGIN_X
                + rack_idx * (config.RACK_BAYS * config.CELL_W + config.AISLE_W)
                + (config.RACK_BAYS * config.CELL_W) / 2
            )
            t = QGraphicsTextItem(f"Rack {rack_idx + 1}")
            t.setDefaultTextColor(QColor("#444444"))
            t.setFont(QFont("Arial", 8, QFont.Weight.Bold))
            tw = t.boundingRect().width()
            t.setPos(lx - tw / 2, config.RACK_ORIGIN_Y - 20)
            self.addItem(t)

        for shelf in range(config.RACK_SHELVES):
            _, cy = self._cell_to_scene(0, 0, shelf)
            t = QGraphicsTextItem(str(shelf + 1))
            t.setDefaultTextColor(QColor("#888888"))
            t.setFont(QFont("Arial", 6))
            th = t.boundingRect().height()
            t.setPos(config.RACK_ORIGIN_X - 18, cy + (config.CELL_H - th) / 2)
            self.addItem(t)

    def _draw_cncs(self) -> None:
        """우측에 CNC 기계 2대를 배치한다 (Phase 5)."""
        for cid, rect in [(0, config.CNC1_RECT), (1, config.CNC2_RECT)]:
            cx, cy, cw, ch = rect
            item = CNCMachineItem(cid)
            item.setPos(QPointF(cx, cy))
            self.addItem(item)
            self._cncs[cid] = item

            # 라벨 (CNC 위)
            t = QGraphicsTextItem(f"nodeCNC{cid + 1}")
            t.setDefaultTextColor(QColor("#666666"))
            t.setFont(QFont("Arial", 7))
            tw = t.boundingRect().width()
            t.setPos(cx + (cw - tw) / 2, cy - 16)
            self.addItem(t)

    def _draw_paths(self) -> None:
        dx, dy, dw, dh = config.DOCK_RECT
        px, py, pw, ph = config.PARKING_RECT
        rack_total_h = config.RACK_SHELVES * config.CELL_H
        rack_mid_y   = config.RACK_ORIGIN_Y + rack_total_h / 2

        self.addItem(PathLineItem(dx + dw, dy + dh / 2, config.RACK_ORIGIN_X, rack_mid_y))

        rack_right_x = (
            config.RACK_ORIGIN_X
            + 2 * config.RACK_BAYS * config.CELL_W
            + config.AISLE_W
        )
        # rack 우측 → forkliftParking
        self.addItem(PathLineItem(rack_right_x, rack_mid_y, px, py + ph / 2))

        # rack 우측 → 각 CNC (Phase 5)
        for rect in (config.CNC1_RECT, config.CNC2_RECT):
            cx, cy, cw, ch = rect
            self.addItem(PathLineItem(
                rack_right_x, rack_mid_y,
                cx, cy + ch / 2,
            ))
            # forkliftParking ↔ CNC 경로 (forklift 단독 복귀용)
            self.addItem(PathLineItem(
                px + pw, py + ph / 2,
                cx, cy + ch / 2,
            ))

    def _draw_forklifts(self) -> None:
        px, py, pw, ph = config.PARKING_RECT
        n     = config.FORKLIFT_CAPACITY
        fw, fh = ForkliftItem.W, ForkliftItem.H
        cols  = 2
        h_gap = (pw - cols * fw) / (cols + 1)
        rows  = (n + cols - 1) // cols
        v_gap = (ph - rows * fh) / (rows + 1)

        for fid in range(n):
            col = fid % cols
            row = fid // cols
            item = ForkliftItem(fid)
            item.setPos(QPointF(
                px + h_gap + col * (fw + h_gap),
                py + v_gap + row * (fh + v_gap),
            ))
            self.addItem(item)
            self._forklifts[fid] = item

    def _draw_title(self) -> None:
        title = QGraphicsTextItem("Job Shop — Phase 5  (SimPy + PyQt6)")
        title.setDefaultTextColor(QColor("#333333"))
        title.setFont(QFont("Arial", 11, QFont.Weight.Bold))
        tw = title.boundingRect().width()
        title.setPos((config.SCENE_W - tw) / 2, 14)
        self.addItem(title)

    # ─────────────────────────────────────────────────────────────────────────
    # 2. 좌표 변환 헬퍼
    # ─────────────────────────────────────────────────────────────────────────

    def _cell_to_scene(self, rack_idx: int, bay: int, shelf: int) -> tuple[float, float]:
        x = (
            config.RACK_ORIGIN_X
            + rack_idx * (config.RACK_BAYS * config.CELL_W + config.AISLE_W)
            + bay * config.CELL_W
        )
        y = config.RACK_ORIGIN_Y + (config.RACK_SHELVES - 1 - shelf) * config.CELL_H
        return x, y

    def _pallet_pos_at_cell(self, rack_idx: int, bay: int, shelf: int) -> QPointF:
        cx, cy = self._cell_to_scene(rack_idx, bay, shelf)
        return QPointF(
            cx + (config.CELL_W - PalletItem.W) / 2,
            cy + (config.CELL_H - PalletItem.H) / 2,
        )

    def _forklift_pos_at_cell(self, rack_idx: int, bay: int, shelf: int) -> QPointF:
        cx, cy = self._cell_to_scene(rack_idx, bay, shelf)
        return QPointF(
            cx + (config.CELL_W - ForkliftItem.W) / 2,
            cy + (config.CELL_H - ForkliftItem.H) / 2,
        )

    def _dock_spawn_pos(self) -> QPointF:
        dx, dy, dw, dh = config.DOCK_RECT
        return QPointF(
            dx + (dw - PalletItem.W) / 2,
            dy + (dh - PalletItem.H) / 2,
        )

    def _forklift_dock_pos(self, fid: int) -> QPointF:
        dx, dy, dw, dh = config.DOCK_RECT
        fw, fh = ForkliftItem.W, ForkliftItem.H
        offset_y = (fid % 3) * (fh + 3)
        return QPointF(
            dx + (dw - fw) / 2,
            dy + (dh - fh) / 2 + offset_y - (fh + 3),
        )

    def _parking_pos(self) -> QPointF:
        px, py, pw, ph = config.PARKING_RECT
        return QPointF(
            px + (pw - PalletItem.W) / 2,
            py + (ph - PalletItem.H) / 2,
        )

    def _forklift_parking_pos(self, fid: int) -> QPointF:
        px, py, pw, ph = config.PARKING_RECT
        fw, fh = ForkliftItem.W, ForkliftItem.H
        cols  = 2
        h_gap = (pw - cols * fw) / (cols + 1)
        rows  = (config.FORKLIFT_CAPACITY + cols - 1) // cols
        v_gap = (ph - rows * fh) / (rows + 1)
        return QPointF(
            px + h_gap + (fid % cols) * (fw + h_gap),
            py + v_gap + (fid // cols) * (fh + v_gap),
        )

    def _exit_node_pos(self) -> QPointF:
        """TruckItem 이 exitNode 에 배치될 때의 좌상단 씬 좌표."""
        ex, ey, ew, eh = config.EXIT_NODE_RECT
        return QPointF(
            ex + (ew - TruckItem.W) / 2,
            ey + (eh - TruckItem.H) / 2,
        )

    def _truck_dock_pos(self) -> QPointF:
        """TruckItem 이 dock 에 도착했을 때의 씬 좌표."""
        dx, dy, dw, dh = config.DOCK_RECT
        return QPointF(
            dx + (dw - TruckItem.W) / 2,
            dy + (dh - TruckItem.H) / 2,
        )

    # ── CNC 좌표 헬퍼 (Phase 5) ───────────────────────────────────────────

    def _cnc_rect(self, cnc_id: int) -> tuple[float, float, float, float]:
        return config.CNC1_RECT if cnc_id == 0 else config.CNC2_RECT

    def _pallet_pos_at_cnc(self, cnc_id: int) -> QPointF:
        cx, cy, cw, ch = self._cnc_rect(cnc_id)
        return QPointF(
            cx + (cw - PalletItem.W) / 2,
            cy + ch + 2,   # pallet 은 CNC 바로 아래에 표시
        )

    def _forklift_pos_at_cnc(self, cnc_id: int) -> QPointF:
        cx, cy, cw, ch = self._cnc_rect(cnc_id)
        return QPointF(
            cx + (cw - ForkliftItem.W) / 2,
            cy + ch + 4 + PalletItem.H,   # pallet 아래에 forklift
        )

    # ─────────────────────────────────────────────────────────────────────────
    # 3. SimSignals 연결
    # ─────────────────────────────────────────────────────────────────────────

    def connect_signals(self, signals: SimSignals) -> None:
        # 팔레트
        signals.pallet_arrived.connect(self.on_pallet_arrived)
        signals.pallet_storing.connect(self.on_pallet_storing)
        signals.pallet_stored.connect(self.on_pallet_stored)
        signals.pallet_retrieving.connect(self.on_pallet_retrieving)
        signals.pallet_done.connect(self.on_pallet_done)
        # 지게차
        signals.forklift_to_dock.connect(self.on_forklift_to_dock)
        signals.forklift_to_cell.connect(self.on_forklift_to_cell)
        signals.forklift_to_parking.connect(self.on_forklift_to_parking)
        # 트럭
        signals.truck_arrived.connect(self.on_truck_arrived)
        signals.truck_at_dock.connect(self.on_truck_at_dock)
        signals.truck_unloaded.connect(self.on_truck_unloaded)
        signals.truck_done.connect(self.on_truck_done)
        # CNC (Phase 5)
        signals.forklift_to_cnc.connect(self.on_forklift_to_cnc)
        signals.forklift_from_cnc.connect(self.on_forklift_from_cnc)
        signals.cnc_busy.connect(self.on_cnc_busy)
        signals.cnc_idle.connect(self.on_cnc_idle)

    # ─────────────────────────────────────────────────────────────────────────
    # 4. 팔레트 슬롯
    # ─────────────────────────────────────────────────────────────────────────

    @pyqtSlot(int, float)
    def on_pallet_arrived(self, pallet_id: int, sim_time: float) -> None:
        """Pallet 이 dock 에 도착 → PalletItem 생성 후 대기."""
        item = PalletItem(pallet_id)
        item.setPos(self._dock_spawn_pos())
        self.addItem(item)
        self._pallets[pallet_id] = item

    @pyqtSlot(int, int, int, int, float)
    def on_pallet_storing(
        self, pallet_id: int, rack_idx: int, bay: int, shelf: int, sim_time: float,
    ) -> None:
        """셀 배정 완료 → occupied 표시 + pending_store 등록 (애니메이션은 forklift_to_cell 에서)."""
        cell_key = (rack_idx, bay, shelf)
        self._pallet_cell[pallet_id] = cell_key
        cell_item = self._cells.get(cell_key)
        if cell_item:
            cell_item.set_occupied(pallet_id)
        self._pending_store[cell_key] = pallet_id

    @pyqtSlot(int, float)
    def on_pallet_stored(self, pallet_id: int, sim_time: float) -> None:
        pass

    @pyqtSlot(int, float)
    def on_pallet_retrieving(self, pallet_id: int, sim_time: float) -> None:
        """셀 free 만 수행. Phase 5 에서 pallet 의 rack→CNC 애니메이션은
        on_forklift_to_cnc 가 담당한다 (forklift 와 동시 이동)."""
        cell_key = self._pallet_cell.pop(pallet_id, None)
        if cell_key:
            cell_item = self._cells.get(cell_key)
            if cell_item:
                cell_item.set_free()

    @pyqtSlot(int, float)
    def on_pallet_done(self, pallet_id: int, sim_time: float) -> None:
        if pallet_id in self._pallets:
            item = self._pallets.pop(pallet_id)
            item.stop_animation()
            self.removeItem(item)

    # ─────────────────────────────────────────────────────────────────────────
    # 5. 지게차 슬롯
    # ─────────────────────────────────────────────────────────────────────────

    @pyqtSlot(int, float)
    def on_forklift_to_dock(self, fid: int, sim_time: float) -> None:
        item = self._forklifts.get(fid)
        if item:
            item.animate_to(self._forklift_dock_pos(fid), duration_ms=config.ANIM_FORKLIFT_MS)

    @pyqtSlot(int, int, int, int, float)
    def on_forklift_to_cell(
        self, fid: int, rack_idx: int, bay: int, shelf: int, sim_time: float,
    ) -> None:
        item = self._forklifts.get(fid)
        if item is None:
            return

        cell_key    = (rack_idx, bay, shelf)
        cell_target = self._forklift_pos_at_cell(rack_idx, bay, shelf)

        pid = self._pending_store.pop(cell_key, None)
        if pid is not None:
            # Store: dock → rack (지게차 + pallet 동시)
            item.setPos(self._forklift_dock_pos(fid))
            item.animate_to(cell_target, duration_ms=config.ANIM_FORKLIFT_MS)
            pallet = self._pallets.get(pid)
            if pallet:
                pallet.animate_to(
                    self._pallet_pos_at_cell(rack_idx, bay, shelf),
                    duration_ms=config.ANIM_FORKLIFT_MS,
                )
        else:
            # Retrieve: parking → rack (지게차만)
            item.animate_to(cell_target, duration_ms=config.ANIM_FORKLIFT_MS)

    @pyqtSlot(int, float)
    def on_forklift_to_parking(self, fid: int, sim_time: float) -> None:
        item = self._forklifts.get(fid)
        if item:
            item.animate_to(self._forklift_parking_pos(fid), duration_ms=config.ANIM_FORKLIFT_MS)

    # ─────────────────────────────────────────────────────────────────────────
    # 6. 트럭 슬롯
    # ─────────────────────────────────────────────────────────────────────────

    @pyqtSlot(int, float)
    def on_truck_arrived(self, tid: int, sim_time: float) -> None:
        """트럭이 exitNode 에 나타남 → TruckItem 생성."""
        item = TruckItem(tid)
        item.setPos(self._exit_node_pos())
        self.addItem(item)
        self._trucks[tid] = item

    @pyqtSlot(int, float)
    def on_truck_at_dock(self, tid: int, sim_time: float) -> None:
        """트럭이 dock 으로 이동."""
        item = self._trucks.get(tid)
        if item:
            item.animate_to(self._truck_dock_pos(), duration_ms=config.ANIM_TRUCK_MS)

    @pyqtSlot(int, float)
    def on_truck_unloaded(self, tid: int, sim_time: float) -> None:
        """하역 완료 — 트럭이 exitNode 로 복귀."""
        item = self._trucks.get(tid)
        if item:
            item.animate_to(self._exit_node_pos(), duration_ms=config.ANIM_TRUCK_MS)

    @pyqtSlot(int, float)
    def on_truck_done(self, tid: int, sim_time: float) -> None:
        """트럭이 exitNode 도착 후 씬에서 소멸."""
        item = self._trucks.pop(tid, None)
        if item is None:
            return

        def _remove(i=item):
            self.removeItem(i)

        # 이미 exitNode 에 있으므로 짧은 fade-out 대신 바로 제거
        _remove()

    # ─────────────────────────────────────────────────────────────────────────
    # 7. CNC 슬롯 (Phase 5)
    # ─────────────────────────────────────────────────────────────────────────

    @pyqtSlot(int, int, int, float)
    def on_forklift_to_cnc(
        self, fid: int, cnc_id: int, pallet_id: int, sim_time: float,
    ) -> None:
        """forklift + pallet 동반: rack 셀 위치에서 CNC 위치로 동시 이동."""
        forklift = self._forklifts.get(fid)
        pallet   = self._pallets.get(pallet_id)
        if forklift is None:
            return

        self._forklift_pallet[fid] = pallet_id

        forklift_target = self._forklift_pos_at_cnc(cnc_id)
        pallet_target   = self._pallet_pos_at_cnc(cnc_id)

        forklift.animate_to(forklift_target, duration_ms=config.ANIM_CNC_FORKLIFT_MS)
        if pallet is not None:
            pallet.animate_to(pallet_target, duration_ms=config.ANIM_CNC_FORKLIFT_MS)

    @pyqtSlot(int, int, float)
    def on_forklift_from_cnc(self, fid: int, cnc_id: int, sim_time: float) -> None:
        """forklift 단독 복귀: CNC → forkliftParking."""
        self._forklift_pallet.pop(fid, None)
        forklift = self._forklifts.get(fid)
        if forklift:
            forklift.animate_to(
                self._forklift_parking_pos(fid),
                duration_ms=config.ANIM_CNC_FORKLIFT_MS,
            )

    @pyqtSlot(int, int, float)
    def on_cnc_busy(self, cnc_id: int, pallet_id: int, sim_time: float) -> None:
        """CNC 색상을 BUSY 로 전환 + pallet 위치 고정."""
        cnc = self._cncs.get(cnc_id)
        if cnc:
            cnc.set_busy(True, pallet_id)

    @pyqtSlot(int, int, float)
    def on_cnc_idle(self, cnc_id: int, pallet_id: int, sim_time: float) -> None:
        """CNC 색상 IDLE 복귀 + pallet 씬에서 제거."""
        cnc = self._cncs.get(cnc_id)
        if cnc:
            cnc.set_busy(False)

        pallet = self._pallets.pop(pallet_id, None)
        if pallet is not None:
            pallet.stop_animation()
            self.removeItem(pallet)
