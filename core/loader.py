from __future__ import annotations

from pathlib import Path


def load_mapping(path: str | Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    mapping_path = Path(path)
    parser = _select_line_parser(mapping_path.name)

    with mapping_path.open("r", encoding="utf-8", errors="replace") as file:
        for raw_line in file:
            parsed = parser(raw_line)
            if parsed is None:
                continue

            key, value = parsed
            mapping[key] = value

    return mapping


def _select_line_parser(file_name: str):
    lower_name = file_name.lower()
    if lower_name == "mapping.txt":
        return _parse_r8_class_mapping_line
    if lower_name in {"class-mapping", "class-mapping.txt", "dir-mapping", "dir-mapping.txt"}:
        return _parse_arrow_reverse_mapping_line
    return _parse_mapping_line


def _parse_r8_class_mapping_line(raw_line: str) -> tuple[str, str] | None:
    line = raw_line.strip()
    if not line or line.startswith("#") or "->" not in line or not line.endswith(":"):
        return None

    real_name, obfuscated_name = line.split("->", 1)
    real_name = real_name.strip()
    obfuscated_name = obfuscated_name.strip().removesuffix(":").strip()
    if not real_name or not obfuscated_name:
        return None
    if real_name == obfuscated_name:
        return None

    # Short R8 class names such as "a" or "bj" are unsafe for global text
    # replacement. The first safe version only handles package-qualified names.
    if "." not in obfuscated_name:
        return None

    return obfuscated_name, real_name


def _parse_arrow_reverse_mapping_line(raw_line: str) -> tuple[str, str] | None:
    line = raw_line.strip()
    if not line or "->" not in line:
        return None

    real_name, obfuscated_name = line.split("->", 1)
    real_name = real_name.strip()
    obfuscated_name = obfuscated_name.strip()
    if not real_name or not obfuscated_name:
        return None

    return obfuscated_name, real_name


def _parse_mapping_line(raw_line: str) -> tuple[str, str] | None:
    line = raw_line.strip()
    if not line:
        return None

    if "\t" in line:
        key, value = line.split("\t", 1)
    else:
        separator_index = _find_first_separator(line)
        if separator_index < 0:
            return None
        key = line[:separator_index]
        value = line[separator_index + 1 :]

    key = key.strip()
    value = value.strip()
    if not key or not value:
        return None

    return key, value


def _find_first_separator(line: str) -> int:
    indexes = [index for index in (line.find("="), line.find(":")) if index >= 0]
    if not indexes:
        return -1
    return min(indexes)
