"""图形界面（Qt 版）：Material 3 风格，窗口自上而下六个横向区域。

六区域：标识区 / 目录行 / 选项行 / 表格 / 提示条 / 底栏。
逻辑层（scanner/executor/...）不变，这里只负责“长什么样”与“怎么交互”。
"""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPropertyAnimation, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from . import __version__, qtheme
from .executor import execute_plan, human_size
from .naming import UNKNOWN_ALBUM
from .scanner import (
    BATCH_DEFAULT,
    BATCH_MAX,
    CONFLICT_LABELS,
    CONFLICT_SKIP,
    STATUS_CONFLICT,
    STATUS_MOVE,
    STATUS_SKIP,
    STRUCTURE_ALBUM,
    STRUCTURE_LABELS,
    UNKNOWN_FOLDER,
    UNKNOWN_SKIP,
    count_audio,
    count_subfolders,
    make_items,
    parse_batch_limit,
    refresh_plan,
    scan_folder,
    summarize,
)

APP_TITLE = "专辑整理器"
CHECKED, UNCHECKED = "☑", "☐"

CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "SongAlbumSorter"
CONFIG_FILE = CONFIG_DIR / "config.json"

BANNER_SECONDS = 6


class TrackTableModel(QAbstractTableModel):
    """六列表格：移动 / 文件名 / 歌手 / 专辑 / 目标文件夹 / 说明。

    用 Model/View 懒加载：data() 只对可见单元格被调用，千行数据也不冻结。
    """

    HEADERS = ("移动", "文件名", "歌手", "专辑", "目标文件夹", "说明")
    COL_SELECT, COL_NAME, COL_ARTIST, COL_ALBUM, COL_TARGET, COL_NOTE = range(6)

    albumEdited = Signal(int)  # 行号：双击改了专辑名后通知主窗口重算目标

    def __init__(self) -> None:
        super().__init__()
        self._items: list = []
        self.current_root: Path | None = None

    def set_items(self, items: list, root: Path | None) -> None:
        self.beginResetModel()
        self._items = items
        self.current_root = root
        self.endResetModel()

    def items(self) -> list:
        return self._items

    # ---------- Model 接口 ----------

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._items)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.HEADERS[section]
        return None

    def flags(self, index: QModelIndex):
        if not index.isValid():
            return Qt.NoItemFlags
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if index.column() == self.COL_SELECT:
            flags |= Qt.ItemIsUserCheckable
        if index.column() == self.COL_ALBUM:
            flags |= Qt.ItemIsEditable
        return flags

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        item = self._items[index.row()]
        col = index.column()
        if role == Qt.DisplayRole:
            return self._display(item, col)
        if role == Qt.CheckStateRole and col == self.COL_SELECT:
            return Qt.Checked if item.enabled else Qt.Unchecked
        if role == Qt.TextAlignmentRole and col == self.COL_SELECT:
            return int(Qt.AlignCenter)
        if role == Qt.UserRole:
            return item
        return None

    def setData(self, index: QModelIndex, value, role=Qt.EditRole) -> bool:
        if role == Qt.CheckStateRole and index.column() == self.COL_SELECT:
            item = self._items[index.row()]
            item.enabled = value == Qt.Checked
            self.dataChanged.emit(index, index, [role])
            return True
        if role == Qt.EditRole and index.column() == self.COL_ALBUM:
            item = self._items[index.row()]
            item.album = (value or "").strip() or UNKNOWN_ALBUM
            item.enabled = True
            self.dataChanged.emit(index, index)
            self.albumEdited.emit(index.row())
            return True
        return False

    def _display(self, item, col: int) -> str:
        if col == self.COL_SELECT:
            return CHECKED if item.enabled else UNCHECKED
        if col == self.COL_NAME:
            return item.name
        if col == self.COL_ARTIST:
            return item.artist
        if col == self.COL_ALBUM:
            return "" if item.album == UNKNOWN_ALBUM else item.album
        if col == self.COL_TARGET:
            if item.target_dir is None or self.current_root is None:
                return ""
            try:
                return str(item.target_dir.relative_to(self.current_root)) or "."
            except ValueError:
                return str(item.target_dir)
        if col == self.COL_NOTE:
            return item.note
        return ""


