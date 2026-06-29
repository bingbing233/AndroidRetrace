from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import ahocorasick


@dataclass(frozen=True)
class Match:
    start: int
    end: int
    key: str
    value: str

    @property
    def length(self) -> int:
        return self.end - self.start


class AhoCorasickAutomaton:
    def __init__(self) -> None:
        self._automaton: ahocorasick.Automaton | None = None
        self._built = False
        self._mapping_count = 0

    @property
    def is_built(self) -> bool:
        return self._built

    @property
    def mapping_count(self) -> int:
        return self._mapping_count

    def build(self, mapping: dict[str, str]) -> None:
        if self._built:
            raise RuntimeError("Automaton has already been built.")
        if not mapping:
            raise ValueError("Cannot build automaton from empty mapping.")

        automaton = ahocorasick.Automaton()
        for key, value in mapping.items():
            automaton.add_word(key, (key, value))

        automaton.make_automaton()
        self._automaton = automaton
        self._mapping_count = len(mapping)
        self._built = True

    def search(self, text: str) -> list[Match]:
        return list(self.iter(text))

    def iter(self, text: str) -> Iterator[Match]:
        if self._automaton is None or not self._built:
            raise RuntimeError("Automaton has not been built.")

        for end_index, (key, value) in self._automaton.iter(text):
            end = end_index + 1
            start = end - len(key)
            yield Match(start=start, end=end, key=key, value=value)
