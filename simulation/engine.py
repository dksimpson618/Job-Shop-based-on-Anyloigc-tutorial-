"""simulation/engine.py

SimPy 기반 Job Shop Phase 5 시뮬레이션 엔진.
Phase 5: rack 에서 sojourn time 이 끝난 pallet 을 CNC 로 운반하여 가공.

시간 단위: 분(minutes)
"""

from __future__ import annotations

import heapq
import random
import simpy
from PyQt6.QtCore import QThread, QObject, pyqtSignal, pyqtSlot

from simulation.entities import (
    Pallet, PalletState,
    Truck, TruckState,
    CNCMachine, CNCState,
)
import config


# ─────────────────────────────────────────────────────────────────────────────
# 1. Qt 시그널 묶음
# ─────────────────────────────────────────────────────────────────────────────

class SimSignals(QObject):
    """SimPy 스레드 → 메인 스레드 이벤트 채널."""

    # ── Pallet 생애주기 ──────────────────────────────────────────────────────
    pallet_arrived    = pyqtSignal(int, float)                # (pallet_id, sim_time)
    pallet_storing    = pyqtSignal(int, int, int, int, float) # (pid, rack,bay,shelf, t)
    pallet_stored     = pyqtSignal(int, float)                # (pallet_id, sim_time)
    pallet_retrieving = pyqtSignal(int, float)                # (pallet_id, sim_time)
    pallet_done       = pyqtSignal(int, float)                # (pallet_id, sim_time)

    # ── Rack 통계 ────────────────────────────────────────────────────────────
    rack_updated      = pyqtSignal(int, int, float)           # (occupied, total, sim_time)

    # ── 지게차 이동 ──────────────────────────────────────────────────────────
    forklift_to_dock    = pyqtSignal(int, float)               # (fid, sim_time)
    forklift_to_cell    = pyqtSignal(int, int, int, int, float) # (fid, rack,bay,shelf, t)
    forklift_to_parking = pyqtSignal(int, float)               # (fid, sim_time)

    # ── 트럭 생애주기 ────────────────────────────────────────────────────────
    truck_arrived  = pyqtSignal(int, float)   # (tid, sim_time) — exitNode 도착
    truck_at_dock  = pyqtSignal(int, float)   # (tid, sim_time) — dock 도착, 하역 시작
    truck_unloaded = pyqtSignal(int, float)   # (tid, sim_time) — 하역 완료, 복귀 출발
    truck_done     = pyqtSignal(int, float)   # (tid, sim_time) — exitNode 재도착, 소멸

    # ── CNC 기계 (Phase 5) ───────────────────────────────────────────────────
    forklift_to_cnc   = pyqtSignal(int, int, int, float)  # (fid, cnc_id, pid, t) — rack→CNC (forklift+pallet)
    forklift_from_cnc = pyqtSignal(int, int, float)       # (fid, cnc_id, t)      — CNC→parking (단독)
    cnc_busy          = pyqtSignal(int, int, float)       # (cnc_id, pid, t)      — pallet 도착, processing 시작
    cnc_idle          = pyqtSignal(int, int, float)       # (cnc_id, pid, t)      — processing 완료, pallet 제거
    cnc_stats         = pyqtSignal(int, float)            # (total_processed, t)

    # ── 기타 ─────────────────────────────────────────────────────────────────
    tick              = pyqtSignal(float)              # (sim_time)
    stats_updated     = pyqtSignal(int, int, float)    # (total_arrived, total_done, t)
    truck_stats       = pyqtSignal(int, float)         # (total_trucks_arrived, t)
    finished          = pyqtSignal()


# ─────────────────────────────────────────────────────────────────────────────
# 2. Rack 셀 관리 (first-available, heapq 기반)
# ─────────────────────────────────────────────────────────────────────────────

class RackManager:
    def __init__(self, env: simpy.Environment):
        self.env     = env
        self.bays    = config.RACK_BAYS
        self.shelves = config.RACK_SHELVES
        self.n_racks = 2

        self.total_cells = self.n_racks * self.bays * self.shelves

        self._heap:    list[tuple[int, int, int]] = []
        self._waiters: list[simpy.events.Event]   = []
        self.occupied: set[tuple[int, int, int]]  = set()

        for rack in range(self.n_racks):
            for bay in range(self.bays):
                for shelf in range(self.shelves):
                    heapq.heappush(self._heap, (rack, bay, shelf))

    def request(self) -> simpy.events.Event:
        event: simpy.events.Event = self.env.event()
        if self._heap:
            event.succeed(heapq.heappop(self._heap))
        else:
            self._waiters.append(event)
        return event

    def release(self, cell: tuple[int, int, int]) -> simpy.events.Event:
        self.occupied.discard(cell)
        if self._waiters:
            self._waiters.pop(0).succeed(cell)
        else:
            heapq.heappush(self._heap, cell)
        return self.env.timeout(0)

    def mark_occupied(self, cell: tuple[int, int, int]) -> None:
        self.occupied.add(cell)

    @property
    def n_occupied(self) -> int:
        return len(self.occupied)


