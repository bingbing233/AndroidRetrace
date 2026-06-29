from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BuildStats:
    mapping_count: int
    build_seconds: float
    file_count: int = 1


@dataclass(frozen=True)
class ProcessStats:
    process_seconds: float
    raw_hit_count: int
    replacement_count: int
