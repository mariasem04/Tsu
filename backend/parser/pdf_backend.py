from collections.abc import Callable
from pathlib import Path
from typing import Protocol, cast

import pymupdf


class PdfTableRowProtocol(Protocol):
    cells: list[tuple[float, float, float, float] | None]


class PdfTableProtocol(Protocol):
    rows: list[PdfTableRowProtocol]

    def extract(self) -> list[list[str | None]]: ...


class PdfTableFinderProtocol(Protocol):
    tables: list[PdfTableProtocol]


class PdfPageProtocol(Protocol):
    def get_text(self, option: str = 'text') -> str: ...

    def find_tables(self) -> PdfTableFinderProtocol: ...

    def insert_text(self, point: tuple[float, float], text: str) -> int: ...


class PdfDocumentProtocol(Protocol):
    def __len__(self) -> int: ...

    def load_page(self, page_id: int) -> PdfPageProtocol: ...

    def new_page(self) -> PdfPageProtocol: ...

    def tobytes(self) -> bytes: ...

    def close(self) -> None: ...


def open_pdf(path: Path | None = None) -> PdfDocumentProtocol:
    opener = cast(Callable[..., PdfDocumentProtocol], getattr(pymupdf, 'open'))
    if path is None:
        return opener()
    return opener(path)