# ─────────────────────────────────────────────────────────────────────────────
# 3. Forklift 풀 관리 (커스텀 우선순위 큐)
# ─────────────────────────────────────────────────────────────────────────────

class ForkliftPool:
    """
    heapq 기반 우선순위 Forklift 풀.

    request(priority) → forklift ID 를 직접 반환하는 단일 yield 이벤트.
    우선순위: 낮은 숫자 = 먼저 처리.

      PRIORITY_RETRIEVE = 0  → 반출 우선
      PRIORITY_STORE    = 1  → 적재 후순위
    """

    PRIORITY_RETRIEVE: int = 0
    PRIORITY_STORE:    int = 1

    def __init__(self, env: simpy.Environment, n: int = None):
        self.env = env
        self.n   = n if n is not None else config.FORKLIFT_CAPACITY
        self._available: list[int] = list(range(self.n))   # 현재 유휴 ID 목록
        self._waiters:   list      = []                    # (priority, seq, event)
        self._seq: int = 0

    def request(self, priority: int = 1) -> simpy.events.Event:
        """유휴 forklift 가 있으면 즉시 ID 를 succeed, 없으면 우선순위 큐에서 대기."""
        event = self.env.event()
        if self._available:
            event.succeed(self._available.pop(0))
        else:
            self._seq += 1
            heapq.heappush(self._waiters, (priority, self._seq, event))
        return event

    def release(self, fid: int) -> None:
        """forklift ID 반납. 대기 중인 요청이 있으면 가장 높은 우선순위 프로세스에 즉시 전달."""
        if self._waiters:
            _, _, event = heapq.heappop(self._waiters)
            event.succeed(fid)
        else:
            self._available.append(fid)


# ─────────────────────────────────────────────────────────────────────────────
# 3-bis. CNCPool — CNC 기계 자원 풀 (Phase 5)
# ─────────────────────────────────────────────────────────────────────────────

class CNCPool:
    """
    AnyLogic Static ResourcePool 에 대응. 2 대 동일 자원이므로 FIFO 로 충분.
    request() 시 CNC ID 를 반환, release() 시 ID 반납.
    """

    def __init__(self, env: simpy.Environment, n: int = None):
        self.env = env
        self.n   = n if n is not None else config.CNC_CAPACITY
        self._store: simpy.Store = simpy.Store(env, capacity=self.n)
        self.machines: dict[int, CNCMachine] = {}
        for cid in range(self.n):
            self._store.put(cid)
            self.machines[cid] = CNCMachine(id=cid)

    def request(self) -> simpy.resources.store.StoreGet:
        """CNC ID 를 가져온다 (yield 가능)."""
        return self._store.get()

    def release(self, cid: int) -> simpy.resources.store.StorePut:
        """CNC ID 반납 (yield 가능)."""
        return self._store.put(cid)


# ─────────────────────────────────────────────────────────────────────────────
# 4. 순수 SimPy 시뮬레이션 로직
# ─────────────────────────────────────────────────────────────────────────────

