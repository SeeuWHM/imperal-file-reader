"""Ordering of the file list — which files Webbee can actually SEE.

Why this is a contract and not a cosmetic detail: skeleton.py publishes only
the first few records as `recent_files`, and that block is often the ONLY
thing the brain knows about uploaded files. So the order of all_files()
silently decides visibility.

What actually broke (2026-08-23): all_files() returned raw store order and
the dedup path handed back an existing record untouched. A JPEG the user
attached in the composer had been uploaded weeks earlier, so it kept its old
timestamp AND sat ninth in insertion order — outside the published window.
Webbee never saw it, answered about a PDF from an earlier turn instead, and
looked like it was ignoring the user.

Two halves, pinned separately because they fail independently:
  * all_files() sorts newest-first;
  * re-attaching a known file refreshes uploaded_at, so dedup cannot make a
    just-attached file look old.
"""
from __future__ import annotations

import ast
import pathlib

import pytest

from providers import lifecycle

UPLOAD = pathlib.Path(__file__).resolve().parent.parent / "handlers_upload.py"


@pytest.mark.asyncio
async def test_all_files_returns_newest_first(make_ctx):
    ctx = make_ctx()
    ctx.store.seed(lifecycle.FILES_COLLECTION, [
        {"filename": "old.txt", "uploaded_at": 1000.0, "status": lifecycle.READY},
        {"filename": "newest.txt", "uploaded_at": 3000.0, "status": lifecycle.READY},
        {"filename": "middle.txt", "uploaded_at": 2000.0, "status": lifecycle.READY},
    ])
    names = [f["filename"] for f in await lifecycle.all_files(ctx)]
    assert names == ["newest.txt", "middle.txt", "old.txt"], (
        "all_files must be newest-first: the skeleton publishes only the first "
        f"few and they become Webbee's whole view of the library. Got {names}"
    )


@pytest.mark.asyncio
async def test_a_record_without_a_timestamp_sorts_last_and_does_not_explode(make_ctx):
    """Legacy rows predate uploaded_at. They must sink, not raise — an
    exception here would take out the skeleton for the whole account."""
    ctx = make_ctx()
    ctx.store.seed(lifecycle.FILES_COLLECTION, [
        {"filename": "legacy.txt", "status": lifecycle.READY},          # no uploaded_at
        {"filename": "dated.txt", "uploaded_at": 5.0, "status": lifecycle.READY},
    ])
    names = [f["filename"] for f in await lifecycle.all_files(ctx)]
    assert names == ["dated.txt", "legacy.txt"], names


@pytest.mark.asyncio
async def test_a_freshly_created_record_outranks_older_ones(make_ctx):
    """End-to-end through the real creation path: what create_pending stamps
    must be what the ordering reads. A rename of the field on one side only
    would leave every new file sorting as epoch-zero — invisible."""
    ctx = make_ctx()
    ctx.store.seed(lifecycle.FILES_COLLECTION, [
        {"filename": "ancient.txt", "uploaded_at": 1.0, "status": lifecycle.READY},
    ])
    await lifecycle.create_pending(ctx, "just-now.png", "image/png", 10)
    assert (await lifecycle.all_files(ctx))[0]["filename"] == "just-now.png"


def test_dedup_refreshes_the_timestamp_of_a_reattached_file():
    """Source-pinned: handlers_upload imports the SDK, absent in this env
    (same reason test_skeleton_contract.py parses instead of importing).

    The dedup branch returns an EXISTING record for a re-attached file. If it
    leaves uploaded_at alone, sorting cannot save it: the file the user just
    attached still looks weeks old and stays outside the published window.
    """
    tree = ast.parse(UPLOAD.read_text(encoding="utf-8"))
    bumps = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "attr", "") == "set_fields"
        and any(kw.arg == "uploaded_at" for kw in node.keywords)
    ]
    assert bumps, (
        "the dedup path must refresh uploaded_at on the existing record — "
        "otherwise re-attaching a known file leaves it buried and Webbee "
        "answers about some other file entirely"
    )
