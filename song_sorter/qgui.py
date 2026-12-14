"""图形界面（Qt 版）：Material 3 应用外壳。

四层结构：顶部应用栏 / 两区内容（设置面板 + 结果纸面）/ 底部应用栏 / 落在纸面内的主操作。
内容区只有两个视觉主体：一张面板承载路径与全部选项，一张纸面承载数据表，纸面
吃掉剩下的全部高度。逻辑层（scanner / executor / records）不变，这里只决定
“长什么样”和“怎么交互”，组件一律来自 ``m3widgets``。
"""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
from pathlib import Path

from PySide6.QtCore import (
    QAbstractTableModel,
    QEasingCurve,
    QModelIndex,
    QPropertyAnimation,
    QTimer,
    Qt,
    Signal,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QProxyStyle,
    QStyle,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QSizePolicy,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from . import __version__, appicon, m3widgets, qtheme
from .executor import execute_plan, human_size
from .naming import UNKNOWN_ALBUM
from .scanner import (
    BATCH_DEFAULT,
    BATCH_MAX,
    CONFLICT_LABELS,
    CONFLICT_SKIP,
    STATUS_MOVE,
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


def system_scheme() -> str | None:
    """系统当前配色；拿不到时返回 None，由调用方回落浅色。"""
    app = QGuiApplication.instance()
    if app is None:
        return None
    scheme = app.styleHints().colorScheme()
    if scheme == Qt.ColorScheme.Dark:
        return qtheme.THEME_DARK
    if scheme == Qt.ColorScheme.Light:
        return qtheme.THEME_LIGHT
    return None


def theme_preference(config: dict) -> str:
    """配置里的主题偏好；缺失或非法值按跟随系统处理。"""
    value = config.get("theme")
    return value if value in qtheme.THEME_PREFERENCES else qtheme.THEME_SYSTEM


def resolve_theme(pref: str, scheme: str | None = None) -> str:
    """把用户偏好解析成实际生效的 light/dark；未知偏好按跟随系统处理。"""
    if pref in qtheme.THEME_CHOICES:
        return pref
    return scheme if scheme in qtheme.THEME_CHOICES else qtheme.THEME_LIGHT


class M3Style(QProxyStyle):
    """桌面 tooltip 节奏：400ms 唤醒（M3 建议 300–500ms），其余交给基类。"""

    def styleHint(self, hint, option=None, widget=None, returnData=None):  # noqa: N802
        if hint == QStyle.SH_ToolTip_WakeUpDelay:
            return 400
        return super().styleHint(hint, option, widget, returnData)


def install_tooltip_style(app: QApplication) -> None:
    base = app.style().objectName()
    app.setStyle(M3Style(base) if base else M3Style())
FAB_MARGIN = 16  # 可见形状到纸面边缘的距离；焦点带与阴影留白另算
# 两区之间的间距：8dp 网格里的 16，与内容区上下外边距同档。
ZONE_GAP = 16
# 帮助菜单里的说明文字：原来占路径卡一行小字，现在只在需要时展开
HELP_TEXT = (
    "本层的歌曲会被移到各自的专辑文件夹；子文件夹当作已分类，不参与。\n"
    "双击「专辑」列可以改专辑名，改完目标文件夹跟着变；留空表示没有专辑名。\n"
    "先预览再执行，移动后可以在「记录」里按批次撤销。"
)


class TrackTableModel(QAbstractTableModel):
    """六列表格：移动 / 文件名 / 歌手 / 专辑 / 目标文件夹 / 说明。

    用 Model/View 懒加载：data() 只对可见单元格被调用，千行数据也不冻结。
    """

    HEADERS = m3widgets.COLUMNS
    COL_SELECT, COL_NAME, COL_ARTIST, COL_ALBUM, COL_TARGET, COL_NOTE = range(6)

    albumEdited = Signal(int)  # 行号：双击改了专辑名后通知主窗口重算目标

    def __init__(self) -> None:
        super().__init__()
        self._items: list = []
        self.current_root: Path | None = None
        # 表头承载控件的列：该列不画列名，列名搬到悬停提示（设计 D7）
        self._header_slots: dict[int, str] = {}

    def set_header_slot(self, column: int, tooltip: str) -> None:
        """声明这一列的表头让给了控件：DisplayRole 空串，列名走 ToolTipRole。"""
        column = int(column)
        if self._header_slots.get(column) == tooltip:
            return
        self._header_slots[column] = str(tooltip)
        self.headerDataChanged.emit(Qt.Horizontal, column, column)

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
        if orientation != Qt.Horizontal:
            return None
        if role == Qt.DisplayRole:
            # 表头承载了控件的列让出列名，否则文字会与控件叠在一起
            return "" if section in self._header_slots else self.HEADERS[section]
        if role == Qt.ToolTipRole:
            return self._header_slots.get(section)
        if role == Qt.TextAlignmentRole:
            if section == self.COL_SELECT:
                return int(Qt.AlignCenter)
            return int(Qt.AlignLeft | Qt.AlignVCenter)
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
        if role == Qt.EditRole and col == self.COL_ALBUM:
            return "" if item.album == UNKNOWN_ALBUM else item.album
        if role == Qt.UserRole:
            return item
        if role == Qt.ToolTipRole:
            if col == self.COL_SELECT:
                return None
            text = self._display(item, col)
            return text or None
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
        # 先把主题落到 qtheme（设计 D4）：后面建的每个自绘控件在构造时就取到它，
        # 不必等 apply_theme 跑完再回头补刷。
        self.theme_pref = self._theme_preference()
        self.theme_name = qtheme.set_current(resolve_theme(self.theme_pref, system_scheme()))
        self.palette = qtheme.current_palette()
        self.items: list = []
        self.current_root: Path | None = None
        self.root_total: int | None = None
        self._empty_batches = 0
        self._auto_scan = False
        self._options_wide: bool | None = None
        self._theme_anim: QPropertyAnimation | None = None
        self.busy = False
        self._records = None
        self.pad = qtheme.DENSITY["pad"]

        self.setWindowTitle(f"{APP_TITLE} {__version__}")
        self.setWindowIcon(appicon.icon())
        self.resize(1180, 820)
        self.setMinimumSize(*qtheme.METRICS["min_window"])

        self._fit_to_screen()
        self._build_shell()
        self._apply_config()
        self.apply_theme(self.theme_name)
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._on_system_scheme_changed)
        self._set_density()
        self._show_empty("还没有结果。选择一个装着散装歌曲的音乐文件夹，然后点「扫描」。")

        start = initial_folder or self.config.get("folder") or ""
        if start and Path(start).is_dir():
            self.folder_edit.setText(str(Path(start)))
            QTimer.singleShot(120, self.scan)

    def _fit_to_screen(self) -> None:
        """默认 1180×820；屏幕放不下就退到可用区域，并居中，别让底部应用栏掉出屏幕。"""
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        min_w, min_h = qtheme.METRICS["min_window"]
        width = min(self.width(), max(min_w, avail.width() - 32))
        height = min(self.height(), max(min_h, avail.height() - 64))
        self.resize(width, height)
        frame = self.frameGeometry()
        frame.moveCenter(avail.center())
        self.move(frame.topLeft())

    # ---------- 外壳骨架 ----------

    def _build_shell(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        self.root = QVBoxLayout(central)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(0)

        self.app_bar = self._build_app_bar()
        self.root.addWidget(self.app_bar)

        self.progress = m3widgets.M3LinearProgress(central)
        self.progress.hide()
        self.root.addWidget(self.progress)

        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.root.addWidget(self.content, 1)

        # 两区：设置面板按内容定高，结果纸面吃掉剩下的全部高度
        self.panel = self._build_settings_panel()
        self.paper = self._build_results_paper()
        self.content_layout.addWidget(self.panel, 0)
        self.content_layout.addWidget(self.paper, 1)
        self.paper.resized.connect(self._place_overlays)

        self.bottom_bar = self._build_bottom_bar()
        self.root.addWidget(self.bottom_bar)

        # 主操作落在纸面内，不再向窗口背景另要一条空白带
        self.fab = m3widgets.M3Fab("执行移动", icon="drive_file_move", parent=self.paper)
        self.fab.clicked.connect(self.apply)

        self.snackbar = m3widgets.M3Snackbar(self.content)

        self.dialogs = m3widgets.M3DialogHost(central)

    def _build_app_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("m3AppBar")
        bar.setFixedHeight(qtheme.METRICS["app_bar"])
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 8, 16, 8)
        row.setSpacing(8)
        self.app_bar_row = row

        self.app_icon = QLabel()
        self.app_icon.setFixedSize(32, 32)
        row.addWidget(self.app_icon)
        self.app_title = QLabel(APP_TITLE)
        self.app_title.setObjectName("titleLarge")
        row.addWidget(self.app_title)
        version = QLabel(f"v{__version__}")
        version.setObjectName("bodySmall")
        row.addWidget(version, 0, Qt.AlignVCenter)
        row.addStretch(1)

        self.theme_btn = m3widgets.M3IconButton("dark_mode", "切换到深色")
        self.theme_btn.clicked.connect(self.toggle_theme)
        row.addWidget(self.theme_btn)

        self.records_btn = m3widgets.M3IconButton("history", "查看移动记录")
        self.records_btn.clicked.connect(self.open_records)
        row.addWidget(self.records_btn)

        self.more_btn = m3widgets.M3IconButton("more_vert", "更多")
        self.more_btn.clicked.connect(self._open_more)
        row.addWidget(self.more_btn)
        return bar

    def _build_settings_panel(self) -> m3widgets.M3Panel:
        """一张面板装全部设置：路径行 / 细分隔线 / 选项行（设计 D5）。"""
        panel = m3widgets.M3Panel()

        row = QHBoxLayout()
        row.setSpacing(qtheme.DENSITY["gap"])
        self.folder_edit = m3widgets.M3TextField("音乐文件夹")
        self.folder_edit.setPlaceholderText("选择一个装着散装歌曲的文件夹")
        self.folder_edit.returnPressed.connect(self.scan)
        row.addWidget(self.folder_edit, 1)
        self.help_btn = m3widgets.M3IconButton("help", "整理规则说明", icon_size=20)
        self.help_btn.clicked.connect(self._open_help)
        row.addWidget(self.help_btn, 0, Qt.AlignVCenter)
        self.pick_btn = m3widgets.M3Button("选择…", "outlined")
        self.pick_btn.clicked.connect(self.pick_folder)
        row.addWidget(self.pick_btn, 0, Qt.AlignVCenter)
        self.scan_btn = m3widgets.M3Button("扫描", "tonal", icon="refresh")
        self.scan_btn.clicked.connect(self.scan)
        row.addWidget(self.scan_btn, 0, Qt.AlignVCenter)
        panel.body.addLayout(row)

        # 路径与选项是两件事，用 1dp 的 outline_variant 划开：8 + 1 + 8
        panel.body.addSpacing(qtheme.GRID[1])
        divider = QFrame()
        divider.setObjectName("m3Divider")
        divider.setFixedHeight(1)
        divider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        panel.body.addWidget(divider)
        panel.body.addSpacing(qtheme.GRID[1])

        self.options_area = QWidget()
        self.options_layout = QVBoxLayout(self.options_area)
        self.options_layout.setContentsMargins(0, 0, 0, 0)
        self.options_layout.setSpacing(0)
        panel.body.addWidget(self.options_area)

        self.structure_block = m3widgets.M3Labeled(
            "目录结构", m3widgets.M3SegmentedButton(list(STRUCTURE_LABELS.values()))
        )
        self.structure_box = self.structure_block.child
        self.structure_box.currentIndexChanged.connect(lambda _i: self.refresh())
        self.structure_box.setMinimumWidth(220)

        self.conflict_box = m3widgets.M3Select("同名冲突", list(CONFLICT_LABELS.values()))
        self.conflict_box.currentIndexChanged.connect(lambda _i: self.refresh())
        self.unknown_box = m3widgets.M3Select("无专辑标签", ["放进「未知专辑」", "保持原地"])
        self.unknown_box.currentIndexChanged.connect(lambda _i: self.refresh())
        self.conflict_box.setMinimumWidth(180)
        self.unknown_box.setMinimumWidth(180)

        self.batch_edit = m3widgets.M3TextField(f"每批（最多 {BATCH_MAX} 首）", str(BATCH_DEFAULT))
        self.batch_edit.setMinimumWidth(150)
        self.batch_edit.returnPressed.connect(self._on_batch_commit)

        self.lyrics_block = m3widgets.M3Labeled("移动歌词", m3widgets.M3Switch(checked=True))
        self.lyrics_switch = self.lyrics_block.child
        self.lyrics_switch.toggled.connect(lambda _c: self.refresh())
        self.lyrics_block.setMinimumWidth(130)
        return panel

    def _build_results_paper(self) -> m3widgets.M3Paper:
        """一张纸面装结果：标题骑在上边描线上，表格铺到纸面底部。

        数量就在标题胶囊里（「结果 · N 首」），所以纸面里不再另开一行表头，
        让表格直接从胶囊带下方开始。
        """
        paper = m3widgets.M3Paper()
        paper.set_label("结果")

        self.model = TrackTableModel()
        self.model.dataChanged.connect(self._on_model_changed)
        self.model.albumEdited.connect(lambda _row: self.refresh())

        self.table = m3widgets.TrackTable(self.palette)
        self.table.setModel(self.model)
        self.table.setMinimumHeight(132)
        # 全选框在表头首列（与行首勾选框同轴），逻辑仍归主窗口
        self.select_all = self.table.select_all_widget()
        self.table.select_all_toggled.connect(self._on_select_all)
        self.table.context_action.connect(self._on_row_action)
        self.model.set_header_slot(m3widgets.COL_SELECT, "移动")

        self.empty_label = QLabel("")
        self.empty_label.setObjectName("bodyMedium")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setWordWrap(True)

        self.results_stack = QStackedLayout()
        self.results_stack.addWidget(self.table)
        self.results_stack.addWidget(self.empty_label)
        paper.body.addLayout(self.results_stack, 1)
        # 主操作让位带：表格可见区止于纸面底部之上 M3Paper.BAND
        paper.body.addSpacing(m3widgets.M3Paper.BAND)
        return paper

    def _build_bottom_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("m3BottomBar")
        bar.setFixedHeight(qtheme.METRICS["bottom_app_bar"])
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 8, 16, 8)
        row.setSpacing(8)
        self.bottom_row = row
        self._summary_full = ""
        self.summary_label = QLabel("还没有扫描。选择一个装音乐的文件夹，点「扫描」。")
        self.summary_label.setObjectName("m3Stats")
        self.summary_label.setWordWrap(False)
        row.addWidget(self.summary_label, 1)
        self.open_btn = m3widgets.M3Button("打开文件夹", "text", icon="folder_open")
        self.open_btn.clicked.connect(self.open_folder)
        row.addWidget(self.open_btn)
        self.records_text_btn = m3widgets.M3Button("记录", "text", icon="history")
        self.records_text_btn.clicked.connect(self.open_records)
        row.addWidget(self.records_text_btn)
        return bar

    # ---------- Tab 顺序 ----------

    def _set_tab_order(self) -> None:
        """Tab 顺序跟着眼睛走：路径 -> 扫描 -> 选项 -> 表格 -> 主操作 -> 应用栏。"""
        order = [
            self.folder_edit,
            self.help_btn,
            self.pick_btn,
            self.scan_btn,
            self.structure_box,
            self.conflict_box,
            self.unknown_box,
            self.batch_edit,
            self.lyrics_switch,
            self.select_all,
            self.table,
            self.open_btn,
            self.records_text_btn,
            self.fab,
            self.theme_btn,
            self.records_btn,
            self.more_btn,
        ]
        for first, second in zip(order, order[1:]):
            if first is not None and second is not None:
                self.setTabOrder(first, second)

    # ---------- 密度与浮层 ----------

    def _set_density(self) -> None:
        """只有一档密度：宽窄窗用同一组数值，窄窗只改排列（设计 D6）。"""
        pad = qtheme.DENSITY["pad"]
        self.pad = pad
        # 内容区下边不留外边距，纸面直接坐到应用栏上
        self.content_layout.setContentsMargins(pad, pad, pad, 0)
        self.content_layout.setSpacing(ZONE_GAP)
        for bar_row in (self.app_bar_row, self.bottom_row):
            bar_row.setContentsMargins(pad, 8, pad, 8)
        self.panel.body.setContentsMargins(pad, pad, pad, pad)
        wide = self.width() >= qtheme.BREAKPOINT_WIDE
        reordered = self._options_wide != wide
        self._relayout_options(wide)
        if reordered:
            # 选项重新排布会改变子控件于 Tab 链条里的位置，顺序得跟着重排
            self._set_tab_order()
        self._place_overlays()

    def _relayout_options(self, wide: bool) -> None:
        """整理规则、批次与歌词两组：宽窗并成一行，窄窗分成两行。

        分组靠间距：同级控件 gap，两组之间 section，不画分组框。
        """
        if self._options_wide == wide:
            return
        self._options_wide = wide
        layout = self.options_layout
        while layout.count():
            layout.takeAt(0)
        if wide:
            layout.addLayout(
                self._group_row(
                    [
                        self.structure_block,
                        self.conflict_box,
                        self.unknown_box,
                        self.batch_edit,
                        self.lyrics_block,
                    ],
                    (5, 3, 3, 3, 2),
                    group_break=3,
                )
            )
        else:
            layout.addLayout(
                self._group_row([self.structure_block, self.conflict_box, self.unknown_box], (5, 4, 4))
            )
            layout.addSpacing(qtheme.DENSITY["gap"])
            layout.addLayout(self._group_row([self.batch_edit, self.lyrics_block], (1, 0)))

    def _group_row(
        self, widgets: list, stretches: tuple[int, ...], group_break: int | None = None
    ) -> QHBoxLayout:
        """一行控件；``group_break`` 是第二组开始的下标，那里换成 section 间距。"""
        gap = qtheme.DENSITY["gap"]
        row = QHBoxLayout()
        row.setSpacing(gap)
        for index, widget in enumerate(widgets):
            if group_break is not None and index == group_break:
                row.addSpacing(qtheme.DENSITY["section"] - gap)
            row.addWidget(widget, stretches[index] if index < len(stretches) else 1)
        return row

    def _place_overlays(self) -> None:
        if not hasattr(self, "fab"):
            return
        fab = self.fab
        fab.adjustSize()
        # 控件矩形含焦点带与阴影留白，可见形状要按 chrome 让回去
        chrome = int(fab.chrome_inset())
        paper = self.paper
        fab_x = max(0, paper.width() - fab.width() - FAB_MARGIN + chrome)
        fab_y = max(0, paper.height() - fab.height() - FAB_MARGIN + chrome)
        fab.move(fab_x, fab_y)

        width = self.content.width()
        available = max(240, width - 2 * self.pad - fab.width() - 32)
        self.snackbar.fit(available)
        self.snackbar.move(
            self.pad, max(0, self.content.height() - self.snackbar.height() - FAB_MARGIN)
        )
        fab.raise_()
        self.snackbar.raise_()
        if self.dialogs.is_open():
            self.dialogs.raise_()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._set_density()
        self._fit_summary()
        self._place_overlays()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._place_overlays()
        self.snackbar.raise_()
        apply_dark_titlebar(self, self.theme_name == qtheme.THEME_DARK)

    # ---------- 主题 ----------

    def apply_theme(self, name: str) -> None:
        # 幂等且顺序无关（设计 D4）：先落当前主题，再让每个存活控件自己取新调色板。
        # 不再从主窗口往下 findChildren——那会漏掉“还没挂进布局”与“独立顶层窗口”的控件。
        self.theme_name = qtheme.set_current(name)
        self.palette = qtheme.current_palette()
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(m3widgets.stylesheet(self.palette))
        m3widgets.apply_palette_everywhere(self.palette)
        self._sync_theme_button()
        self._sync_app_icon()
        if self.isVisible():
            apply_dark_titlebar(self, self.theme_name == qtheme.THEME_DARK)
        self._place_overlays()

    def _theme_preference(self) -> str:
        return theme_preference(self.config)

    def follow_system_theme(self) -> None:
        self.theme_pref = qtheme.THEME_SYSTEM
        self.apply_theme(resolve_theme(qtheme.THEME_SYSTEM, system_scheme()))
        self._save_config()

    def _on_system_scheme_changed(self, _scheme) -> None:
        if self.theme_pref != qtheme.THEME_SYSTEM:
            return
        self.apply_theme(resolve_theme(qtheme.THEME_SYSTEM, system_scheme()))

    def toggle_theme(self) -> None:
        target = qtheme.THEME_LIGHT if self.theme_name == qtheme.THEME_DARK else qtheme.THEME_DARK
        self.theme_pref = target
        self.apply_theme(target)
        self._save_config()
        # 唯一动画：200ms 淡入；用户关掉系统动画时直接切换。
        if QApplication.instance().isEffectEnabled(Qt.UI_AnimateCombo):
            if self._theme_anim is not None:
                self._theme_anim.stop()
            self.setWindowOpacity(0.55)
            anim = QPropertyAnimation(self, b"windowOpacity")
            anim.setDuration(qtheme.DURATION["long"])
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.setStartValue(0.55)
            anim.setEndValue(1.0)
            anim.start()
            self._theme_anim = anim
        else:
            self.setWindowOpacity(1.0)

    def _sync_theme_button(self) -> None:
        dark = self.theme_name == qtheme.THEME_DARK
        self.theme_btn.set_icon("light_mode" if dark else "dark_mode")
        self.theme_btn.set_tooltip("切换到浅色" if dark else "切换到深色")

    def _sync_app_icon(self) -> None:
        ratio = self.devicePixelRatioF() or 1.0
        pixmap = appicon.pixmap(int(round(32 * ratio)), self.theme_name)
        pixmap.setDevicePixelRatio(ratio)
        self.app_icon.setPixmap(pixmap)

    # ---------- 提示 ----------

    def show_banner(self, text: str, seconds: int = BANNER_SECONDS) -> None:
        """轻量反馈：浮动提示条，6 秒自收，新提示替换旧提示。"""
        self.snackbar.show_message(text, seconds)
        self._place_overlays()

    def clear_banner(self) -> None:
        self.snackbar.dismiss()

    def notice(self) -> str:
        return self.snackbar.message()

    def _show_empty(self, text: str) -> None:
        self.empty_label.setText(text)
        self.results_stack.setCurrentWidget(self.empty_label)

    def _hide_empty(self) -> None:
        self.results_stack.setCurrentWidget(self.table)

    # ---------- 更多菜单 ----------

    def _open_more(self) -> None:
        menu = m3widgets.M3Menu(self)
        menu.set_palette(qtheme.palette(self.theme_name))
        follow = menu.addAction("跟随系统主题")
        follow.setCheckable(True)
        follow.setChecked(self.theme_pref == qtheme.THEME_SYSTEM)
        follow.triggered.connect(self.follow_system_theme)
        about = menu.addAction("关于专辑整理器")
        about.triggered.connect(self._show_about)
        reveal = menu.addAction("打开记录文件夹")
        reveal.triggered.connect(self._open_records_folder)
        menu.exec(self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft()))

    def _open_help(self) -> None:
        """原路径卡里的说明搬进帮助菜单：面板里不再有第二行小字。"""
        menu = m3widgets.M3Menu(self)
        menu.set_palette(qtheme.palette(self.theme_name))
        menu.add_note(HELP_TEXT)
        menu.exec(self.help_btn.mapToGlobal(self.help_btn.rect().bottomLeft()))

    def _show_about(self) -> None:
        self.dialogs.message(
            f"{APP_TITLE} {__version__}",
            "把散装的歌曲按专辑标签整理成文件夹。\n预览、勾选、执行，随时可按批次撤销。",
            "知道了",
        )

    def _open_records_folder(self) -> None:
        folder = self.current_root or (Path(self.folder_edit.text()) if self.folder_edit.text() else None)
        if not folder or not Path(folder).is_dir():
            self.show_banner("先扫描一个文件夹。")
            return
        self._reveal(Path(folder))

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
            self.structure_box.setCurrentIndex(list(STRUCTURE_LABELS).index(structure))
        conflict = self.config.get("conflict", CONFLICT_SKIP)
        if conflict in CONFLICT_LABELS:
            self.conflict_box.setCurrentText(CONFLICT_LABELS[conflict])
        if self.config.get("unknown") == UNKNOWN_SKIP:
            self.unknown_box.setCurrentText("保持原地")
        self.lyrics_switch.setChecked(bool(self.config.get("lyrics", True)), animate=False)
        self.batch_edit.setText(str(self.config.get("batch_limit", BATCH_DEFAULT)))

    def _save_config(self) -> None:
        payload = {
            "folder": self.folder_edit.text().strip(),
            "structure": self.structure(),
            "conflict": self.conflict(),
            "unknown": self.unknown(),
            "lyrics": self.lyrics_switch.isChecked(),
            "theme": self.theme_pref,
            "batch_limit": self.batch_limit(),
        }
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    # ---------- 选项取值 ----------

    def structure(self) -> str:
        index = self.structure_box.currentIndex()
        keys = list(STRUCTURE_LABELS)
        return keys[index] if 0 <= index < len(keys) else STRUCTURE_ALBUM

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
            self.show_banner("请先选择一个存在的文件夹。")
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
                f"本层没有未分类的音乐。\n"
                f"子文件夹里有 {subfolders} 个文件夹，按「在文件夹里 = 已分类」跳过了；\n"
                "要整理其中的歌，请先移到这一层再扫描。"
            )
            self._summary_full = f"共 0 首 · 子文件夹 {subfolders} 个已跳过"
            self._fit_summary()
        else:
            text = "这个文件夹是空的，没有音频文件。"
            self._summary_full = "共 0 首 · 没有音频文件"
            self._fit_summary()
        self._show_empty(text)

    def _on_error(self, exc: Exception) -> None:
        self._set_busy(False)
        self.dialogs.message("出错了", str(exc), "知道了")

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
        elif not self.empty_label.text():
            self._show_empty("还没有结果。选择一个音乐文件夹后点「扫描」。")
        self._update_footer()

    def _fit_summary(self) -> None:
        """底栏统计只有一行：放不下就省略，不换行挤压按钮。"""
        if not self._summary_full:
            return
        label = self.summary_label
        width = max(80, label.width())
        metrics = label.fontMetrics()
        label.setText(metrics.elidedText(self._summary_full, Qt.ElideRight, width))

    def _on_model_changed(self, *_args) -> None:
        self._update_footer()

    def _on_select_all(self, checked: bool) -> None:
        # 表头全选框只发“用户点了”，回填状态时不要再触发一次
        for item in self.items:
            item.enabled = bool(checked)
        if self.items:
            top = self.model.index(0, TrackTableModel.COL_SELECT)
            bottom = self.model.index(len(self.items) - 1, TrackTableModel.COL_SELECT)
            self.model.dataChanged.emit(top, bottom, [Qt.CheckStateRole])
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
        self._summary_full = text
        self._fit_summary()
        self.paper.set_label(f"结果 · {stats['total']} 首")

        all_on = bool(self.items) and all(i.enabled for i in self.items)
        self.table.set_select_all(all_on, enabled=bool(self.items) and not self.busy)

        can_apply = any(i.enabled and i.status == STATUS_MOVE for i in self.items) and not self.busy
        self.apply_btn_enabled = can_apply
        self.fab.setEnabled(can_apply)
        has_root = self.current_root is not None
        for btn in (self.records_btn, self.records_text_btn):
            btn.setEnabled(not self.busy and has_root)
        self.open_btn.setEnabled(not self.busy and has_root)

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
        self.progress.setVisible(busy)
        for btn in (self.scan_btn, self.pick_btn, self.theme_btn, self.more_btn):
            btn.setEnabled(not busy)
        self.folder_edit.setEnabled(not busy)
        for widget in (
            self.structure_box,
            self.conflict_box,
            self.unknown_box,
            self.batch_edit,
            self.lyrics_switch,
        ):
            widget.setEnabled(not busy)
        self.table.setEnabled(not busy)
        self.fab.set_busy(busy)
        if text:
            self._summary_full = text
            self._fit_summary()
        self._update_footer()
        self._place_overlays()

    # ---------- 执行 / 打开 ----------

    def apply(self) -> None:
        if self.busy or self.current_root is None:
            return
        active = [i for i in self.items if i.enabled and i.status == STATUS_MOVE]
        if not active:
            self.show_banner("没有需要移动的文件。")
            return
        albums = len({i.target_dir for i in active})
        lyrics = sum(len(i.companion_targets) for i in active) if self.lyrics_switch.isChecked() else 0
        size = 0
        for item in active:
            files = [item.track.path]
            if self.lyrics_switch.isChecked():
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
            + f"同名冲突处理方式：{self.conflict_box.currentText()}。\n"
            + "移动后可在「记录」里按批次撤销。"
        )
        if not self.dialogs.ask("执行移动", detail, "执行移动", "取消"):
            return

        items = active
        conflict = self.conflict()
        move_lyrics = self.lyrics_switch.isChecked()
        self._set_busy(True, "正在移动文件…")
        self._run_task(
            lambda: execute_plan(items, self.current_root, conflict=conflict, move_lyrics=move_lyrics),
            self._on_applied,
            self._on_error,
        )

    def _on_applied(self, result) -> None:
        self._set_busy(False)
        if result.errors:
            self.dialogs.message(
                "部分文件没有移动",
                f"已移动 {result.moved_tracks} 首歌曲、{result.moved_files} 个文件。\n\n"
                f"有 {len(result.errors)} 个问题：\n" + "\n".join(result.errors[:8]),
                "知道了",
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
            self.show_banner("先扫描一个文件夹。")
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
        self._reveal(target)

    def _reveal(self, target: Path) -> None:
        try:
            os.startfile(str(target))  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            self.dialogs.message("打不开文件夹", str(exc), "知道了")

    # ---------- 行右键动作 ----------

    def _on_row_action(self, action: str, row: int) -> None:
        if self.busy or not (0 <= row < len(self.items)):
            return
        item = self.items[row]
        if action == "toggle":
            index = self.model.index(row, m3widgets.COL_SELECT)
            state = Qt.Unchecked if item.enabled else Qt.Checked
            self.model.setData(index, state, Qt.CheckStateRole)
        elif action == "copy_name":
            self._copy_text(item.path.name, "文件名")
        elif action == "copy_path":
            self._copy_text(str(item.path), "完整路径")
        elif action == "copy_target":
            if item.target_dir is not None:
                self._copy_text(str(item.target_dir), "目标路径")
        elif action == "open_folder":
            self._reveal(item.path.parent)

    def _copy_text(self, text: str, label: str) -> None:
        QApplication.clipboard().setText(text)
        self.show_banner(f"已复制{label}")

    # ---------- 关闭 ----------

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.busy:
            wait = self.dialogs.ask(
                "仍在执行",
                "文件还在移动，现在关闭会中断这一批。\n建议等它做完再关。",
                "继续等待",
                "仍然关闭",
                danger=True,
            )
            if wait:
                event.ignore()
                return
        self._save_config()
        event.accept()


def apply_dark_titlebar(window, dark: bool) -> bool:
    """Windows 10/11 的标题栏跟随主题：属性 20，失败退回 19，再失败就静默放弃。

    非 Windows 或系统太老时返回 False，界面照常可用，只是标题栏仍是系统色。
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        hwnd = int(window.winId())
        if not hwnd:
            return False
        value = ctypes.c_int(1 if dark else 0)
        for attribute in (20, 19):
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            )
            if result == 0:
                return True
    except Exception:  # noqa: BLE001 - 标题栏只是锦上添花
        return False
    return False


def run_gui(folder: str | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    install_tooltip_style(app)
    app.setApplicationName(APP_TITLE)
    # 窗口、任务栏、Alt+Tab 都从同一份绘制结果取图；记录对话框作为子窗口自动继承。
    app.setWindowIcon(appicon.icon())
    win = MainWindow(initial_folder=folder)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run_gui())
