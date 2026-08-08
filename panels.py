"""File Reader · panel (right slot).

A dropzone on top (ui.FileUpload → receive_files) and, below it, the list of
uploaded files with their indexing status and a per-file Remove action.

max_size_mb note: the ENGINE handles very large files (500MB proven, RAM-zero),
but an uploaded file travels to receive_files as base64 THROUGH the kernel
tool-call (a Temporal payload path with size limits — extension-plan §0.3), so
the dropzone cap is deliberately conservative until a live upload confirms how
large a file that path tolerates. This is the real limiter, not the engine.
"""
from __future__ import annotations

import json
import logging

from imperal_sdk import ui

from app import ext
from providers import lifecycle

log = logging.getLogger("file_reader")

# Colours the panel uses (green/red/orange/blue) — safe across light/dark themes.
_STATUS_COLOR = {"ready": "green", "failed": "red", "expired": "orange"}

# Conservative front-line cap for the base64-through-kernel upload path (see
# module docstring). lifecycle.MAX_SINGLE_FILE_BYTES is a higher backstop.
_DROPZONE_MAX_MB = 25

# Panel reply budget — I7.
#
# The kernel caps a fast-RPC reply at 256KB (REPLY_PAYLOAD_MAX_BYTES in
# imperal_kernel/rpc/stream_consumer.py). Past that the reply is NOT trimmed:
# it is REPLACED by a typed error carrying no ui, so the panel host marks the
# slot missing and renders nothing for it -- not even a spinner. The panel
# would simply DISAPPEAR (this is exactly how the automations sidebar died at
# ~70 rules, v1.10.3).
#
# A file row costs ~520B on the wire, so an unbounded list crossed the cap at
# ~500 files. This budget bounds the rendered list so the reply stays well
# inside the cap at ANY file count; the remainder is disclosed in the panel.
_FILE_ITEM_BUDGET_BYTES = 120_000


def _human_size(size_bytes) -> str:
    try:
        n = float(size_bytes or 0)
    except (TypeError, ValueError):
        return ""
    if n <= 0:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _newest_first(files: list[dict]) -> list[dict]:
    """Order files newest-first by ``uploaded_at`` (epoch seconds).

    ``lifecycle.all_files`` returns whatever order the store yields -- it does
    not sort. Ordering here is what makes the byte budget SAFE: truncation
    then drops the OLDEST uploads, never the file the user just dropped in.
    Records with a missing/unparsable timestamp sort last rather than raising.
    """
    def key(f: dict) -> float:
        try:
            return float(f.get("uploaded_at") or 0)
        except (TypeError, ValueError):
            return 0.0
    return sorted(files, key=key, reverse=True)


def _file_items(files: list[dict]) -> tuple[list, int]:
    """Build the file rows, bounded by a byte budget — I7.

    Returns ``(items, shown)``. Files are rendered NEWEST FIRST, so when the
    budget truncates, what falls off the end is the oldest uploads: the ones
    a user is least likely to be looking for. Rows are measured as they are
    built rather than assumed, so the bound holds for any filename length.
    """
    items: list = []
    used = 0
    for f in _newest_first(files):
        name = f.get("filename") or "?"
        status = f.get("status") or "pending"
        subtitle = " · ".join(p for p in (_human_size(f.get("size_bytes")), status) if p)
        item = ui.ListItem(
            id=f["file_id"], title=name, subtitle=subtitle,
            badge=ui.Badge(status, color=_STATUS_COLOR.get(status, "blue")),
            actions=[{"label": "Remove", "icon": "Trash2",
                      "on_click": ui.Call("forget_files", file_ids=[f["file_id"]])}],
        )
        try:
            cost = len(json.dumps(item.to_dict(), ensure_ascii=False).encode("utf-8"))
        except (TypeError, ValueError):
            cost = 600  # unmeasurable row: assume a typical one
        if items and used + cost > _FILE_ITEM_BUDGET_BYTES:
            break
        items.append(item)
        used += cost
    return items, len(items)


@ext.panel("file_reader_files", slot="right", title="File Reader", icon="FileText")
async def build_file_reader_panel(ctx, **kwargs) -> ui.UINode:
    try:
        await lifecycle.reconcile_pending(ctx)
        files = await lifecycle.all_files(ctx)
    except Exception as exc:  # noqa: BLE001
        log.error(f"file_reader panel error: {exc}")
        return ui.Stack([
            ui.Header(text="File Reader", level=3),
            ui.Alert(message=f"Error loading panel: {exc}", type="error"),
        ], gap=2)

    if files:
        items, shown = _file_items(files)
        hidden = len(files) - shown
        if hidden > 0:
            # Say it plainly rather than silently dropping rows. Newest files
            # are rendered first, so what is hidden is the oldest uploads --
            # and they remain fully searchable and readable by tool call.
            files_block = ui.Stack([
                ui.List(items=items, searchable=True),
                ui.Text(f"Showing the {shown} newest of {len(files)} files. "
                        f"The other {hidden} are still indexed — ask Webby to search them.",
                        variant="caption"),
            ], gap=1)
        else:
            files_block = ui.List(items=items, searchable=True)
    else:
        files_block = ui.Empty(
            message="No files yet — drop files above to have Webby read them", icon="FileText")

    return ui.Stack([
        ui.Header(text="File Reader", level=3),
        ui.Text("Drop files here and Webby will read and search them. Uploading a file indexes it — "
                "no command needed.", variant="caption"),
        # Futuristic ui.FileUpload props (variant/show_previews/title/hint) need
        # SDK 5.9.11 — but the Dev-Portal deploy validator still runs an older
        # SDK and rejects them. The primary upload UX is the composer paperclip
        # (native), so this secondary panel dropzone stays on the plain, always-
        # valid props; the @imperal/ui-kit renderer gives it a good default look.
        ui.FileUpload(multiple=True, max_size_mb=_DROPZONE_MAX_MB, accept="*",
                      on_upload=ui.Call("receive_files")),
        ui.Divider(),
        ui.Text("Your files", variant="caption"),
        files_block,
    ], gap=2, className="pb-4")
