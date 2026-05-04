"""main.py — Job Shop Phase 5 시뮬레이션 진입점

QMainWindow 구성:
  - 좌측: QGraphicsView (시뮬레이션 씬)
  - 우측: 컨트롤 패널 (재생/정지, 속도 슬라이더, 통계)
"""

import sys

from PyQt6.QtCore import Qt, pyqtSlot
from PyQt6.QtGui import QFont, QPainter
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget,
    QHBoxLayout, QVBoxLayout,
    QPushButton, QSlider, QLabel, QProgressBar,
    QFrame, QGraphicsView, QSizePolicy, QSpinBox,
)

from simulation.engine import SimulationThread
from visualization.scene import JobShopScene
import config


# ─────────────────────────────────────────────────────────────────────────────
# 컨트롤 패널
# ─────────────────────────────────────────────────────────────────────────────

class ControlPanel(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(200)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 12, 16)
        layout.setSpacing(12)

        title = QLabel("Job Shop\nPhase 5")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        layout.addWidget(title)

        layout.addWidget(self._separator())

        self.btn_start = QPushButton("▶  Start")
        self.btn_start.setFixedHeight(36)
        self.btn_start.setFont(QFont("Arial", 10, QFont.Weight.Bold))
        self.btn_start.setStyleSheet(
            "QPushButton { background:#4CAF50; color:white; border-radius:6px; }"
            "QPushButton:hover { background:#45A045; }"
            "QPushButton:disabled { background:#999; }"
        )
        layout.addWidget(self.btn_start)

        speed_label = QLabel("Simulation Speed")
        speed_label.setFont(QFont("Arial", 8, QFont.Weight.Bold))
        layout.addWidget(speed_label)

        speed_row = QHBoxLayout()
        speed_row.setSpacing(6)

        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(10, 1200)
        self.speed_slider.setValue(300)
        self.speed_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.speed_slider.setTickInterval(300)
        speed_row.addWidget(self.speed_slider, stretch=3)

        self.speed_spinbox = QSpinBox()
        self.speed_spinbox.setRange(10, 1200)
        self.speed_spinbox.setValue(300)
        self.speed_spinbox.setSuffix(" ×")
        self.speed_spinbox.setFixedWidth(68)
        self.speed_spinbox.setFont(QFont("Arial", 9))
        self.speed_spinbox.setToolTip("직접 숫자를 입력하거나 ▲▼ 버튼으로 조절")
        speed_row.addWidget(self.speed_spinbox, stretch=0)
        layout.addLayout(speed_row)

        self.speed_slider.valueChanged.connect(self._on_slider_changed)
        self.speed_spinbox.valueChanged.connect(self._on_spinbox_changed)

        hint_row = QHBoxLayout()
        for lbl_txt in ["10×", "600×", "1200×"]:
            l = QLabel(lbl_txt)
            l.setFont(QFont("Arial", 7))
            l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint_row.addWidget(l)
        layout.addLayout(hint_row)

        layout.addWidget(self._separator())

        stats_title = QLabel("Statistics")
        stats_title.setFont(QFont("Arial", 9, QFont.Weight.Bold))
        layout.addWidget(stats_title)

        self.lbl_sim_time = self._stat_label("Sim Time", "0.0 min")
        self.lbl_trucks   = self._stat_label("Trucks",   "0")
        self.lbl_arrived  = self._stat_label("Pallets",  "0")
        self.lbl_done     = self._stat_label("Done",     "0")
        self.lbl_cnc      = self._stat_label("CNC Processed", "0")

        for w in [self.lbl_sim_time, self.lbl_trucks, self.lbl_arrived,
                  self.lbl_done, self.lbl_cnc]:
            layout.addWidget(w)

        layout.addWidget(self._separator())

        rack_title = QLabel("Rack Occupancy")
        rack_title.setFont(QFont("Arial", 9, QFont.Weight.Bold))
        layout.addWidget(rack_title)

        self.lbl_rack = QLabel("0 / 52 cells")
        self.lbl_rack.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_rack.setFont(QFont("Arial", 9))
        layout.addWidget(self.lbl_rack)

        self.rack_bar = QProgressBar()
        self.rack_bar.setRange(0, 52)
        self.rack_bar.setValue(0)
        self.rack_bar.setTextVisible(False)
        self.rack_bar.setFixedHeight(14)
        self.rack_bar.setStyleSheet(
            "QProgressBar { border:1px solid #AAA; border-radius:3px; background:#EEE; }"
            "QProgressBar::chunk { background:#8B4513; border-radius:2px; }"
        )
        layout.addWidget(self.rack_bar)

        layout.addStretch()

        layout.addWidget(self._separator())
        layout.addWidget(self._legend())

    def _separator(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color: #CCCCCC;")
        return line

    def _stat_label(self, key: str, value: str) -> QLabel:
        lbl = QLabel(f"{key}:  {value}")
        lbl.setFont(QFont("Arial", 9))
        return lbl

    def _legend(self) -> QWidget:
        w = QWidget()
        vb = QVBoxLayout(w)
        vb.setContentsMargins(0, 0, 0, 0)
        vb.setSpacing(4)

        title = QLabel("Legend")
        title.setFont(QFont("Arial", 8, QFont.Weight.Bold))
        vb.addWidget(title)

        for color, text in [
            ("#D0D0D0", "exitNode"),
            ("#A8D8A8", "receivingDock"),
            ("#2255AA", "Truck"),
            ("#F5C518", "Pallet"),
            ("#EDE8DC", "Empty cell"),
            ("#8B4513", "Occupied cell"),
            ("#A8C8E8", "forkliftParking"),
            ("#FF8C00", "Forklift"),
            ("#B8C8D8", "CNC (idle)"),
            ("#FFA500", "CNC (busy)"),
        ]:
            row = QHBoxLayout()
            swatch = QLabel("  ")
            swatch.setFixedSize(14, 14)
            swatch.setStyleSheet(
                f"background:{color}; border:1px solid #888; border-radius:2px;"
            )
            lbl = QLabel(text)
            lbl.setFont(QFont("Arial", 7))
            row.addWidget(swatch)
            row.addWidget(lbl)
            row.addStretch()
            vb.addLayout(row)

        return w

    def _on_slider_changed(self, value: int) -> None:
        self.speed_spinbox.blockSignals(True)
        self.speed_spinbox.setValue(value)
        self.speed_spinbox.blockSignals(False)

    def _on_spinbox_changed(self, value: int) -> None:
        self.speed_slider.blockSignals(True)
        self.speed_slider.setValue(value)
        self.speed_slider.blockSignals(False)

    def update_time(self, sim_time: float) -> None:
        h = int(sim_time) // 60
        m = int(sim_time) % 60
        self.lbl_sim_time.setText(f"Sim Time:  {h:02d}h {m:02d}m")

    def update_stats(self, arrived: int, done: int) -> None:
        self.lbl_arrived.setText(f"Pallets:  {arrived}")
        self.lbl_done.setText(f"Done:  {done}")

    def update_trucks(self, total_trucks: int) -> None:
        self.lbl_trucks.setText(f"Trucks:  {total_trucks}")

    def update_cnc(self, total_processed: int) -> None:
        self.lbl_cnc.setText(f"CNC Processed:  {total_processed}")

    def update_rack(self, occupied: int, total: int) -> None:
        self.rack_bar.setMaximum(total)
        self.rack_bar.setValue(occupied)
        self.lbl_rack.setText(f"{occupied} / {total} cells")

    def set_running(self, running: bool) -> None:
        if running:
            self.btn_start.setText("⏹  Stop")
            self.btn_start.setStyleSheet(
                "QPushButton { background:#E53935; color:white; border-radius:6px; }"
                "QPushButton:hover { background:#C62828; }"
            )
        else:
            self.btn_start.setText("▶  Start")
            self.btn_start.setStyleSheet(
                "QPushButton { background:#4CAF50; color:white; border-radius:6px; }"
                "QPushButton:hover { background:#45A045; }"
            )


# ─────────────────────────────────────────────────────────────────────────────
# 메인 윈도우
# ─────────────────────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Job Shop Simulation — Phase 5  (SimPy + PyQt6)")
        self.setMinimumSize(config.SCENE_W + 220, config.SCENE_H + 60)

        self.scene = JobShopScene()

        self.view = QGraphicsView(self.scene)
        self.view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.view.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

        self.panel = ControlPanel()

        central = QWidget()
        hbox = QHBoxLayout(central)
        hbox.setContentsMargins(0, 0, 0, 0)
        hbox.setSpacing(0)
        hbox.addWidget(self.view, stretch=1)
        hbox.addWidget(self.panel)
        self.setCentralWidget(central)

        self.sim_thread = SimulationThread(
            speed_factor=float(self.panel.speed_slider.value())
        )
        self.scene.connect_signals(self.sim_thread.signals)
        self._connect_sim_signals()

        self.panel.btn_start.clicked.connect(self._toggle_simulation)
        self.panel.speed_slider.valueChanged.connect(self._on_speed_slider)
        self.panel.speed_spinbox.valueChanged.connect(self._on_speed_slider)

    def _connect_sim_signals(self) -> None:
        self.sim_thread.signals.tick.connect(self._on_tick)
        self.sim_thread.signals.rack_updated.connect(self._on_rack_updated)
        self.sim_thread.signals.stats_updated.connect(self._on_stats_updated)
        self.sim_thread.signals.truck_stats.connect(self._on_truck_stats)
        self.sim_thread.signals.cnc_stats.connect(self._on_cnc_stats)
        self.sim_thread.signals.finished.connect(self._on_sim_finished)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.view.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    @pyqtSlot()
    def _toggle_simulation(self) -> None:
        if self.sim_thread.isRunning():
            self.sim_thread.stop()
            self.sim_thread.wait(500)
            self.panel.set_running(False)
        else:
            self.sim_thread = SimulationThread(
                speed_factor=float(self.panel.speed_slider.value())
            )
            self.scene.connect_signals(self.sim_thread.signals)
            self._connect_sim_signals()
            self.sim_thread.start()
            self.panel.set_running(True)

    @pyqtSlot(int)
    def _on_speed_slider(self, value: int) -> None:
        self.sim_thread.set_speed(float(value))

    @pyqtSlot(float)
    def _on_tick(self, sim_time: float) -> None:
        self.panel.update_time(sim_time)

    @pyqtSlot(int, int, float)
    def _on_rack_updated(self, occupied: int, total: int, sim_time: float) -> None:
        self.panel.update_rack(occupied, total)

    @pyqtSlot(int, int, float)
    def _on_stats_updated(self, arrived: int, done: int, sim_time: float) -> None:
        self.panel.update_stats(arrived, done)

    @pyqtSlot(int, float)
    def _on_truck_stats(self, total_trucks: int, sim_time: float) -> None:
        self.panel.update_trucks(total_trucks)

    @pyqtSlot(int, float)
    def _on_cnc_stats(self, total_processed: int, sim_time: float) -> None:
        self.panel.update_cnc(total_processed)

    @pyqtSlot()
    def _on_sim_finished(self) -> None:
        self.panel.set_running(False)

    def closeEvent(self, event) -> None:
        self.sim_thread.stop()
        self.sim_thread.wait(2000)
        event.accept()


# ─────────────────────────────────────────────────────────────────────────────
# 진입점
# ─────────────────────────────────────────────────────────────────────────────

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