class JobShopSimulation:

    def __init__(self, env: simpy.Environment, signals: SimSignals):
        self.env       = env
        self.sig       = signals
        self.rack      = RackManager(env)
        self.forklifts = ForkliftPool(env)
        self.cnc_pool  = CNCPool(env)

        self._pallet_counter  = 0
        self._total_done      = 0
        self._truck_counter   = 0
        self._total_trucks    = 0
        self._total_processed = 0   # Phase 5: CNC 가공 완료 누적

        self._active: dict[int, Pallet] = {}

    @staticmethod
    def _triangular(low: float, mode: float, high: float) -> float:
        return random.triangular(low, high, mode)

    # ── Truck Source 프로세스 ──────────────────────────────────────────────

    def truck_source_process(self):
        """TRUCK_INTERARRIVAL_TIME(60분) 마다 트럭을 생성한다. 첫 트럭은 즉시."""
        while True:
            self._truck_counter += 1
            self._total_trucks  += 1
            self.env.process(self.truck_lifecycle(self._truck_counter))
            self.sig.truck_stats.emit(self._total_trucks, self.env.now)
            yield self.env.timeout(config.TRUCK_INTERARRIVAL_TIME)

    # ── Truck 생애주기 프로세스 ───────────────────────────────────────────

    def truck_lifecycle(self, tid: int):
        """
        exitNode 도착 → dock 이동 → N 팔레트 하역(dock에 내려놓음)
        → 즉시 exitNode 복귀 → Sink

        트럭은 모든 팔레트가 rack에 저장될 때까지 기다리지 않는다.
        팔레트가 dock에 놓인 후 forklift가 작업을 시작한다.
        """
        env = self.env
        sig = self.sig

        # [1] exitNode 에 트럭 나타남
        sig.truck_arrived.emit(tid, env.now)

        # [2] exitNode → dock 이동
        yield env.timeout(config.TRUCK_ENTRY_TO_DOCK_TIME)
        sig.truck_at_dock.emit(tid, env.now)

        # [3] N 팔레트 하역 — dock 에 내려놓는 순간을 unloading_done 이벤트로 표시
        #     pallet_lifecycle 은 이 이벤트를 기다린 뒤 forklift 작업을 시작한다
        unloading_done: simpy.Event = env.event()

        for _ in range(config.N_PALLETS_PER_TRUCK):
            self._pallet_counter += 1
            pid    = self._pallet_counter
            pallet = Pallet(
                id=pid,
                arrival_time=env.now,
                truck_id=tid,
            )
            self._active[pid] = pallet
            sig.pallet_arrived.emit(pid, env.now)
            sig.stats_updated.emit(self._pallet_counter, self._total_done, env.now)
            env.process(self.pallet_lifecycle(pallet, unloading_done))

        # 팔레트를 모두 dock 에 내려놨음을 알림 → forklift 작업 시작 허가
        unloading_done.succeed()

        # [4] 하역 완료 → 즉시 exitNode 복귀
        sig.truck_unloaded.emit(tid, env.now)
        yield env.timeout(config.TRUCK_DOCK_TO_EXIT_TIME)

        # [5] 트럭 소멸
        sig.truck_done.emit(tid, env.now)

    # ── Pallet 생애주기 프로세스 ──────────────────────────────────────────

    def pallet_lifecycle(self, pallet: Pallet, unloading_done: simpy.Event = None):
        """
        ── 대기 단계 ──
        0. 트럭이 dock 에 pallet 을 내려놓을 때까지 대기 (unloading_done 이벤트)
           → 트럭이 도착하기도 전에 forklift 가 움직이는 것을 방지
        ── Store 단계 ──
        1. rack 셀을 먼저 확보 (forklift 없이 대기)
           → rack 이 가득 차도 forklift 를 묶지 않으므로 반출 작업이 계속 진행됨
        2. 셀 확보 후 forklift 요청 (낮은 우선순위 STORE=1)
           → 반출 대기가 없을 때만 적재 진행
        3. forklift: parking → dock → rack 으로 pallet 운반 → 즉시 해제
        ── Delay 단계 ──
        4. rack 내 대기 — forklift 점유 없음
        ── Retrieve + CNC 단계 (Phase 5) ──
        5. CNC seize 먼저 (forklift 가 빈 CNC 없이 묶이는 것을 방지)
        6. forklift 요청 (높은 우선순위 RETRIEVE=0)
        7. forklift: parking → rack → CNC (pallet 동반)
        8. CNC 도착 → CNC busy + forklift 단독 복귀 (CNC → parking)
        9. CNC processing (1 분) — forklift 복귀와 병행
        10. CNC release → Sink
        """
        env = self.env
        sig = self.sig

        # [0] 트럭 하역 완료까지 대기
        if unloading_done is not None:
            yield unloading_done

        # ── Store 단계 ─────────────────────────────────────────────────────
        # [1] rack 셀 확보 — forklift 없이 대기 (deadlock 방지 핵심)
        cell: tuple = yield self.rack.request()
        rack_idx, bay, shelf = cell
        pallet.set_storing(env.now, cell)
        self.rack.mark_occupied(cell)
        sig.pallet_storing.emit(pallet.id, rack_idx, bay, shelf, env.now)

        # [2] 셀 확보 후에만 forklift 요청 (STORE 낮은 우선순위)
        fid: int = yield self.forklifts.request(priority=ForkliftPool.PRIORITY_STORE)

        # [3] parking → dock → rack
        sig.forklift_to_dock.emit(fid, env.now)
        yield env.timeout(config.FORKLIFT_PARKING_TO_DOCK_TIME)

        sig.forklift_to_cell.emit(fid, rack_idx, bay, shelf, env.now)
        yield env.timeout(config.FORKLIFT_DOCK_TO_RACK_TIME)

        pallet.set_in_storage()
        sig.pallet_stored.emit(pallet.id, env.now)
        sig.rack_updated.emit(self.rack.n_occupied, self.rack.total_cells, env.now)

        # 적재 완료 → forklift 즉시 해제 (delay 동안 묶지 않음)
        sig.forklift_to_parking.emit(fid, env.now)
        self.forklifts.release(fid)

        # ── Delay 단계 ─────────────────────────────────────────────────────
        wait_min = self._triangular(
            config.DELAY_MIN, config.DELAY_MODE, config.DELAY_MAX
        )
        yield env.timeout(wait_min)

        # ── Retrieve + CNC 단계 (Phase 5) ─────────────────────────────────
        # [5] CNC seize 먼저 — forklift 가 빈 CNC 없이 출발해 묶이는 것을 방지
        cnc_id: int = yield self.cnc_pool.request()
        pallet.cnc_id = cnc_id

        # [6] forklift 요청 (RETRIEVE 높은 우선순위)
        fid = yield self.forklifts.request(priority=ForkliftPool.PRIORITY_RETRIEVE)

        # [7a] parking → rack
        sig.forklift_to_cell.emit(fid, rack_idx, bay, shelf, env.now)
        yield env.timeout(config.FORKLIFT_PARKING_TO_RACK_TIME)

        pallet.set_retrieving(env.now)
        sig.pallet_retrieving.emit(pallet.id, env.now)
        yield self.rack.release(cell)
        sig.rack_updated.emit(self.rack.n_occupied, self.rack.total_cells, env.now)

        # [7b] rack → CNC (forklift + pallet 동반)
        sig.forklift_to_cnc.emit(fid, cnc_id, pallet.id, env.now)
        yield env.timeout(config.FORKLIFT_RACK_TO_CNC_TIME)

        # [8] CNC busy 시작 + forklift 단독 복귀
        cnc = self.cnc_pool.machines[cnc_id]
        cnc.set_busy(pallet.id)
        pallet.set_processing(env.now)
        sig.cnc_busy.emit(cnc_id, pallet.id, env.now)
        sig.forklift_from_cnc.emit(fid, cnc_id, env.now)

        # forklift 복귀를 별도 프로세스로 spawn — processing 과 병행
        env.process(self._forklift_return_from_cnc(fid))

        # [9] CNC processing
        yield env.timeout(config.CNC_PROCESSING_TIME)

        # [10] CNC release + Sink
        cnc.set_idle()
        self._total_processed += 1
        sig.cnc_idle.emit(cnc_id, pallet.id, env.now)
        sig.cnc_stats.emit(self._total_processed, env.now)
        yield self.cnc_pool.release(cnc_id)

        pallet.set_done(env.now)
        self._total_done += 1
        self._active.pop(pallet.id, None)

        sig.pallet_done.emit(pallet.id, env.now)
        sig.stats_updated.emit(self._pallet_counter, self._total_done, env.now)

    def _forklift_return_from_cnc(self, fid: int):
        """CNC → parking 단독 복귀 후 forklift 해제. processing 과 병행 실행."""
        yield self.env.timeout(config.FORKLIFT_CNC_TO_PARKING_TIME)
        self.forklifts.release(fid)

    # ── 시계 틱 프로세스 ───────────────────────────────────────────────────

    def clock_process(self):
        while True:
            yield self.env.timeout(1.0)
            self.sig.tick.emit(self.env.now)


