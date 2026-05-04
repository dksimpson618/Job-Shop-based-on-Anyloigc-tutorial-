# config.py — JobShop Phase 5 시뮬레이션 전역 상수

# ── 씬 크기 (픽셀) ────────────────────────────────────────────────────────────
SCENE_W: int = 1020   # Phase 5: CNC 공간 확보 (900 → 1020)
SCENE_H: int = 430

# ── 노드 영역 (x, y, w, h) ───────────────────────────────────────────────────
DOCK_RECT    = (30,  175, 130, 80)   # receivingDock  center_y=215
PARKING_RECT = (760, 175, 100, 80)   # forkliftParking — 폭 축소(130→100)로 CNC 공간 확보

# exitNode — dock 바로 위 (트럭 진입/진출 지점)
EXIT_NODE_RECT = (30, 50, 90, 35)    # (x, y, w, h)

# ── Phase 5 — CNC 노드 영역 ───────────────────────────────────────────────────
CNC1_RECT = (890, 90,  90, 60)       # 우측 상단
CNC2_RECT = (890, 280, 90, 60)       # 우측 하단

# ── Rack 배치 ─────────────────────────────────────────────────────────────────
#   가로 2bay × 세로 13row → 세로로 긴 형태
RACK_ORIGIN_X: float = 330
RACK_ORIGIN_Y: float = 85

RACK_BAYS:    int = 2    # bay 수 (per rack) — 가로 열 수
RACK_SHELVES: int = 13   # shelf 수 (per rack) — 세로 행 수
CELL_W:       int = 50   # 셀 픽셀 폭
CELL_H:       int = 20   # 셀 픽셀 높이
AISLE_W:      int = 40   # Rack 0 / Rack 1 사이 통로 폭

# ── PalletItem 크기 ───────────────────────────────────────────────────────────
PALLET_ITEM_W: int = 36
PALLET_ITEM_H: int = 12

# ── ForkliftItem 크기 ─────────────────────────────────────────────────────────
FORKLIFT_ITEM_W: int = 26
FORKLIFT_ITEM_H: int = 16

# ── TruckItem 크기 ────────────────────────────────────────────────────────────
TRUCK_ITEM_W: int = 50
TRUCK_ITEM_H: int = 22

# ── CNCMachineItem 크기 ───────────────────────────────────────────────────────
CNC_ITEM_W: int = 70
CNC_ITEM_H: int = 50

# ── 애니메이션 ────────────────────────────────────────────────────────────────
ANIM_MOVE_MS:         int = 700   # 팔레트 이동 애니메이션 (ms)
ANIM_FORKLIFT_MS:     int = 600   # 지게차 이동 애니메이션 (ms)
ANIM_TRUCK_MS:        int = 800   # 트럭 이동 애니메이션 (ms)
ANIM_CNC_FORKLIFT_MS: int = 700   # rack ↔ CNC 이동 애니메이션 (ms)

# ── SimPy 파라미터 ────────────────────────────────────────────────────────────
# Phase 4: 팔레트는 트럭이 주입하므로 INTERARRIVAL_TIME 은 비활성화
# INTERARRIVAL_TIME: float = 5.0

DELAY_MIN:  float = 15.0            # rawMaterialInStorage triangular 분포 (분)
DELAY_MODE: float = 20.0
DELAY_MAX:  float = 30.0

# ── Phase 2 — 지게차 ──────────────────────────────────────────────────────────
FORKLIFT_CAPACITY: int = 5

FORKLIFT_PARKING_TO_DOCK_TIME: float = 1.5   # 분: parking → dock
FORKLIFT_DOCK_TO_RACK_TIME:    float = 2.0   # 분: dock → rack cell  (pallet 동반)
FORKLIFT_PARKING_TO_RACK_TIME: float = 2.0   # 분: parking → rack cell  [retrieve]
FORKLIFT_RACK_TO_PARKING_TIME: float = 2.0   # 분: rack cell → parking  (pallet 동반)

MOVE_TO_RACK_TIME:    float = FORKLIFT_DOCK_TO_RACK_TIME
MOVE_TO_PARKING_TIME: float = FORKLIFT_RACK_TO_PARKING_TIME

# ── Phase 4 — 트럭 ───────────────────────────────────────────────────────────
TRUCK_INTERARRIVAL_TIME:  float = 60.0   # 분: 트럭 도착 간격
N_PALLETS_PER_TRUCK:      int   = 52     # 트럭 1대당 팔레트 수 (rack 총 셀 수)
TRUCK_ENTRY_TO_DOCK_TIME: float = 2.0    # 분: exitNode → dock
TRUCK_DOCK_TO_EXIT_TIME:  float = 2.0    # 분: dock → exitNode

# ── Phase 5 — CNC 기계 ───────────────────────────────────────────────────────
CNC_CAPACITY:                 int   = 2     # CNC 기계 수
CNC_PROCESSING_TIME:          float = 1.0   # 분: CNC 처리 시간 (AnyLogic 기본값)
FORKLIFT_RACK_TO_CNC_TIME:    float = 1.5   # 분: rack → CNC (pallet 동반)
FORKLIFT_CNC_TO_PARKING_TIME: float = 1.5   # 분: CNC → parking (단독 복귀)

# ── 시뮬레이션 속도 기본값 ────────────────────────────────────────────────────
DEFAULT_SPEED_FACTOR: float = 300.0  # 300x → SimPy 5분 ≈ 1초 실시간
