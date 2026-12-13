"""Upload items are read by the SDK's one file-argument reader (imperal_sdk.files)."""
import base64

import pytest

from handlers_upload import _decode_one, _engine_ref


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def test_panel_item_shape():
    assert _decode_one({"data_base64": _b64(b"hi"), "name": "a.txt", "mime_type": "text/plain",
                        "size": 2}) == ("a.txt", "text/plain", b"hi")


def test_bare_string_and_data_uri():
    assert _decode_one(_b64(b"x")) == ("file", "application/octet-stream", b"x")
    assert _decode_one("data:image/png;base64," + _b64(b"p")) == ("file", "image/png", b"p")


def test_type_key_and_filename_spelling():
    assert _decode_one({"data": _b64(b"a"), "filename": "b.csv", "type": "text/csv"}) == (
        "b.csv", "text/csv", b"a")


@pytest.mark.parametrize("raw", [7, {"name": "x"}, {"data_base64": "!!"}])
def test_unreadable_items_raise(raw):
    with pytest.raises(ValueError):
        _decode_one(raw)


def test_engine_reference():
    ref = _engine_ref({"document_id": 7, "content_hash": "h", "name": "a.pdf", "size": 3})
    assert (ref.document_id, ref.sha256, ref.name, ref.size) == (7, "h", "a.pdf", 3)
    assert _engine_ref({"document_id": 7, "data_base64": "QQ=="}) is None     # bytes win
    assert _engine_ref({"file_id": "rec-1"}) is None                          # a record id is not adoptable
    assert _engine_ref({"name": "a.pdf"}) is None
    assert _engine_ref("QQ==") is None
