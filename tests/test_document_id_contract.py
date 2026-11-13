"""document_id must reach the CALLER, not just the skeleton.

file_id and document_id are different key spaces: file_id addresses this
extension's record, document_id addresses the bytes the engine stores. The
gateway inflates a {document_id: N} reference into real bytes on the way into
ANY extension, which is how a file gets placed into a task, an envelope or a
post without the brain ever carrying base64.

What was missing (2026-08-23): skeleton.py carried document_id -- pinned in
test_skeleton_contract.py -- but list_files and receive_files did NOT. A
caller working through the tools (the terminal, an automation, another app)
could upload a file and list it, and still be unable to place it anywhere: it
had no way to learn the engine id. Hand a sink a file_id and it fetches
nothing, producing an EMPTY attachment with no error at all.

Pinned on the SCHEMA and on the builders, because both halves fail
independently: a field nobody fills is as useless as a field that isn't
declared.
"""
from __future__ import annotations

import pytest

from schemas_sdl import FileItem, ReceivedFile, build_file_list, build_receive_result


def test_file_item_declares_document_id():
    assert "document_id" in FileItem.model_fields, (
        "FileItem must declare document_id: without it list_files cannot tell "
        "a caller which engine document a file is, and the file can be read "
        "but never placed into another extension."
    )


def test_received_file_declares_document_id():
    assert "document_id" in ReceivedFile.model_fields, (
        "ReceivedFile must declare document_id: the sentence after an upload "
        "is 'now put it in that task', and the uploader should not have to "
        "list files again to learn the id of the file it just sent."
    )


def test_list_files_carries_the_engine_id_through():
    out = build_file_list([
        {"file_id": "f1", "filename": "a.pdf", "document_id": 4242,
         "status": "ready", "chunk_count": 3},
    ])
    assert out.items[0].document_id == 4242, (
        "build_file_item must copy document_id from the record; declaring the "
        "field and never filling it is the same bug wearing a hat."
    )


def test_receive_files_returns_the_engine_id_of_what_it_just_stored():
    out = build_receive_result(
        [{"file_id": "f9", "filename": "shot.png", "document_id": 77,
          "size_bytes": 1234, "status": "ready"}],
        [],
    )
    assert out.items[0].document_id == 77, (
        "build_receive_result must return document_id so the caller can place "
        "the file immediately, in the same breath as uploading it."
    )


@pytest.mark.parametrize("builder,record", [
    (build_file_list, {"file_id": "f1", "filename": "legacy.txt", "status": "ready"}),
    (build_receive_result, {"file_id": "f2", "filename": "legacy2.txt", "status": "ready"}),
])
def test_a_record_without_an_engine_id_does_not_explode(builder, record):
    """Records predating the field, or still pending ingest, have no
    document_id yet. That is a normal state -- not ready to place, but
    perfectly listable -- and must degrade to None instead of raising."""
    out = builder([record], []) if builder is build_receive_result else builder([record])
    assert out.items[0].document_id is None


# ── 2026-11-13 (imperal-mcp field test): upload_file returned document_id null -- the HANDLER never put it in the
#    entries it built; the builder test above fed a hand-made dict that already had it ──

@pytest.mark.asyncio
@pytest.mark.parametrize("held", [False, True])
async def test_receive_files_handler_returns_document_id_fresh_and_dedup(make_ctx, monkeypatch, held):
    import base64
    import hashlib
    import handlers_upload as hu
    from schemas import ReceiveFilesParams
    body = b"hello world"
    h = hashlib.sha256(body).hexdigest()
    recs = [{"file_id": "f-old", "content_hash": h, "status": hu.lifecycle.READY, "document_id": 55,
             "size_bytes": len(body)}] if held else []

    async def all_files(ctx):
        return recs

    async def set_fields(ctx, rec, **kw):
        return rec

    async def check_quota(ctx, n, size):
        return None

    async def ingest_now(ctx, fn, mime, content, content_hash=None):
        return {"file_id": "f-new", "document_id": 77, "status": "indexing"}
    for name, fn in (("all_files", all_files), ("set_fields", set_fields), ("check_quota", check_quota),
                     ("ingest_now", ingest_now)):
        monkeypatch.setattr(hu.lifecycle, name, fn)
    item = {"data_base64": base64.b64encode(body).decode(), "name": "a.txt", "mime_type": "text/plain",
            "size": len(body)}
    res = await hu.fn_receive_files(make_ctx(), ReceiveFilesParams(files=[item]))
    data = res.data if not hasattr(res.data, "model_dump") else res.data.model_dump()
    first = data["items"][0]
    assert first["document_id"] == (55 if held else 77)
