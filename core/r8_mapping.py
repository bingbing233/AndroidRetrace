from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


_CLASS_LINE_RE = re.compile(r"^(\S.*?)\s+->\s+(\S+):$")
_METHOD_LINE_RE = re.compile(
    r"^\s*(?:(\d+):(\d+):)?(.+?)\s+([^\s(]+)\(([^)]*)\)"
    r"(?::(\d+):(\d+))?\s+->\s+(\S+)$"
)
_STACK_FRAME_RE = re.compile(
    r"(?P<class>[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)"
    r"\.(?P<method>[A-Za-z_$<>][\w$<>]*)"
    r"\((?P<file>[^():\n]*)(?::(?P<line>\d+))?\)"
)


@dataclass(frozen=True)
class R8MethodMapping:
    obfuscated_name: str
    original_name: str
    obfuscated_start_line: int | None
    obfuscated_end_line: int | None
    original_start_line: int | None
    original_end_line: int | None

    def matches(self, method_name: str, line_number: int | None) -> bool:
        if self.obfuscated_name != method_name:
            return False
        if line_number is None:
            return True
        if self.obfuscated_start_line is None or self.obfuscated_end_line is None:
            return True
        return self.obfuscated_start_line <= line_number <= self.obfuscated_end_line

    def retrace_line(self, line_number: int | None) -> int | None:
        if line_number is None or self.original_start_line is None:
            return line_number
        if self.obfuscated_start_line is None or self.obfuscated_end_line is None:
            return self.original_start_line
        if self.original_end_line is None:
            return self.original_start_line

        obfuscated_span = self.obfuscated_end_line - self.obfuscated_start_line
        original_span = self.original_end_line - self.original_start_line
        if obfuscated_span == original_span:
            return self.original_start_line + (line_number - self.obfuscated_start_line)
        return self.original_start_line


@dataclass
class R8ClassMapping:
    original_name: str
    obfuscated_name: str
    methods_by_obfuscated_name: dict[str, list[R8MethodMapping]] = field(default_factory=dict)

    def add_method(self, method: R8MethodMapping) -> None:
        self.methods_by_obfuscated_name.setdefault(method.obfuscated_name, []).append(method)

    def find_method(
        self,
        method_name: str,
        line_number: int | None,
    ) -> R8MethodMapping | None:
        candidates = self.methods_by_obfuscated_name.get(method_name, [])
        if not candidates:
            return None

        for candidate in candidates:
            if candidate.matches(method_name, line_number):
                return candidate
        return candidates[0]


@dataclass
class R8Mapping:
    classes_by_obfuscated_name: dict[str, R8ClassMapping] = field(default_factory=dict)
    class_count: int = 0
    method_count: int = 0

    def retrace_text(self, text: str) -> tuple[str, int]:
        replacements = 0

        def replace_frame(match: re.Match[str]) -> str:
            nonlocal replacements

            class_name = match.group("class")
            class_mapping = self.classes_by_obfuscated_name.get(class_name)
            if class_mapping is None:
                return match.group(0)

            method_name = match.group("method")
            line_text = match.group("line")
            line_number = int(line_text) if line_text is not None else None
            method_mapping = class_mapping.find_method(method_name, line_number)

            original_class = class_mapping.original_name
            original_method = method_mapping.original_name if method_mapping else method_name
            original_line = method_mapping.retrace_line(line_number) if method_mapping else line_number
            file_name = match.group("file")

            replacements += 1
            if original_line is None:
                return f"{original_class}.{original_method}({file_name})"
            return f"{original_class}.{original_method}({file_name}:{original_line})"

        return _STACK_FRAME_RE.sub(replace_frame, text), replacements


def load_r8_mapping(path: str | Path) -> R8Mapping:
    r8_mapping = R8Mapping()
    current_class: R8ClassMapping | None = None

    with Path(path).open("r", encoding="utf-8", errors="replace") as file:
        for raw_line in file:
            if not raw_line.strip() or raw_line.lstrip().startswith("#"):
                continue

            class_match = _CLASS_LINE_RE.match(raw_line.strip())
            if class_match:
                original_name = class_match.group(1).strip()
                obfuscated_name = class_match.group(2).strip()
                current_class = R8ClassMapping(
                    original_name=original_name,
                    obfuscated_name=obfuscated_name,
                )
                r8_mapping.classes_by_obfuscated_name[obfuscated_name] = current_class
                r8_mapping.class_count += 1
                continue

            if current_class is None:
                continue

            method_match = _METHOD_LINE_RE.match(raw_line)
            if not method_match:
                continue

            obfuscated_start = _parse_int(method_match.group(1))
            obfuscated_end = _parse_int(method_match.group(2))
            original_method = _normalize_original_method_name(method_match.group(4))
            original_start = _parse_int(method_match.group(6))
            original_end = _parse_int(method_match.group(7))
            obfuscated_method = method_match.group(8)

            current_class.add_method(
                R8MethodMapping(
                    obfuscated_name=obfuscated_method,
                    original_name=original_method,
                    obfuscated_start_line=obfuscated_start,
                    obfuscated_end_line=obfuscated_end,
                    original_start_line=original_start,
                    original_end_line=original_end,
                )
            )
            r8_mapping.method_count += 1

    return r8_mapping


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    return int(value)


def _normalize_original_method_name(method_name: str) -> str:
    return method_name.rsplit(".", 1)[-1]