# ─────────────────────────────────────────────────────────────────────────────
# 5. QThread 래퍼
# ─────────────────────────────────────────────────────────────────────────────

class SimulationThread(QThread):
    """SimPy 환경을 별도 스레드에서 단계별로 실행. 실시간 배율 제어 가능."""

    def __init__(self, speed_factor: float = None, parent=None):
        super().__init__(parent)
        self.speed_factor: float = speed_factor or config.DEFAULT_SPEED_FACTOR
        self._running: bool = False
        self.signals = SimSignals()

    @pyqtSlot(float)
    def set_speed(self, factor: float) -> None:
        self.speed_factor = max(1.0, factor)

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        env = simpy.Environment()
        sim = JobShopSimulation(env, self.signals)

        env.process(sim.truck_source_process())
        env.process(sim.clock_process())

        self._running = True

        while self._running:
            next_time = env.peek()
            if next_time == float("inf"):
                break

            delta_sim_min = max(0.0, next_time - env.now)
            real_wait_ms  = delta_sim_min * 60_000.0 / self.speed_factor
            real_wait_ms  = max(0, min(int(real_wait_ms), 5_000))

            if real_wait_ms > 0:
                self.msleep(real_wait_ms)

            if not self._running:
                break

            env.step()

        self.signals.finished.emit()
