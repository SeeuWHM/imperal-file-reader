"""A file of the file bus (/v1/files: file_id = str(document_id)) is read by File Reader by its number."""
import pytest

from providers import content_ops, lifecycle


def _doc(n, status="processed", **kw):
    return {"success": True, "data": {"document_id": n, "status": status, "chunk_count": 2, "error": None,
                                      "error_code": None, "expires_at": None, **kw}}


def test_engine_number():
    assert lifecycle.engine_number("7440") == 7440
    assert lifecycle.engine_number(7440) == 7440
    assert lifecycle.engine_number(" 12 ") == 12
    for no in ("be753521-156e-461f-81a6-5704691b9e53", "", None, "0", "-3", "7a", True, "\u0661\u0662"):
        assert lifecycle.engine_number(no) is None


async def test_a_bus_number_is_adopted_once(make_ctx, resp):
    ctx = make_ctx([resp(200, _doc(7440, filename="report.pdf", mime_type="application/pdf", size_bytes=900))])
    rec = await lifecycle.find(ctx, "7440")
    assert (rec["status"], rec["document_id"], rec["filename"]) == (lifecycle.READY, 7440, "report.pdf")
    again = await lifecycle.find(ctx, "7440")          # held now: no engine call, no second record
    assert again["file_id"] == rec["file_id"]
    assert len(await lifecycle.all_files(ctx)) == 1
    assert [c[0] for c in ctx.files.calls] == ["overview"]


async def test_a_number_already_held_is_that_record(make_ctx, resp):
    ctx = make_ctx([resp(200, _doc(8))])
    first = await lifecycle.adopt_reference(ctx, "a.txt", "text/plain", 3, 8)
    assert (await lifecycle.find(ctx, 8))["file_id"] == first["file_id"]
    assert len(await lifecycle.all_files(ctx)) == 1


async def test_a_foreign_or_unknown_number_creates_nothing(make_ctx, resp):
    ctx = make_ctx([resp(404, {"error": {"message": "not found"}})])
    with pytest.raises(RuntimeError, match="not found"):
        await lifecycle.find(ctx, "999")
    assert await lifecycle.all_files(ctx) == []


async def test_an_unknown_record_id_never_asks_the_engine(make_ctx):
    ctx = make_ctx([])
    with pytest.raises(RuntimeError, match="not found"):
        await lifecycle.find(ctx, "rec-unknown")
    assert ctx.files.calls == []


async def test_file_overview_reads_a_bus_file(make_ctx, resp):
    ctx = make_ctx([resp(200, _doc(7440, filename="r.pdf")), resp(200, _doc(7440, filename="r.pdf"))])
    out = await content_ops.file_overview(ctx, ["7440"])
    assert out[0]["status"] == lifecycle.READY and out[0]["filename"] == "r.pdf"
