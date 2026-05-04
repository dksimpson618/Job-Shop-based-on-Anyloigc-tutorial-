# Job Shop Simulation (SimPy + PyQt6)

> **본 모델은 [AnyLogic Job Shop Tutorial](https://anylogic.help/tutorials/job-shop/)을 참고하여 만들어졌습니다.**
> AnyLogic 의 Process Modeling Library 기반 튜토리얼을 Python 의 **SimPy**(이산 사건 시뮬레이션 엔진)와 **PyQt6**(2D 시각화)로 재구현한 학습용 프로젝트입니다.

AnyLogic 튜토리얼은 5개의 Phase 로 구성되어 있으며, 본 프로젝트는 그 중 **3D 애니메이션을 다루는 Phase 3 을 제외한 Phase 1, 2, 4, 5** 를 단계적으로 구현합니다.

| AnyLogic Phase | 본 프로젝트 구현 | 핵심 추가 요소 |
|---|---|---|
| Phase 1 — Creating a simple model | 구현 | Pallet 도착 → Rack 적재 → 대기 → 반출 → Sink |
| Phase 2 — Adding resources | 구현 | Forklift 5 대 (`ResourcePool`) — 모든 이동을 지게차가 수행 |
| Phase 3 — Creating 3D animation | **건너뜀** | (3D 가 목적이라 2D 구현에는 불필요) |
| Phase 4 — Modeling pallet delivery by trucks | 구현 | Truck 1 대당 52 개 Pallet 을 60 분 간격으로 배달 |
| Phase 5 — Modeling CNC machines | 구현 | CNC 기계 2 대 (`Static ResourcePool`) — Pallet 가공 1 분 |

> 3D animation 만 다루는 Phase 3 은 PyQt 2D 씬에서는 의미가 없어 의도적으로 생략했습니다.

---

## 데모

화면 좌측에 공장 레이아웃이, 우측에 컨트롤 패널과 통계가 표시됩니다.

- **exitNode** (좌측 상단) — 트럭 진입/진출 지점
- **receivingDock** (좌측) — 트럭이 Pallet 을 하역하는 공간
- **Rack 1 / Rack 2** (중앙) — 2 bay × 13 shelf × 2 rack = **52 셀** 의 Pallet Rack
- **forkliftParking** (우측 중앙) — 지게차 5 대의 홈 위치
- **CNC 1 / CNC 2** (우측 끝) — Pallet 을 가공하는 CNC 기계
- **컨트롤 패널** — 시작/정지 버튼, 시뮬레이션 속도(10×–1200×) 슬라이더+숫자 입력, 통계, 범례

---

## 시뮬레이션 흐름 (Phase 5 기준 최종)

```mermaid
flowchart LR
    truckSrc["truck_source<br/>60분 간격"]
    truck["Truck<br/>(exitNode→dock)"]
    inject["Pallet 52개 하역"]
    truckBack["Truck<br/>(dock→exitNode)"]

    storeFork["Forklift seize<br/>(STORE pri=1)"]
    cellReq["Rack 셀 확보"]
    storeMove["parking→dock→rack<br/>(forklift+pallet)"]
    rackDelay["rack 대기<br/>triangular(15,20,30) min"]

    cncSeize["CNC seize<br/>(2대 중 1)"]
    retrFork["Forklift seize<br/>(RETRIEVE pri=0)"]
    retrMove["parking→rack→CNC<br/>(forklift+pallet)"]
    proc["CNC processing<br/>1 min"]
    forkBack["Forklift CNC→parking<br/>(processing 과 병행)"]
    cncRel["CNC release"]
    sink["Sink"]

    truckSrc --> truck --> inject --> truckBack
    inject --> cellReq --> storeFork --> storeMove --> rackDelay
    rackDelay --> cncSeize --> retrFork --> retrMove --> proc --> cncRel --> sink
    retrMove --> forkBack
```

---

## 설치 및 실행

### 1. 의존성 설치

```bash
pip install -r requirements.txt
```

`requirements.txt`:
- `simpy` — 이산 사건 시뮬레이션 엔진
- `PyQt6` — GUI 프레임워크

### 2. 실행

```bash
python main.py
```

GUI 창이 열리면 우측의 **▶ Start** 버튼을 눌러 시뮬레이션을 시작합니다.

---

## 프로젝트 구조

```
JobShop/
├── main.py                  # PyQt 진입점, QMainWindow + ControlPanel
├── config.py                # 모든 시뮬레이션/레이아웃 상수
├── requirements.txt
├── simulation/
│   ├── __init__.py
│   ├── entities.py          # 데이터 클래스: Pallet, Truck, CNCMachine + State enum
│   └── engine.py            # SimPy 로직 + QThread + Qt 시그널
└── visualization/
    ├── __init__.py
    ├── scene.py             # QGraphicsScene (레이아웃, 시그널→애니메이션 슬롯)
    └── items.py             # PalletItem, ForkliftItem, TruckItem, CNCMachineItem 등
```

---

## 아키텍처

### SimPy ↔ PyQt 연동

SimPy 시뮬레이션은 별도의 `QThread` 에서 실행되고, 모든 UI 업데이트는 **Qt Signal/Slot** 으로 메인 스레드에 전달됩니다 (스레드 안전).

```
┌──────────────────────────────────────────┐
│ SimulationThread (QThread)               │
│   simpy.Environment.step()               │
│   ├─ truck_source_process                │
│   ├─ truck_lifecycle  (× 트럭 수)        │
│   └─ pallet_lifecycle (× 팔렛 수)        │
│      emit signals: pallet_*, forklift_*, │
│                    truck_*, cnc_*        │
└──────────────────────────────────────────┘
                    │ pyqtSignal
                    ▼
┌──────────────────────────────────────────┐
│ MainWindow / JobShopScene (메인 스레드)  │
│   slots: PalletItem.animate_to(...)      │
│          ForkliftItem.animate_to(...)    │
│          TruckItem.animate_to(...)       │
│          CNCMachineItem.set_busy(...)    │
└──────────────────────────────────────────┘
```

### 자원 관리 클래스

| 클래스 | 기반 | 역할 |
|---|---|---|
| `RackManager` | `heapq` + `simpy.Event` | **first-available** 셀 배정 (가장 낮은 인덱스 우선) |
| `ForkliftPool` | `heapq` 커스텀 우선순위 큐 | RETRIEVE(0) > STORE(1) 우선순위로 지게차 배정 |
| `CNCPool` | `simpy.Store(2)` | CNC 2 대 FIFO 배정 (AnyLogic Static ResourcePool 대응) |

---

## Phase 별 구현 요약

각 Phase 의 상세 계획은 `~/.cursor/plans/` 의 plan 파일에 기록되어 있습니다.

### Phase 1 — Simple model (`jobshop_phase_1.plan.md`)

- `INTERARRIVAL_TIME = 5` 분 간격으로 Pallet 직접 생성 (Phase 4 에서 비활성화)
- Pallet 이 노드 사이를 직접 이동 (지게차 없음)
- Rack: 2 bay × 13 shelf × 2 rack = 52 셀, **first-available** 배정

### Phase 2 — Adding resources (`jobshop_phase_2_forklifts.plan.md`)

- **`ForkliftPool`** — 지게차 5 대를 자원으로 추가
- Pallet 의 모든 이동은 지게차가 운반:
  - Store: parking → dock → rack
  - Retrieve: parking → rack → parking (Phase 5 에서 변경)
- 시그널: `forklift_to_dock`, `forklift_to_cell`, `forklift_to_parking`
- **우선순위**: RETRIEVE(0) > STORE(1) — rack 이 가득 차도 반출이 먼저 처리되어 deadlock 방지
- **Deadlock 방지**: rack 셀을 먼저 확보한 후 지게차를 요청 (셀이 없을 때 지게차가 묶이지 않음)

### Phase 4 — Truck delivery (`phase_4_truck_delivery.plan.md`)

- **`Truck`** 데이터클래스 + `truck_source_process` 추가
- 60 분 간격으로 트럭 1 대 도착 → 52 개 Pallet 하역 → 즉시 exitNode 로 복귀
- Pallet 은 트럭 하역 완료 (`unloading_done` 이벤트) 후에만 forklift 작업 시작
- 시그널: `truck_arrived`, `truck_at_dock`, `truck_unloaded`, `truck_done`
- `INTERARRIVAL_TIME` (Phase 1 의 5 분 간격) 비활성화

### Phase 5 — CNC machines (`phase_5_cnc_machines.plan.md`)

- **`CNCMachine`** + **`CNCPool`** (Static, 2 대) 추가
- Pallet 의 Retrieve 단계 destination 변경: `forkliftParking` → **CNC machine**
- 흐름: `seize CNC` → forklift 가 rack→CNC 운반 → 1 분 processing → release CNC → Sink
- forklift 단독 복귀 (CNC→parking) 와 processing 은 **병행 실행** (별도 SimPy process)
- 시그널: `forklift_to_cnc`, `forklift_from_cnc`, `cnc_busy`, `cnc_idle`, `cnc_stats`

---

## 주요 설계 결정

### 1. 우선순위 기반 Forklift 풀

`heapq` 기반 커스텀 우선순위 큐로 `simpy.PriorityResource` 의 ID 반환 문제(2-step yield)를 회피하면서 RETRIEVE > STORE 우선순위를 보장합니다.

```python
class ForkliftPool:
    PRIORITY_RETRIEVE = 0
    PRIORITY_STORE    = 1

    def request(self, priority=1) -> simpy.events.Event:
        event = self.env.event()
        if self._available:
            event.succeed(self._available.pop(0))
        else:
            self._seq += 1
            heapq.heappush(self._waiters, (priority, self._seq, event))
        return event

    def release(self, fid: int) -> None:
        if self._waiters:
            _, _, event = heapq.heappop(self._waiters)
            event.succeed(fid)   # 가장 높은 우선순위 대기자에게 즉시 전달
        else:
            self._available.append(fid)
```

### 2. Rack 셀을 먼저, Forklift 를 나중에

```
yield rack.request()           # 셀 확보 (forklift 점유 없이 대기 가능)
fid = yield forklifts.request(STORE)  # 셀 확보 후에만 forklift 요청
```

이 순서가 핵심: rack 이 가득 찼을 때 Pallet 만 dock 에서 대기하고 forklift 는 자유로워 retrieval 이 계속 진행됩니다 → deadlock 없음.

### 3. CNC seize 를 forklift seize 보다 먼저

Phase 5 에서도 동일한 원칙: 빈 CNC 가 없는 상태로 forklift 를 점유하면 rack 으로 가서 묶일 위험이 있으므로 CNC 부터 확보한 뒤 forklift 를 요청합니다.

### 4. Forklift 복귀와 CNC processing 의 병행

Pallet 이 CNC 에 도착한 후 forklift 는 **즉시** parking 으로 출발해야 하지만, processing 은 1 분간 진행됩니다. 별도의 SimPy process 를 spawn 하여 두 작업이 병행 실행되도록 했습니다.

```python
env.process(self._forklift_return_from_cnc(fid))   # 복귀 spawn
yield env.timeout(config.CNC_PROCESSING_TIME)      # processing 진행
```

### 5. 시각화는 시뮬레이션과 분리

- SimPy 의 시뮬레이션 시간(분) 과 Qt 의 애니메이션 시간(ms) 은 독립
- 시뮬레이션은 정확한 SimPy 시간으로 진행, 시각화는 고정된 `ANIM_*_MS` 로 부드럽게 표현
- 사용자는 우측 패널에서 **10× ~ 1200×** 의 실시간 배율을 슬라이더 또는 숫자 입력으로 조절

---

## 참고 자료

- **AnyLogic Job Shop Tutorial** (본 모델의 원본):
  - [Phase 1 — Creating a simple model](https://anylogic.help/tutorials/job-shop/1-simple-model.html)
  - [Phase 2 — Adding resources](https://anylogic.help/tutorials/job-shop/2-resources.html)
  - [Phase 3 — Creating 3D animation](https://anylogic.help/tutorials/job-shop/3-3d-animation.html) (구현 생략)
  - [Phase 4 — Modeling pallet delivery by trucks](https://anylogic.help/tutorials/job-shop/4-trucks.html)
  - [Phase 5 — Modeling CNC machines](https://anylogic.help/tutorials/job-shop/5-cnc-machines.html)
- **SimPy 공식 문서**: https://simpy.readthedocs.io/
- **PyQt6 공식 문서**: https://www.riverbankcomputing.com/static/Docs/PyQt6/

---

## 라이선스

학습 목적으로 만들어진 코드입니다. AnyLogic Job Shop Tutorial 의 모델 구조를 참고했지만, AnyLogic 자체의 코드나 자원은 사용하지 않았습니다.
