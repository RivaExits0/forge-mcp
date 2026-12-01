"""Security regression tests: workspace names, archives, snapshots."""

from __future__ import annotations

import io
import json
import os
import tarfile
import zipfile

import pytest

from forge_mcp import server
from forge_mcp.core.snapshot import list_snapshots, restore_snapshot, take_snapshot
from forge_mcp.core.workspace import WorkspaceManager, validate_workspace_name
from forge_mcp.modules.archives import unpack_archive


@pytest.mark.parametrize("name", [
    "", ".", "..", "../evil", "/tmp/evil", "a/b", "a\\b", "CON", "com1.txt",
])
def test_workspace_names_reject_traversal(tmp_path, name):
    wm = WorkspaceManager(root=str(tmp_path / "root"))
    with pytest.raises(ValueError):
        wm.create(name)
    with pytest.raises(ValueError):
        validate_workspace_name(name)


@pytest.mark.parametrize("name", ["g1", "mygame_v1", "game.v2", "A-1"])
def test_workspace_names_accept_safe_values(tmp_path, name):
    wm = WorkspaceManager(root=str(tmp_path / "root"))
    ws = wm.create(name)
    assert os.path.isdir(ws.dir)
    assert os.path.dirname(ws.dir) == os.path.realpath(str(tmp_path / "root"))


def _tar_with(tmp_path, member_name: str, payload: bytes = b"pwned") -> str:
    path = tmp_path / "evil.tar"
    info = tarfile.TarInfo(member_name)
    info.size = len(payload)
    with tarfile.open(path, "w") as t:
        t.addfile(info, io.BytesIO(payload))
    return str(path)


def _tar_with_symlink(tmp_path) -> str:
    path = tmp_path / "link.tar"
    info = tarfile.TarInfo("link")
    info.type = tarfile.SYMTYPE
    info.linkname = "/etc/passwd"
    with tarfile.open(path, "w") as t:
        t.addfile(info)
    return str(path)


def test_tar_slip_is_rejected(tmp_path):
    archive = _tar_with(tmp_path, "../escape.txt")
    out = tmp_path / "out"
    res = unpack_archive(archive, str(out))
    assert res["ok"] is False
    assert not (tmp_path / "escape.txt").exists()


def test_tar_symlink_is_rejected(tmp_path):
    archive = _tar_with_symlink(tmp_path)
    res = unpack_archive(archive, str(tmp_path / "out"))
    assert res["ok"] is False
    assert not os.path.lexists(tmp_path / "out" / "link")


def test_zip_slip_is_rejected(tmp_path):
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("../escape.txt", b"pwned")
    res = unpack_archive(str(archive), str(tmp_path / "out"))
    assert res["ok"] is False
    assert not (tmp_path / "escape.txt").exists()


def test_safe_archives_still_extract(tmp_path):
    tar_path = tmp_path / "good.tar"
    with tarfile.open(tar_path, "w") as t:
        data = b"hello"
        info = tarfile.TarInfo("nested/hello.txt")
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))
    res = unpack_archive(str(tar_path), str(tmp_path / "out"))
    assert res["ok"] is True
    assert (tmp_path / "out" / "nested" / "hello.txt").read_bytes() == b"hello"

    zip_path = tmp_path / "good.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr("nested/hello.txt", b"world")
    res = unpack_archive(str(zip_path), str(tmp_path / "out2"))
    assert res["ok"] is True
    assert (tmp_path / "out2" / "nested" / "hello.txt").read_bytes() == b"world"


def test_snapshot_of_created_file_is_removed_on_undo(tmp_path):
    wm = WorkspaceManager(root=str(tmp_path / "root"))
    ws = wm.create("g")
    target = tmp_path / "root" / "g" / "new.bin"
    sid = take_snapshot(ws.dir, str(target), reason="create", allow_missing=True)
    target.write_bytes(b"created")
    assert target.is_file()
    restore_snapshot(ws.dir, sid)
    assert not target.exists()


def test_snapshot_id_cannot_escape_snapshot_directory(tmp_path):
    wm = WorkspaceManager(root=str(tmp_path / "root"))
    ws = wm.create("g")
    outside_meta = tmp_path / "outside-meta.json"
    outside_meta.write_text(json.dumps({"target": str(tmp_path / "victim")}))

    with pytest.raises(ValueError):
        restore_snapshot(ws.dir, "../outside-meta.json")
    assert outside_meta.exists()


def test_write_template_takes_snapshot_and_undoes(tmp_path, monkeypatch):
    root = str(tmp_path / "root")
    monkeypatch.setattr(server, "MANAGER", WorkspaceManager(root=root))
    monkeypatch.setitem(server.STATE, "game", "g")
    server.open_game("g")
    out = tmp_path / "out.ksy"
    out.write_text("old-content")
    res = json.loads(server.edit("format", "write_template", {
        "format": "ksy",
        "schema": {"fields": []},
        "out_path": str(out),
    }))
    assert "error" not in res
    snapshots = list_snapshots(os.path.join(root, "g"))
    assert any(s.get("target") == str(out.resolve()) for s in snapshots)
    undone = json.loads(server.undo())
    assert "restored" in undone
    assert out.read_text() == "old-content"


def test_open_game_rejects_workspace_traversal(tmp_path, monkeypatch):
    root = tmp_path / "root"
    monkeypatch.setattr(server, "MANAGER", WorkspaceManager(root=str(root)))
    monkeypatch.setitem(server.STATE, "game", None)
    result = server.open_game("../escape")
    assert "error" in result
    assert not (tmp_path / "escape").exists()


def test_undo_removes_newly_created_file(tmp_path, monkeypatch):
    root = tmp_path / "root"
    monkeypatch.setattr(server, "MANAGER", WorkspaceManager(root=str(root)))
    monkeypatch.setitem(server.STATE, "game", "g")
    server.open_game("g")
    out = tmp_path / "new.ksy"
    assert not out.exists()
    res = json.loads(server.edit("format", "write_template", {
        "format": "ksy",
        "schema": {"fields": []},
        "out_path": str(out),
    }))
    assert "error" not in res, res
    assert out.exists()
    undone = json.loads(server.undo())
    assert undone.get("removed") is True, undone
    assert not out.exists()


def test_diagnose_dispatch_uses_module_not_itself(tmp_path, monkeypatch):
    """The MCP tool named `diagnose` must call the diagnose module."""
    monkeypatch.setattr(server, "MANAGER", WorkspaceManager(root=str(tmp_path / "root")))
    monkeypatch.setitem(server.STATE, "game", "g")
    server.open_game("g")
    log = tmp_path / "crash.log"
    log.write_text("Exception: access violation\nat Game.dll+0x1234\n", encoding="utf-8")
    res = json.loads(server.diagnose("diagnose", "parse_crash_log", {"path": str(log)}))
    assert "error" not in res, res
    assert res["exceptions"], res
    assert "Game.dll" in res["modules"], res