class MainWindow(QMainWindow):
    def __init__(self, initial_folder: str | None = None):
        super().__init__()
        self.config = self._load_config()
        self.theme_name = (
            self.config.get("theme")
            if self.config.get("theme") in qtheme.THEME_CHOICES
            else qtheme.THEME_LIGHT
        )
        self.items: list = []
        self.current_root: Path | None = None
        self.root_total: int | None = None
        self._empty_batches = 0
        self._auto_scan = False
        self.busy = False
        self._banner_timer: QTimer | None = None
        self._records = None

        self.setWindowTitle(f"{APP_TITLE} {__version__}")
        self.resize(1180, 680)
        self.setMinimumSize(1000, 560)

        self._build_ui()
        self._apply_config()
        self.apply_theme(self.theme_name)

        start = initial_folder or self.config.get("folder") or ""
        if start and Path(start).is_dir():
            self.folder_edit.setText(str(Path(start)))
            QTimer.singleShot(120, self.scan)

    # ---------- 六区域骨架 ----------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(0)

        root.addLayout(self._build_header())
        root.addWidget(self._hairline())
        root.addLayout(self._build_toolbar())
        root.addLayout(self._build_options())
        root.addWidget(self._build_table(), stretch=1)

        self.banner = QLabel()
        self.banner.setObjectName("banner")
        self.banner.setWordWrap(True)
        self.banner.hide()
        root.addWidget(self.banner)

        root.addLayout(self._build_footer())

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        title = QLabel(APP_TITLE)
        title.setObjectName("headerTitle")
        row.addWidget(title)
        version = QLabel(f"v{__version__}")
        version.setObjectName("headerVersion")
        row.addWidget(version, alignment=Qt.AlignBottom)
        row.addStretch(1)
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("ghostButton")
        self.theme_btn.clicked.connect(self.toggle_theme)
        row.addWidget(self.theme_btn)
        return row

    def _hairline(self) -> QFrame:
        line = QFrame()
        line.setObjectName("hairline")
        line.setFixedHeight(1)
        return line

    def _build_toolbar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("音乐文件夹"))
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("选择一个装着散装歌曲的文件夹")
        self.folder_edit.returnPressed.connect(self.scan)
        row.addWidget(self.folder_edit, stretch=1)
        self.pick_btn = QPushButton("选择…")
        self.pick_btn.clicked.connect(self.pick_folder)
        row.addWidget(self.pick_btn)
        self.scan_btn = QPushButton("扫描")
        self.scan_btn.clicked.connect(self.scan)
        row.addWidget(self.scan_btn)
        return row

    def _build_options(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("目录结构"))
        self.structure_box = QComboBox()
        self.structure_box.addItems(list(STRUCTURE_LABELS.values()))
        self.structure_box.currentIndexChanged.connect(lambda _i: self.refresh())
        row.addWidget(self.structure_box)
        row.addSpacing(12)

        row.addWidget(QLabel("同名冲突"))
        self.conflict_box = QComboBox()
        self.conflict_box.addItems(list(CONFLICT_LABELS.values()))
        self.conflict_box.currentIndexChanged.connect(lambda _i: self.refresh())
        row.addWidget(self.conflict_box)
        row.addSpacing(12)

        row.addWidget(QLabel("无专辑标签"))
        self.unknown_box = QComboBox()
        self.unknown_box.addItems(["放进「未知专辑」", "保持原地"])
        self.unknown_box.currentIndexChanged.connect(lambda _i: self.refresh())
        row.addWidget(self.unknown_box)
        row.addSpacing(12)

        self.lyrics_check = QCheckBox("移动歌词")
        self.lyrics_check.setChecked(True)
        self.lyrics_check.toggled.connect(lambda _c: self.refresh())
        row.addWidget(self.lyrics_check)
        row.addStretch(1)

        row.addWidget(QLabel("每批"))
        self.batch_edit = QLineEdit(str(BATCH_DEFAULT))
        self.batch_edit.setFixedWidth(56)
        self.batch_edit.setAlignment(Qt.AlignCenter)
        self.batch_edit.returnPressed.connect(self._on_batch_commit)
        self.batch_edit.editingFinished.connect(self._on_batch_commit)
        row.addWidget(self.batch_edit)
        row.addWidget(QLabel("首"))
        return row

    def _build_table(self) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        self.model = TrackTableModel()
        self.model.dataChanged.connect(self._on_model_changed)
        self.model.albumEdited.connect(lambda _row: self.refresh())
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setSortingEnabled(False)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.Interactive)
        widths = {0: 60, 1: 320, 2: 120, 3: 240, 4: 240, 5: 180}
        for col, width in widths.items():
            self.table.setColumnWidth(col, width)
        for col in (1, 3, 4, 5):
            header.setSectionResizeMode(col, QHeaderView.Stretch)
        layout.addWidget(self.table)
        self.empty_label = QLabel("")
        self.empty_label.setObjectName("emptyLabel")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setWordWrap(True)
        self.empty_label.hide()
        layout.addWidget(self.empty_label)
        return box

    def _build_footer(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.summary_label = QLabel("还没有扫描。选择一个装音乐的文件夹，点「扫描」。")
        self.summary_label.setObjectName("footerLabel")
        row.addWidget(self.summary_label, stretch=1)
        self.records_btn = QPushButton("记录…")
        self.records_btn.clicked.connect(self.open_records)
        row.addWidget(self.records_btn)
        self.open_btn = QPushButton("打开")
        self.open_btn.clicked.connect(self.open_folder)
        row.addWidget(self.open_btn)
        self.apply_btn = QPushButton("执行移动")
        self.apply_btn.setObjectName("primaryButton")
        self.apply_btn.clicked.connect(self.apply)
        row.addWidget(self.apply_btn)
        return row

    # ---------- 主题 ----------

    def apply_theme(self, name: str) -> None:
        self.theme_name = name if name in qtheme.THEME_CHOICES else qtheme.THEME_LIGHT
        self.palette = qtheme.palette(self.theme_name)
        QApplication.instance().setStyleSheet(self._qss())
        self._sync_theme_button()

    def toggle_theme(self) -> None:
        target = qtheme.THEME_LIGHT if self.theme_name == qtheme.THEME_DARK else qtheme.THEME_DARK
        self.apply_theme(target)
        self._save_config()
        # 淡入过渡：主题立即生效，窗口透明度做一层轻量动效。
        self.setWindowOpacity(0.4)
        anim = QPropertyAnimation(self, b"windowOpacity")
        anim.setDuration(180)
        anim.setStartValue(0.4)
        anim.setEndValue(1.0)
        anim.start()
        self._theme_anim = anim

    def _sync_theme_button(self) -> None:
        target = "浅色" if self.theme_name == qtheme.THEME_DARK else "深色"
        self.theme_btn.setText(f"切到{target}")

    def _qss(self) -> str:
        p = self.palette
        return f"""
        QWidget {{
            background: {p['surface']};
            color: {p['on_surface']};
            font-family: "{qtheme.FONT_FAMILY}";
            font-size: 13px;
        }}
        QMainWindow, QDialog {{
            background: {p['surface']};
        }}
        QLabel#headerTitle {{
            font-size: 20px;
            font-weight: bold;
            color: {p['on_surface']};
        }}
        QLabel#headerVersion {{
            color: {p['on_surface_variant']};
        }}
        QLabel#footerLabel {{
            color: {p['on_surface_variant']};
        }}
        QLabel#emptyLabel {{
            color: {p['on_surface_variant']};
            background: {p['surface']};
        }}
        QFrame#hairline {{
            background: {p['outline_variant']};
        }}
        QLabel#banner {{
            background: {p['tertiary_container']};
            color: {p['on_tertiary_container']};
            padding: 10px 12px;
            border-radius: 8px;
        }}
        QPushButton {{
            background: {p['surface_container_high']};
            color: {p['on_surface']};
            border: 1px solid {p['outline_variant']};
            border-radius: 8px;
            padding: 7px 14px;
        }}
        QPushButton:hover {{
            background: {p['surface_container_highest']};
        }}
        QPushButton:pressed {{
            background: {p['surface_container']};
        }}
        QPushButton:disabled {{
            color: {p['on_surface_variant']};
            background: {p['surface_container_low']};
        }}
        QPushButton#primaryButton {{
            background: {p['primary']};
            color: {p['on_primary']};
            border: none;
            font-weight: bold;
        }}
        QPushButton#primaryButton:hover {{
            background: {p['primary']};
        }}
        QPushButton#primaryButton:disabled {{
            background: {p['surface_container_high']};
            color: {p['on_surface_variant']};
        }}
        QPushButton#ghostButton {{
            background: transparent;
            border: none;
            color: {p['on_surface_variant']};
        }}
        QPushButton#ghostButton:hover {{
            background: {p['surface_container_high']};
            color: {p['on_surface']};
        }}
        QLineEdit, QComboBox {{
            background: {p['surface']};
            color: {p['on_surface']};
            border: 1px solid {p['outline']};
            border-radius: 8px;
            padding: 6px 8px;
            selection-background-color: {p['primary']};
            selection-color: {p['on_primary']};
        }}
        QLineEdit:focus, QComboBox:focus {{
            border: 2px solid {p['primary']};
        }}
        QComboBox::drop-down {{
            border: none;
        }}
        QCheckBox {{
            color: {p['on_surface']};
            spacing: 6px;
        }}
        QCheckBox::indicator {{
            width: 16px;
            height: 16px;
            border: 2px solid {p['outline']};
            border-radius: 4px;
            background: {p['surface']};
        }}
        QCheckBox::indicator:checked {{
            background: {p['primary']};
            border-color: {p['primary']};
        }}
        QTableView {{
            background: {p['surface']};
            color: {p['on_surface']};
            border: 1px solid {p['outline_variant']};
            border-radius: 8px;
            gridline-color: {p['outline_variant']};
        }}
        QTableView::item {{
            padding: 4px 6px;
            border: none;
        }}
        QTableView::item:selected {{
            background: {p['primary_container']};
            color: {p['on_primary_container']};
        }}
        QHeaderView::section {{
            background: {p['surface_container_high']};
            color: {p['on_surface']};
            padding: 8px;
            border: none;
            border-right: 1px solid {p['outline_variant']};
            border-bottom: 1px solid {p['outline_variant']};
            font-weight: bold;
        }}
        QScrollBar:vertical {{
            background: {p['surface']};
            width: 12px;
        }}
        QScrollBar::handle:vertical {{
            background: {p['outline']};
            border-radius: 6px;
            min-height: 30px;
        }}
        QScrollBar::add-line, QScrollBar::sub-line {{
            height: 0;
        }}
        """

    # ---------- 提示条 / 空状态 ----------

    def show_banner(self, text: str, seconds: int = BANNER_SECONDS) -> None:
        self.banner.setText(text)
        self.banner.show()
        if self._banner_timer is not None:
            self._banner_timer.stop()
        self._banner_timer = QTimer(self)
        self._banner_timer.setSingleShot(True)
        self._banner_timer.timeout.connect(self.clear_banner)
        self._banner_timer.start(seconds * 1000)

    def clear_banner(self) -> None:
        self.banner.hide()
        self.banner.setText("")

    def _show_empty(self, text: str) -> None:
        self.empty_label.setText(text)
        self.empty_label.show()

    def _hide_empty(self) -> None:
        self.empty_label.hide()

    # ---------- 配置 ----------

    def _load_config(self) -> dict:
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _apply_config(self) -> None:
        structure = self.config.get("structure", STRUCTURE_ALBUM)
        if structure in STRUCTURE_LABELS:
            self.structure_box.setCurrentText(STRUCTURE_LABELS[structure])
        conflict = self.config.get("conflict", CONFLICT_SKIP)
        if conflict in CONFLICT_LABELS:
            self.conflict_box.setCurrentText(CONFLICT_LABELS[conflict])
        if self.config.get("unknown") == UNKNOWN_SKIP:
            self.unknown_box.setCurrentText("保持原地")
        self.lyrics_check.setChecked(bool(self.config.get("lyrics", True)))
        self.batch_edit.setText(str(self.config.get("batch_limit", BATCH_DEFAULT)))

    def _save_config(self) -> None:
        payload = {
            "folder": self.folder_edit.text().strip(),
            "structure": self.structure(),
            "conflict": self.conflict(),
            "unknown": self.unknown(),
            "lyrics": self.lyrics_check.isChecked(),
            "theme": self.theme_name,
            "batch_limit": self.batch_limit(),
        }
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    # ---------- 选项取值 ----------

    def structure(self) -> str:
        label = self.structure_box.currentText()
        for key, text in STRUCTURE_LABELS.items():
            if text == label:
                return key
        return STRUCTURE_ALBUM

    def conflict(self) -> str:
        label = self.conflict_box.currentText()
        for key, text in CONFLICT_LABELS.items():
            if text == label:
                return key
        return CONFLICT_SKIP

    def unknown(self) -> str:
        return UNKNOWN_SKIP if self.unknown_box.currentText() == "保持原地" else UNKNOWN_FOLDER

    def batch_limit(self) -> int:
        value, fell_back = parse_batch_limit(self.batch_edit.text())
        if fell_back:
            self.batch_edit.setText(str(value))
            self.show_banner(f"每批数量需要 1–{BATCH_MAX} 的整数，已按 {value} 处理")
        return value

    def _on_batch_commit(self) -> None:
        self.batch_limit()
        self._save_config()

    # ---------- 扫描 ----------

    def pick_folder(self) -> None:
        start = self.folder_edit.text().strip() or None
        chosen = QFileDialog.getExistingDirectory(self, "选择音乐文件夹", start or "")
        if chosen:
            self.folder_edit.setText(chosen)
            self.scan()

    def scan(self) -> None:
        self._empty_batches = 0
        self._scan_current(auto=False)

    def next_batch(self) -> None:
        self._scan_current(auto=True)

    def _scan_current(self, auto: bool) -> None:
        if self.busy:
            return
        folder = self.folder_edit.text().strip()
        if not folder or not Path(folder).is_dir():
            if auto:
                return
            QMessageBox.warning(self, APP_TITLE, "请先选择一个存在的文件夹。")
            return
        root = Path(folder).resolve()
        limit = self.batch_limit()
        self._auto_scan = auto
        self._hide_empty()
        if not auto:
            self.clear_banner()
        self._set_busy(True, f"正在扫描 {root} …")

        def work():
            return root, scan_folder(root, limit=limit), count_audio(root)

        self._run_task(work, self._on_scanned, self._on_error)

    def _on_scanned(self, payload) -> None:
        root, tracks, total = payload
        self.current_root = root
        self.root_total = max(total, len(tracks))
        self.items = make_items(tracks)
        self.refresh()
        self._set_busy(False)
        if not tracks:
            self._explain_empty(root)
        self._save_config()
        if self._auto_scan:
            self._after_batch_scan()

    def _after_batch_scan(self) -> None:
        if any(i.status == STATUS_MOVE for i in self.items):
            self._empty_batches = 0
            return
        self._empty_batches += 1
        if self._empty_batches >= 3:
            self._empty_batches = 0
            self.show_banner("本层没有未分类的音乐了")
            return
        QTimer.singleShot(200, self.next_batch)

    def _explain_empty(self, root: Path) -> None:
        subfolders = count_subfolders(root)
        if subfolders:
            text = (
                f"本层没有未分类的音乐。子文件夹里有 {subfolders} 个文件夹，"
                "按「在文件夹里 = 已分类」跳过了；要整理其中的歌，请先移到这一层再扫描。"
            )
            self.summary_label.setText(f"共 0 首 · 子文件夹 {subfolders} 个已跳过")
        else:
            text = "这个文件夹是空的，没有音频文件。"
            self.summary_label.setText("共 0 首 · 没有音频文件")
        self._show_empty(text)

    def _on_error(self, exc: Exception) -> None:
        self._set_busy(False)
        QMessageBox.critical(self, APP_TITLE, f"出错了：{exc}")

    # ---------- 表格 ----------

    def refresh(self) -> None:
        if self.current_root is None:
            return
        refresh_plan(
            self.items,
            self.current_root,
            structure=self.structure(),
            conflict=self.conflict(),
            unknown=self.unknown(),
        )
        self.model.set_items(self.items, self.current_root)
        if self.items:
            self._hide_empty()
        self._update_footer()

    def _on_model_changed(self, *_args) -> None:
        self._update_footer()

    def _update_footer(self) -> None:
        stats = summarize(self.items)
        missing = sum(1 for i in self.items if i.track.album == UNKNOWN_ALBUM)
        head = f"共 {stats['total']} 首"
        if self.root_total and self.root_total > stats["total"]:
            head = f"本批 {stats['total']} / 根层共 {self.root_total} 首"
        text = (
            f"{head} · 待移动 {stats['selected']} · "
            f"跳过 {stats['skip']} · 目标专辑 {stats['albums']} 个 · 随行歌词 {stats['lyrics']} 个"
        )
        if missing:
            text += f" · {missing} 首缺专辑名"
        self.summary_label.setText(text)

        can_apply = any(i.enabled and i.status == STATUS_MOVE for i in self.items) and not self.busy
        self.apply_btn.setEnabled(can_apply)
        self.records_btn.setEnabled(not self.busy and self.current_root is not None)

    # ---------- 后台任务 ----------

    def _run_task(self, func, on_done, on_error) -> None:
        """在后台线程跑 func，结果回主线程处理。"""
        result_queue: queue.Queue = queue.Queue()

        def work() -> None:
            try:
                result_queue.put((True, func()))
            except Exception as exc:  # noqa: BLE001
                result_queue.put((False, exc))

        threading.Thread(target=work, daemon=True).start()

        timer = QTimer(self)
        timer.setInterval(50)

        def poll() -> None:
            try:
                ok, payload = result_queue.get_nowait()
            except queue.Empty:
                return
            timer.stop()
            if ok:
                on_done(payload)
            else:
                on_error(payload)

        timer.timeout.connect(poll)
        timer.start()

    def _set_busy(self, busy: bool, text: str | None = None) -> None:
        self.busy = busy
        for btn in (self.scan_btn, self.pick_btn, self.apply_btn, self.records_btn):
            btn.setEnabled(not busy)
        if text:
            self.summary_label.setText(text)

    # ---------- 执行 / 打开 ----------

    def apply(self) -> None:
        if self.busy or self.current_root is None:
            return
        active = [i for i in self.items if i.enabled and i.status == STATUS_MOVE]
        if not active:
            QMessageBox.information(self, APP_TITLE, "没有需要移动的文件。")
            return
        albums = len({i.target_dir for i in active})
        lyrics = sum(len(i.companion_targets) for i in active) if self.lyrics_check.isChecked() else 0
        size = 0
        for item in active:
            files = [item.track.path]
            if self.lyrics_check.isChecked():
                files += [companion for companion, _target in item.companion_targets]
            for path in files:
                try:
                    size += path.stat().st_size
                except OSError:
                    continue
        detail = (
            f"这一批的 {len(active)} 首歌曲，约 {human_size(size)}"
            + (f"（含 {lyrics} 个歌词文件）" if lyrics else "")
            + f"，将分到 {albums} 个专辑文件夹。\n"
            + f"同名冲突处理方式：{self.conflict_box.currentText()}。\n\n"
            + "确认执行吗？移动后可在「记录…」里按批次撤销。"
        )
        if QMessageBox.question(self, APP_TITLE, detail, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return

        items = active
        conflict = self.conflict()
        move_lyrics = self.lyrics_check.isChecked()
        self._set_busy(True, "正在移动文件…")
        self._run_task(
            lambda: execute_plan(items, self.current_root, conflict=conflict, move_lyrics=move_lyrics),
            self._on_applied,
            self._on_error,
        )

    def _on_applied(self, result) -> None:
        self._set_busy(False)
        if result.errors:
            QMessageBox.information(
                self,
                APP_TITLE,
                f"已移动 {result.moved_tracks} 首歌曲、{result.moved_files} 个文件。\n\n"
                f"有 {len(result.errors)} 个问题：\n" + "\n".join(result.errors[:8]),
            )
        else:
            self.show_banner(
                f"已移动 {result.moved_tracks} 首，继续下一批…" if result.moved_tracks else "这一批没有可移动的文件。"
            )
        if result.moved_tracks:
            self.next_batch()
        else:
            self._empty_batches = 0

    def open_records(self) -> None:
        if self.current_root is None:
            QMessageBox.information(self, APP_TITLE, "先扫描一个文件夹。")
            return
        if self._records is not None and self._records.isVisible():
            self._records.raise_()
            self._records.activateWindow()
            return
        from .qrecords import RecordsDialog

        self._records = RecordsDialog(self, parent=self)
        self._records.setAttribute(Qt.WA_DeleteOnClose)
        self._records.destroyed.connect(lambda _o: setattr(self, "_records", None))
        self._records.show()

    def open_folder(self) -> None:
        target = self.current_root or (Path(self.folder_edit.text()) if self.folder_edit.text() else None)
        if not target or not Path(target).is_dir():
            return
        try:
            os.startfile(str(target))  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, APP_TITLE, f"打不开文件夹：{exc}")


def run_gui(folder: str | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    win = MainWindow(initial_folder=folder)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run_gui())
