from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable


@dataclass
class PaginationDiagnostics:
    pages: int = 0
    items: int = 0
    duplicates: int = 0
    stopped_by_limit: bool = False
    stopped_by_page_limit: bool = False
    warnings: list[str] = field(default_factory=list)


def iter_pages(fetch_page: Callable[[str | None], dict[str, Any]], *, item_key: Callable[[dict[str, Any]], str], max_items: int | None = None, max_pages: int | None = None) -> tuple[list[dict[str, Any]], PaginationDiagnostics]:
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    diagnostics = PaginationDiagnostics()
    token: str | None = None
    while True:
        if max_pages is not None and diagnostics.pages >= max_pages:
            diagnostics.stopped_by_page_limit = True
            break
        payload = fetch_page(token)
        diagnostics.pages += 1
        items = payload.get("items", [])
        if not isinstance(items, list):
            raise ValueError("pagination response items must be a list")
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("pagination item must be an object")
            key = item_key(item)
            if key in seen:
                diagnostics.duplicates += 1
                continue
            seen.add(key)
            results.append(item)
            diagnostics.items += 1
            if max_items is not None and len(results) >= max_items:
                diagnostics.stopped_by_limit = True
                return results[:max_items], diagnostics
        token = payload.get("nextPageToken")
        if not token:
            break
    return results, diagnostics

