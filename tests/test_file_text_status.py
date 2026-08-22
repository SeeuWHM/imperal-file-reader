"""FileText must report its READ STATE as a field, not as prose in `body`.

A not-yet-extracted file used to come back with `body` set to the human
sentence "(preparing - indexing in progress, ask again in a moment)" and NO
status anywhere in the response. Every consumer -- the panel, Telegram, the
terminal agent -- then had to infer the state by pattern-matching English,
and a caller that reasonably trusted `body` reported "no readable text"
about a file that was seconds away from being perfectly readable.

These tests pin the contract: machine state travels in `status`.
"""
from schemas_sdl import build_file_text


def test_preparing_is_reported_as_status_not_only_as_prose():
    ft = build_file_text({"file_id": "f1", "filename": "a.pdf", "status": "preparing"})
    assert ft.status == "preparing", "state must be machine-readable"


def test_error_and_expired_keep_their_state():
    for st in ("error", "expired"):
        ft = build_file_text({"file_id": "f1", "status": st, "message": "boom"})
        assert ft.status == st


def test_a_normal_read_is_ok_and_carries_the_text():
    ft = build_file_text({"file_id": "f1", "filename": "a.docx", "text": "REAL TEXT",
                          "returned_chars": 9, "total_chars": 9})
    assert ft.status == "ok"
    assert ft.body == "REAL TEXT"


def test_status_defaults_to_ok_when_the_engine_says_nothing():
    """Absent status means a plain successful read -- never None-as-unknown."""
    ft = build_file_text({"file_id": "f1", "text": "hi"})
    assert ft.status == "ok"


def test_preparing_body_stays_human_readable_too():
    """The friendly sentence is still useful for a human surface; it just is
    no longer the ONLY way to learn the state."""
    ft = build_file_text({"file_id": "f1", "status": "preparing"})
    assert "preparing" in ft.body.lower()
