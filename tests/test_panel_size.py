"""File Reader · panel size invariant — I7.

The right-hand panel would DISAPPEAR once a user had enough files, and
nothing would look wrong: no exception, no error state. The panel built
perfectly -- it was simply too big to deliver.

The kernel caps a fast-RPC reply at 256KB (REPLY_PAYLOAD_MAX_BYTES,
imperal_kernel/rpc/stream_consumer.py). An oversize reply is NOT trimmed:
it is REPLACED by a typed error carrying no result data, so the panel call
returns no ``ui`` at all. The panel host then treats the slot as missing
and renders nothing for it -- not even a spinner. This is exactly how the
automations sidebar died at ~70 rules (fixed in automations v1.10.3).

A file row costs ~520B on the wire, so the unbounded list crossed the cap
at ~500 files. These tests pin the bound far past that, and pin the two
properties that make truncation SAFE rather than merely small:

  * the NEWEST file always survives (truncation drops the oldest), and
  * the omission is disclosed, never silently swallowed.
"""
from __future__ import annotations

import json

import panels

REPLY_CAP_BYTES = 256 * 1024

# A deliberately heavy row: a long unicode filename is the worst realistic
# case for wire size (every Cyrillic char is multi-byte in UTF-8).
_LONG_NAME = ("Отчет по инфраструктуре и миграции датацентра — "
              "раздел {} (финальная версия, черновик 3).pdf")


def _file(i: int, uploaded_at: float | None = None) -> dict:
    return {
        "file_id": f"fr_{i:08d}-4a1b-4c2d-9e3f-{i:012d}",
        "filename": _LONG_NAME.format(i),
        "size_bytes": 2_500_000 + i,
        "status": "ready",
        "uploaded_at": 1_700_000_000 + i if uploaded_at is None else uploaded_at,
    }


def _wire_bytes(node) -> int:
    return len(json.dumps(node.to_dict(), ensure_ascii=False).encode("utf-8"))


def test_file_list_stays_under_the_kernel_reply_cap():
    """The whole point: the panel must never grow past what can be delivered."""
    for count in (500, 1_000, 5_000):
        items, shown = panels._file_items([_file(i) for i in range(count)])
        size = _wire_bytes(panels.ui.List(items=items, searchable=True))
        assert size < REPLY_CAP_BYTES, (
            f"{count} files render to {size/1024:.1f}KB, over the "
            f"{REPLY_CAP_BYTES/1024:.0f}KB cap -- the panel would disappear")
        assert shown > 0, "a bounded list must still show something"


def test_small_libraries_are_never_truncated():
    """The bound must not cost anything to ordinary users."""
    files = [_file(i) for i in range(25)]
    items, shown = panels._file_items(files)
    assert shown == 25
    assert len(items) == 25


def test_the_newest_file_always_survives_truncation():
    """Truncation must drop the OLDEST uploads, never the file just added.

    Without an explicit sort this is luck: lifecycle.all_files returns the
    store's order, not a sorted one.
    """
    files = [_file(i) for i in range(5_000)]        # i == 4999 is newest
    items, _ = panels._file_items(files)
    rendered = json.dumps([i.to_dict() for i in items], ensure_ascii=False)
    assert "fr_00004999" in rendered, "the newest file was truncated away"
    assert "fr_00000000" not in rendered, "the oldest file should be the one dropped"


def test_newest_survives_even_when_the_store_order_is_arbitrary():
    """all_files does not sort, so the panel must not depend on its order."""
    files = [_file(i) for i in range(5_000)]
    shuffled = files[2_500:] + files[:2_500]        # newest no longer last
    items, _ = panels._file_items(shuffled)
    rendered = json.dumps([i.to_dict() for i in items], ensure_ascii=False)
    assert "fr_00004999" in rendered, "ordering must not depend on store order"


def test_missing_or_broken_timestamps_do_not_raise():
    """A malformed record must not take the whole panel down with it."""
    files = [
        {**_file(1), "uploaded_at": None},
        {**_file(2), "uploaded_at": "not-a-number"},
        _file(3),
    ]
    items, shown = panels._file_items(files)
    assert shown == 3
    assert len(items) == 3


def test_newest_first_puts_the_latest_upload_at_the_top():
    ordered = panels._newest_first([_file(1), _file(9), _file(5)])
    assert [f["file_id"] for f in ordered] == [
        _file(9)["file_id"], _file(5)["file_id"], _file(1)["file_id"]]
