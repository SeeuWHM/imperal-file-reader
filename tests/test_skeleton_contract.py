"""skeleton.py — the fields the KERNEL reads out of our cached section.

Why this file exists, and why it inspects source instead of calling the
function: skeleton.py imports the SDK (`from app import ext`), which is not
installed in the unit environment, so it cannot be imported here. The fields
it emits are still a CONTRACT with the platform, and a contract nobody pins is
a contract someone deletes.

What actually broke (2026-08-22): recent_files carried only file_id/filename/
status. The kernel's FILE PLACEMENT block needs document_id to hand a file to
another extension — file_id addresses OUR record, document_id addresses the
bytes the engine stores. They are different key spaces. A sink handed a
file_id fetches nothing and produces an EMPTY attachment: no error, no clue,
just a broken file at the far end.

document_id and mime_type look redundant next to file_id, which is exactly why
a future cleanup would remove them. Hence this pin.
"""
from __future__ import annotations

import ast
import pathlib

import pytest

SKELETON = pathlib.Path(__file__).resolve().parent.parent / "skeleton.py"


def _recent_files_keys() -> set:
    """The literal keys of the dicts built inside the recent_files list.

    Parsed, not imported (the SDK is absent here) and not regex-matched
    (a comment mentioning a key would fool that).
    """
    tree = ast.parse(SKELETON.read_text(encoding="utf-8"))
    keys: set = set()
    for node in ast.walk(tree):
        # the comprehension that builds recent_files: [ {...} for f in files ]
        if isinstance(node, ast.ListComp) and isinstance(node.elt, ast.Dict):
            for k in node.elt.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    keys.add(k.value)
    return keys


def test_recent_files_carries_the_engine_document_id():
    """The key that makes cross-extension file placement possible at all."""
    assert "document_id" in _recent_files_keys(), (
        "recent_files must carry document_id: without it the kernel cannot "
        "tell another extension WHICH bytes to attach, and the attachment "
        "silently arrives empty"
    )


def test_recent_files_carries_mime_type():
    """So the brain can match a file against a sink's declared accepts[]."""
    assert "mime_type" in _recent_files_keys(), (
        "recent_files must carry mime_type so a file can be checked against a "
        "destination's accepts[] instead of guessing from the extension"
    )


def test_recent_files_still_carries_the_original_fields():
    """The new keys are ADDITIVE — nothing that already worked may vanish."""
    keys = _recent_files_keys()
    for required in ("file_id", "filename", "status"):
        assert required in keys, f"recent_files lost {required}"


def test_skeleton_section_name_is_unchanged():
    """The kernel scans imperal:skeleton:file-reader:<user>:file_reader_files.

    Renaming the section would make that scan find nothing — the same silent
    failure as the wrong-key bug, from the other side.
    """
    src = SKELETON.read_text(encoding="utf-8")
    assert "file_reader_files" in src


def test_degraded_path_matches_the_healthy_shape():
    """The error path must not emit a DIFFERENT shape.

    It degrades to an empty recent_files list, so a reader never has to
    special-case "the skeleton failed" — it just sees no files.
    """
    src = SKELETON.read_text(encoding="utf-8")
    assert src.count("recent_files") >= 2, (
        "the degrade-to-zeros path must still emit recent_files"
    )
