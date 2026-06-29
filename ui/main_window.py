from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from worker.worker import MappingBuildWorker, MappingPipelineEntry, ProcessWorker


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AndroidRetrace")

        self._mapping_entries: list[MappingPipelineEntry] = []
        self._mapping_thread: QThread | None = None
        self._mapping_worker: MappingBuildWorker | None = None
        self._process_thread: QThread | None = None
        self._process_worker: ProcessWorker | None = None
        self._suppress_r8_checkbox_change = False
        self._r8_checkbox_previous_state = False

        self._build_ui()
        self._apply_style()
        self._update_stats(
            mapping_count="-",
            build_seconds="-",
            process_seconds="-",
            hits="-",
        )

    def _build_ui(self) -> None:
        root = QWidget(self)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(18, 18, 18, 14)
        root_layout.setSpacing(12)

        header_layout = QHBoxLayout()
        title = QLabel("AndroidRetrace")
        title.setObjectName("titleLabel")
        header_layout.addWidget(title)
        header_layout.addStretch()

        self.enable_r8_checkbox = QCheckBox("R8 mapping")
        self.enable_r8_checkbox.setToolTip("启用 mapping.txt 的 R8/ProGuard stack trace 结构化解析")
        self.load_mapping_button = QPushButton("Load Mapping")
        self.reset_mapping_button = QPushButton("Reset Mapping")
        self.load_log_button = QPushButton("Load Log")
        self.run_button = QPushButton("Run")
        self.run_button.setObjectName("primaryButton")
        self.copy_button = QPushButton("Copy Result")
        self.export_button = QPushButton("Export Result")

        self.reset_mapping_button.setEnabled(False)
        self.run_button.setEnabled(False)
        self.copy_button.setEnabled(False)
        self.export_button.setEnabled(False)

        for button in (
            self.load_mapping_button,
            self.reset_mapping_button,
            self.load_log_button,
            self.run_button,
            self.copy_button,
            self.export_button,
        ):
            button.setMinimumHeight(34)

        header_layout.addWidget(self.enable_r8_checkbox)
        for button in (
            self.load_mapping_button,
            self.reset_mapping_button,
            self.load_log_button,
            self.run_button,
            self.copy_button,
            self.export_button,
        ):
            header_layout.addWidget(button)

        root_layout.addLayout(header_layout)

        self.stats_frame = QFrame()
        self.stats_frame.setObjectName("statsFrame")
        stats_layout = QGridLayout(self.stats_frame)
        stats_layout.setContentsMargins(14, 12, 14, 12)
        stats_layout.setHorizontalSpacing(26)
        stats_layout.setVerticalSpacing(8)

        self.mapping_count_label = QLabel()
        self.build_time_label = QLabel()
        self.process_time_label = QLabel()
        self.hit_count_label = QLabel()
        self.mapping_status_label = QLabel("未加载")
        self.mapping_status_label.setObjectName("statusPill")

        stats_layout.addWidget(QLabel("Mapping 条数"), 0, 0)
        stats_layout.addWidget(self.mapping_count_label, 0, 1)
        stats_layout.addWidget(QLabel("构建耗时"), 0, 2)
        stats_layout.addWidget(self.build_time_label, 0, 3)
        stats_layout.addWidget(QLabel("处理耗时"), 0, 4)
        stats_layout.addWidget(self.process_time_label, 0, 5)
        stats_layout.addWidget(QLabel("命中次数"), 0, 6)
        stats_layout.addWidget(self.hit_count_label, 0, 7)
        stats_layout.addWidget(self.mapping_status_label, 0, 8, alignment=Qt.AlignRight)
        stats_layout.setColumnStretch(9, 1)

        root_layout.addWidget(self.stats_frame)

        pipeline_frame = QFrame()
        pipeline_frame.setObjectName("pipelineFrame")
        pipeline_layout = QVBoxLayout(pipeline_frame)
        pipeline_layout.setContentsMargins(14, 10, 14, 12)
        pipeline_layout.setSpacing(8)

        pipeline_title = QLabel("Mapping Pipeline")
        pipeline_title.setObjectName("panelTitle")
        self.mapping_list = QListWidget()
        self.mapping_list.setMaximumHeight(92)
        self.mapping_list.setAlternatingRowColors(True)
        self.mapping_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.mapping_list.addItem("未加载 mapping")

        pipeline_layout.addWidget(pipeline_title)
        pipeline_layout.addWidget(self.mapping_list)
        root_layout.addWidget(pipeline_frame)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)

        input_panel = self._create_text_panel("Input Log", read_only=False)
        output_panel = self._create_text_panel("Deobfuscated Result", read_only=True)
        self.input_edit = input_panel.findChild(QPlainTextEdit, "textEdit")
        self.output_edit = output_panel.findChild(QPlainTextEdit, "textEdit")

        self.input_edit.setPlaceholderText("Paste obfuscated Android log here, or use Load Log.")
        self.output_edit.setPlaceholderText("Deobfuscated result will appear here.")

        splitter.addWidget(input_panel)
        splitter.addWidget(output_panel)
        splitter.setSizes([590, 590])
        root_layout.addWidget(splitter, stretch=1)

        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage("Ready")

        self.load_mapping_button.clicked.connect(self._choose_mapping_file)
        self.reset_mapping_button.clicked.connect(self._reset_mapping_state)
        self.load_log_button.clicked.connect(self._choose_log_file)
        self.run_button.clicked.connect(self._run_deobfuscation)
        self.copy_button.clicked.connect(self._copy_result)
        self.export_button.clicked.connect(self._export_result)
        self.enable_r8_checkbox.toggled.connect(self._on_r8_checkbox_toggled)

    def _create_text_panel(self, title_text: str, read_only: bool) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        label = QLabel(title_text)
        label.setObjectName("panelTitle")

        edit = QPlainTextEdit()
        edit.setObjectName("textEdit")
        edit.setReadOnly(read_only)
        edit.setLineWrapMode(QPlainTextEdit.NoWrap)
        edit.setFont(QFont("Menlo", 12))
        edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        layout.addWidget(label)
        layout.addWidget(edit, stretch=1)
        return panel

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background: #f5f5f7;
                color: #1d1d1f;
                font-size: 13px;
            }
            QLabel#titleLabel {
                font-size: 22px;
                font-weight: 700;
            }
            QLabel#panelTitle {
                color: #515154;
                font-weight: 600;
            }
            QFrame#statsFrame {
                background: #ffffff;
                border: 1px solid #dedee3;
                border-radius: 8px;
            }
            QFrame#pipelineFrame {
                background: #ffffff;
                border: 1px solid #dedee3;
                border-radius: 8px;
            }
            QLabel#statusPill {
                background: #eeeeef;
                color: #515154;
                border-radius: 8px;
                padding: 4px 10px;
            }
            QPlainTextEdit {
                background: #ffffff;
                border: 1px solid #dedee3;
                border-radius: 8px;
                padding: 10px;
                selection-background-color: #0a84ff;
            }
            QCheckBox {
                spacing: 6px;
                color: #1d1d1f;
            }
            QListWidget {
                background: #ffffff;
                border: 1px solid #e6e6ea;
                border-radius: 6px;
                padding: 4px;
            }
            QPushButton {
                background: #ffffff;
                border: 1px solid #c7c7cc;
                border-radius: 7px;
                padding: 6px 12px;
            }
            QPushButton:hover {
                background: #f0f0f2;
            }
            QPushButton:pressed {
                background: #e5e5e7;
            }
            QPushButton:disabled {
                background: #eeeeef;
                color: #9b9ba0;
                border-color: #dfdfe3;
            }
            QPushButton#primaryButton {
                background: #0a84ff;
                color: #ffffff;
                border-color: #0a84ff;
            }
            """
        )

    def _choose_mapping_file(self) -> None:
        if self._mapping_thread is not None:
            QMessageBox.information(
                self,
                "Mapping is loading",
                "当前正在构建 mapping 自动机，请等待完成后再继续加载。",
            )
            return

        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Load mapping files",
            "",
            "Text files (*.txt);;All files (*)",
        )
        if not paths:
            return

        loaded_paths = {entry.path for entry in self._mapping_entries}
        new_paths = [path for path in paths if path not in loaded_paths]
        if not new_paths:
            QMessageBox.information(self, "Mapping already loaded", "选择的 mapping 文件已经加载过。")
            return

        self._start_mapping_build(new_paths)

    def _choose_log_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Load log.txt",
            "",
            "Text files (*.txt *.log);;All files (*)",
        )
        if not path:
            return

        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            QMessageBox.critical(self, "Load Log Failed", str(exc))
            return

        self.input_edit.setPlainText(text)
        self.statusBar().showMessage(f"Loaded log: {path}")

    def _start_mapping_build(self, paths: list[str]) -> None:
        self.load_mapping_button.setEnabled(False)
        self.enable_r8_checkbox.setEnabled(False)
        self.reset_mapping_button.setEnabled(False)
        self.run_button.setEnabled(False)
        self.mapping_status_label.setText("加载中")
        self.statusBar().showMessage("Loading mapping and building automaton...")

        thread = QThread(self)
        worker = MappingBuildWorker(paths, self.enable_r8_checkbox.isChecked())
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.finished.connect(self._on_mapping_built)
        worker.failed.connect(self._on_worker_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._clear_mapping_thread_refs)

        self._mapping_thread = thread
        self._mapping_worker = worker
        thread.start()

    def _on_mapping_built(self, result: object) -> None:
        self._mapping_entries.extend(result.entries)
        self._refresh_mapping_list()
        self._update_stats(
            mapping_count=str(self._total_mapping_count()),
            build_seconds=f"{self._total_build_seconds():.3f}s",
            process_seconds=self.process_time_label.text() or "-",
            hits=self.hit_count_label.text() or "-",
        )
        self.mapping_status_label.setText(f"已加载 {len(self._mapping_entries)} 个")
        self._r8_checkbox_previous_state = self.enable_r8_checkbox.isChecked()
        self.enable_r8_checkbox.setEnabled(True)
        self.load_mapping_button.setEnabled(True)
        self.reset_mapping_button.setEnabled(True)
        self.run_button.setEnabled(True)
        self.statusBar().showMessage("Mapping pipeline loaded and automatons built.")

    def _clear_mapping_thread_refs(self) -> None:
        self._mapping_thread = None
        self._mapping_worker = None

    def _run_deobfuscation(self) -> None:
        if not self._mapping_entries:
            QMessageBox.warning(self, "Mapping Required", "请先加载 mapping 文件。")
            return

        text = self.input_edit.toPlainText()
        if not text.strip():
            QMessageBox.warning(self, "Log Required", "请先导入或粘贴日志内容。")
            return

        self.run_button.setEnabled(False)
        self.load_mapping_button.setEnabled(False)
        self.enable_r8_checkbox.setEnabled(False)
        self.reset_mapping_button.setEnabled(False)
        self.copy_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self.statusBar().showMessage("Processing log...")

        thread = QThread(self)
        worker = ProcessWorker(list(self._mapping_entries), text)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.finished.connect(self._on_process_finished)
        worker.failed.connect(self._on_worker_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._clear_process_thread_refs)

        self._process_thread = thread
        self._process_worker = worker
        thread.start()

    def _on_process_finished(self, result: object) -> None:
        self.output_edit.setPlainText(result.text)
        stats = result.stats
        hit_text = f"{stats.replacement_count} / raw {stats.raw_hit_count}"
        self._update_stats(
            mapping_count=str(self._total_mapping_count()),
            build_seconds=f"{self._total_build_seconds():.3f}s",
            process_seconds=f"{stats.process_seconds:.3f}s",
            hits=hit_text,
        )
        self.load_mapping_button.setEnabled(True)
        self.enable_r8_checkbox.setEnabled(True)
        self.reset_mapping_button.setEnabled(True)
        self.run_button.setEnabled(True)
        self.copy_button.setEnabled(True)
        self.export_button.setEnabled(True)
        self.statusBar().showMessage("Done.")

    def _clear_process_thread_refs(self) -> None:
        self._process_thread = None
        self._process_worker = None

    def _on_worker_failed(self, message: str) -> None:
        has_mapping = bool(self._mapping_entries)
        self.load_mapping_button.setEnabled(True)
        self.enable_r8_checkbox.setEnabled(True)
        self.reset_mapping_button.setEnabled(has_mapping)
        self.run_button.setEnabled(has_mapping)
        self.statusBar().showMessage("Failed.")
        QMessageBox.critical(self, "Task Failed", message)

    def _reset_mapping_state(self) -> None:
        if self._mapping_thread is not None or self._process_thread is not None:
            QMessageBox.information(self, "Task Running", "当前任务还在执行，完成后再重置。")
            return

        self._mapping_entries.clear()
        self.output_edit.clear()
        self._refresh_mapping_list()
        self._update_stats(
            mapping_count="-",
            build_seconds="-",
            process_seconds="-",
            hits="-",
        )
        self.mapping_status_label.setText("未加载")
        self.enable_r8_checkbox.setEnabled(True)
        self._r8_checkbox_previous_state = self.enable_r8_checkbox.isChecked()
        self.reset_mapping_button.setEnabled(False)
        self.run_button.setEnabled(False)
        self.copy_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self.statusBar().showMessage("Mapping pipeline reset.")

    def _on_r8_checkbox_toggled(self, checked: bool) -> None:
        if self._suppress_r8_checkbox_change:
            return

        if self._mapping_thread is not None or self._process_thread is not None:
            self._revert_r8_checkbox()
            QMessageBox.information(self, "Task Running", "当前任务还在执行，完成后再切换 R8 mapping。")
            return

        if not self._mapping_entries:
            self._r8_checkbox_previous_state = checked
            return

        choice = QMessageBox.question(
            self,
            "Reload Mapping Required",
            "切换 R8 mapping 需要重新加载 mapping 才能生效。是否现在重置已加载的 mapping？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if choice == QMessageBox.Yes:
            self._reset_mapping_state()
            self._r8_checkbox_previous_state = checked
            return

        self._revert_r8_checkbox()

    def _revert_r8_checkbox(self) -> None:
        self._suppress_r8_checkbox_change = True
        self.enable_r8_checkbox.setChecked(self._r8_checkbox_previous_state)
        self._suppress_r8_checkbox_change = False

    def _copy_result(self) -> None:
        text = self.output_edit.toPlainText()
        if not text:
            return
        QApplication.clipboard().setText(text)
        self.statusBar().showMessage("Result copied to clipboard.")

    def _export_result(self) -> None:
        text = self.output_edit.toPlainText()
        if not text:
            QMessageBox.information(self, "No Result", "当前没有可导出的结果。")
            return

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export result",
            "deobfuscated_log.txt",
            "Text files (*.txt);;All files (*)",
        )
        if not path:
            return

        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))
            return

        self.statusBar().showMessage(f"Exported: {path}")

    def _update_stats(
        self,
        mapping_count: str,
        build_seconds: str,
        process_seconds: str,
        hits: str,
    ) -> None:
        self.mapping_count_label.setText(mapping_count)
        self.build_time_label.setText(build_seconds)
        self.process_time_label.setText(process_seconds)
        self.hit_count_label.setText(hits)

    def _refresh_mapping_list(self) -> None:
        self.mapping_list.clear()
        if not self._mapping_entries:
            self.mapping_list.addItem("未加载 mapping")
            return

        for index, entry in enumerate(self._mapping_entries, start=1):
            path = Path(entry.path)
            r8_suffix = "  |  R8" if entry.r8_mapping is not None else ""
            self.mapping_list.addItem(
                f"{index}. {path.name}  |  {entry.stats.mapping_count} 条  |  "
                f"{entry.stats.build_seconds:.3f}s{r8_suffix}"
            )

    def _total_mapping_count(self) -> int:
        return sum(entry.stats.mapping_count for entry in self._mapping_entries)

    def _total_build_seconds(self) -> float:
        return sum(entry.stats.build_seconds for entry in self._mapping_entries)
