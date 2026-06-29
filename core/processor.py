from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from time import perf_counter

from core.automaton import AhoCorasickAutomaton, Match
from core.r8_mapping import R8Mapping
from utils.stats import ProcessStats


@dataclass(frozen=True)
class ProcessResult:
    text: str
    stats: ProcessStats


class PipelineEntry(Protocol):
    automaton: AhoCorasickAutomaton
    r8_mapping: R8Mapping | None


def deobfuscate_log(automaton: AhoCorasickAutomaton, text: str) -> ProcessResult:
    start_time = perf_counter()

    output, raw_hit_count, replacement_count = _deobfuscate_once(automaton, text)

    elapsed = perf_counter() - start_time
    return ProcessResult(
        text=output,
        stats=ProcessStats(
            process_seconds=elapsed,
            raw_hit_count=raw_hit_count,
            replacement_count=replacement_count,
        ),
    )


def deobfuscate_pipeline(
    entries: Sequence[PipelineEntry],
    text: str,
) -> ProcessResult:
    start_time = perf_counter()
    current_text = text
    raw_hit_count = 0
    replacement_count = 0

    for entry in entries:
        if entry.r8_mapping is not None:
            current_text, r8_replacements = entry.r8_mapping.retrace_text(current_text)
            raw_hit_count += r8_replacements
            replacement_count += r8_replacements

    for entry in entries:
        current_text, raw_hits, replacements = _deobfuscate_once(entry.automaton, current_text)
        raw_hit_count += raw_hits
        replacement_count += replacements

    elapsed = perf_counter() - start_time
    return ProcessResult(
        text=current_text,
        stats=ProcessStats(
            process_seconds=elapsed,
            raw_hit_count=raw_hit_count,
            replacement_count=replacement_count,
        ),
    )


def _deobfuscate_once(automaton: AhoCorasickAutomaton, text: str) -> tuple[str, int, int]:
    raw_matches = list(automaton.iter(text))
    selected_matches = _select_longest_non_overlapping(raw_matches)
    output = _replace_matches(text, selected_matches)
    return output, len(raw_matches), len(selected_matches)


def _select_longest_non_overlapping(matches: list[Match]) -> list[Match]:
    selected: list[Match] = []
    priority_matches = sorted(matches, key=lambda item: (-item.length, item.start, item.end))

    for candidate in priority_matches:
        if any(_overlaps(candidate, accepted) for accepted in selected):
            continue
        selected.append(candidate)

    return sorted(selected, key=lambda item: item.start)


def _overlaps(left: Match, right: Match) -> bool:
    return left.start < right.end and right.start < left.end


def _replace_matches(text: str, matches: list[Match]) -> str:
    if not matches:
        return text

    parts: list[str] = []
    cursor = 0

    for match in matches:
        parts.append(text[cursor : match.start])
        parts.append(match.value)
        cursor = match.end

    parts.append(text[cursor:])
    return "".join(parts)
