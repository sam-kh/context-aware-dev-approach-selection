"""Typed contracts shared by reporting builders."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class QuestionMeta:
    qid: str
    section_key: str
    section_title: str
    qtype: str
    title: str
    options: list[str]
    rows: list[str]
    columns: list[str]


__all__ = ["QuestionMeta"]
