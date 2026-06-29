from __future__ import annotations

import traceback
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from PySide6.QtCore import QObject, Signal, Slot

from core.automaton import AhoCorasickAutomaton
from core.loader import load_mapping
from core.processor import ProcessResult, deobfuscate_pipeline
from core.r8_mapping import R8Mapping, load_r8_mapping
from utils.stats import BuildStats


@dataclass(frozen=True)
class MappingPipelineEntry:
    path: str
    automaton: AhoCorasickAutomaton
    stats: BuildStats
    r8_mapping: R8Mapping | None = None


@dataclass(frozen=True)
class MappingBuildResult:
    entries: list[MappingPipelineEntry]
    stats: BuildStats


class MappingBuildWorker(QObject):
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, mapping_paths: list[str], enable_r8_retrace: bool) -> None:
        super().__init__()
        self._mapping_paths = mapping_paths
        self._enable_r8_retrace = enable_r8_retrace

    @Slot()
    def run(self) -> None:
        try:
            start_time = perf_counter()
            entries: list[MappingPipelineEntry] = []

            for mapping_path in self._mapping_paths:
                file_start_time = perf_counter()
                mapping = load_mapping(mapping_path)
                if not mapping:
                    file_name = Path(mapping_path).name
                    raise ValueError(f"{file_name} 未解析到有效 mapping，请检查文件格式或分隔符。")

                automaton = AhoCorasickAutomaton()
                automaton.build(mapping)
                r8_mapping = self._load_r8_mapping_if_needed(mapping_path)
                file_elapsed = perf_counter() - file_start_time

                entries.append(
                    MappingPipelineEntry(
                        path=mapping_path,
                        automaton=automaton,
                        r8_mapping=r8_mapping,
                        stats=BuildStats(
                            mapping_count=automaton.mapping_count
                            + (r8_mapping.method_count if r8_mapping else 0),
                            build_seconds=file_elapsed,
                        ),
                    )
                )

            elapsed = perf_counter() - start_time

            self.finished.emit(
                MappingBuildResult(
                    entries=entries,
                    stats=BuildStats(
                        mapping_count=sum(entry.stats.mapping_count for entry in entries),
                        build_seconds=elapsed,
                        file_count=len(entries),
                    ),
                )
            )
        except Exception:
            self.failed.emit(traceback.format_exc())

    def _load_r8_mapping_if_needed(self, mapping_path: str) -> R8Mapping | None:
        if not self._enable_r8_retrace:
            return None
        if Path(mapping_path).name.lower() != "mapping.txt":
            return None
        return load_r8_mapping(mapping_path)


class ProcessWorker(QObject):
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, entries: list[MappingPipelineEntry], text: str) -> None:
        super().__init__()
        self._entries = entries
        self._text = text

    @Slot()
    def run(self) -> None:
        try:
            result: ProcessResult = deobfuscate_pipeline(self._entries, self._text)
            self.finished.emit(result)
        except Exception:
            self.failed.emit(traceback.format_exc())
