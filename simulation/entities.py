"""simulation/entities.py

Pallet / Truck 엔티티 클래스 정의.
SimPy 의존성이 없는 순수 데이터 클래스 — 단독 테스트 가능.
"""

from __future__ import annotations

from enum import Enum, auto
from dataclasses import dataclass, field
from typing import Optional


# ─────────────────────────────────────────────────────────────────────────────
# Pallet
# ─────────────────────────────────────────────────────────────────────────────

class PalletState(Enum):
    ARRIVING   = auto()   # receivingDock 에 막 도착
    STORING    = auto()   # rack 셀로 이동 중 (셀 배정됨)
    IN_STORAGE = auto()   # rack 셀에 적재되어 대기
    RETRIEVING = auto()   # rack → CNC 이동 중
    PROCESSING = auto()   # Phase 5: CNC 에서 가공 중
    DONE       = auto()   # Sink 처리 완료


@dataclass
class Pallet:
    id:           int
    arrival_time: float
    truck_id:     Optional[int]   = field(default=None)   # Phase 4: 어느 트럭이 배달했는지
    cnc_id:       Optional[int]   = field(default=None)   # Phase 5: 어느 CNC 에서 가공할지
    state:        PalletState     = field(default=PalletState.ARRIVING)

    # rack 내 점유 셀 좌표 (rack_idx, bay, shelf) — Store 성공 후 설정
    rack_cell: Optional[tuple[int, int, int]] = field(default=None)

    # 각 단계 진입 시각 (통계용)
    store_time:      Optional[float] = field(default=None)
    retrieve_time:   Optional[float] = field(default=None)
    processing_time: Optional[float] = field(default=None)   # Phase 5: 가공 시작 시각
    done_time:       Optional[float] = field(default=None)

    # ── 상태 전이 헬퍼 ──────────────────────────────────────────────────────

    def set_storing(self, sim_time: float, cell: tuple[int, int, int]) -> None:
        self.state      = PalletState.STORING
        self.store_time = sim_time
        self.rack_cell  = cell

    def set_in_storage(self) -> None:
        self.state = PalletState.IN_STORAGE

    def set_retrieving(self, sim_time: float) -> None:
        self.state         = PalletState.RETRIEVING
        self.retrieve_time = sim_time

    def set_processing(self, sim_time: float) -> None:
        self.state           = PalletState.PROCESSING
        self.processing_time = sim_time

    def set_done(self, sim_time: float) -> None:
        self.state     = PalletState.DONE
        self.done_time = sim_time
        self.rack_cell = None

    # ── 통계 프로퍼티 ────────────────────────────────────────────────────────

    @property
    def sojourn_time(self) -> Optional[float]:
        """총 체류 시간 (도착 ~ Sink)"""
        if self.done_time is None:
            return None
        return self.done_time - self.arrival_time

    @property
    def storage_wait_time(self) -> Optional[float]:
        """rack 내 순수 대기 시간 (Store 완료 ~ Retrieve 시작)"""
        if self.store_time is None or self.retrieve_time is None:
            return None
        return self.retrieve_time - self.store_time

    def __repr__(self) -> str:
        return (
            f"Pallet(id={self.id}, truck={self.truck_id}, "
            f"state={self.state.name}, cell={self.rack_cell})"
        )


# ─────────────────────────────────────────────────────────────────────────────
# Truck
# ─────────────────────────────────────────────────────────────────────────────

class TruckState(Enum):
    TRAVELING_TO_DOCK = auto()   # exitNode → dock 이동 중
    UNLOADING         = auto()   # dock 에서 하역 대기 중
    TRAVELING_TO_EXIT = auto()   # dock → exitNode 이동 중
    DONE              = auto()   # 씬 이탈 완료


@dataclass
class Truck:
    id:           int
    arrival_time: float
    n_pallets:    int
    state: TruckState = field(default=TruckState.TRAVELING_TO_DOCK)

    def set_unloading(self) -> None:
        self.state = TruckState.UNLOADING

    def set_traveling_to_exit(self) -> None:
        self.state = TruckState.TRAVELING_TO_EXIT

    def set_done(self) -> None:
        self.state = TruckState.DONE

    def __repr__(self) -> str:
        return f"Truck(id={self.id}, state={self.state.name}, pallets={self.n_pallets})"


# ─────────────────────────────────────────────────────────────────────────────
# CNC Machine (Phase 5)
# ─────────────────────────────────────────────────────────────────────────────

class CNCState(Enum):
    IDLE = auto()   # 대기 중
    BUSY = auto()   # pallet 가공 중


@dataclass
class CNCMachine:
    """
    Static resource — 고정 위치에 배치된 CNC 기계.

    AnyLogic 의 ResourcePool(static) 과 동일한 의미. CNCPool 이 다수 인스턴스를 관리.
    """
    id:                 int
    state:              CNCState     = field(default=CNCState.IDLE)
    current_pallet_id:  Optional[int] = field(default=None)
    total_processed:    int          = field(default=0)

    def set_busy(self, pallet_id: int) -> None:
        self.state             = CNCState.BUSY
        self.current_pallet_id = pallet_id

    def set_idle(self) -> None:
        self.state             = CNCState.IDLE
        self.current_pallet_id = None
        self.total_processed  += 1

    def __repr__(self) -> str:
        return (
            f"CNCMachine(id={self.id}, state={self.state.name}, "
            f"current_pallet={self.current_pallet_id}, processed={self.total_processed})"
        )
