import json

from contextmux.claude import install as inst
from contextmux.cli import main


def test_install_and_uninstall_hooks_keeps_other_hooks(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}]},
                "model": "x",
            }
        )
    )
    inst.install_hooks(path, base="contextmux")
    inst.install_hooks(path, base="contextmux")  # idempotent
    data = json.loads(path.read_text())
    assert len(data["hooks"]["Stop"]) == 2
    assert data["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"] == (
        "contextmux hook user-prompt"
    )
    assert inst.uninstall_hooks(path)
    data = json.loads(path.read_text())
    assert data == {
        "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}]},
        "model": "x",
    }


def test_project_mcp_registration(tmp_path):
    inst.install_mcp("project", tmp_path)
    data = json.loads((tmp_path / ".mcp.json").read_text())
    assert "contextmux" in data["mcpServers"]
    inst.uninstall_mcp("project", tmp_path)
    assert json.loads((tmp_path / ".mcp.json").read_text())["mcpServers"] == {}


def test_cli_round_trip(tmp_path, capsys):
    db = str(tmp_path / "cli.db")
    base = ["--db", db, "--space", "demo", "--conversation", "c1"]
    main([*base, "remember", "--kind", "decision", "Use", "SQLite", "for", "the", "todo", "app"])
    main([*base, "recall", "todo", "database"])
    assert "SQLite" in capsys.readouterr().out
    main([*base, "pin", "--project", "Always", "use", "uv"])
    main([*base, "pins"])
    assert "Always use uv" in capsys.readouterr().out
    main([*base, "status"])
    assert "space:    demo" in capsys.readouterr().out


def _fill(db, space, conv="c1"):
    base = ["--db", str(db), "--space", space, "--conversation", conv]
    main([*base, "remember", "--kind", "decision", "Use", "SQLite", "for", "the", "todo", "app"])
    main([*base, "remember", "Zayd", "prefers", "Postgres"])
    main([*base, "pin", "--project", "Always", "use", "uv"])
    return base


def test_export_then_import_restores_notes_and_pins(tmp_path, capsys):
    src = _fill(tmp_path / "a.db", "demo")
    dump = tmp_path / "dump.json"
    main([*src, "export", "-o", str(dump)])
    capsys.readouterr()

    dst = ["--db", str(tmp_path / "b.db"), "--space", "other", "--conversation", "c9"]
    main([*dst, "import", str(dump)])
    first = capsys.readouterr().out
    assert "Added 2 notes and 1 pins to space other; skipped 0 duplicates" in first
    main([*dst, "recall", "todo", "database"])
    assert "SQLite" in capsys.readouterr().out
    main([*dst, "pins"])
    assert "Always use uv" in capsys.readouterr().out

    # Importing the same file again changes nothing.
    main([*dst, "import", str(dump)])
    again = capsys.readouterr().out
    assert "Added 0 notes and 0 pins" in again
    assert "skipped 3 duplicates" in again


def test_import_dry_run_writes_nothing(tmp_path, capsys):
    src = _fill(tmp_path / "a.db", "demo")
    dump = tmp_path / "dump.json"
    main([*src, "export", "-o", str(dump)])
    capsys.readouterr()
    dst = ["--db", str(tmp_path / "b.db"), "--space", "x", "--conversation", "c2"]
    main([*dst, "import", "--dry-run", str(dump)])
    assert "Would add 2 notes and 1 pins" in capsys.readouterr().out
    main([*dst, "recall", "SQLite"])
    assert "Nothing relevant." in capsys.readouterr().out


def test_import_skips_invalid_entries_and_rejects_non_exports(tmp_path, capsys):
    import pytest

    dst = ["--db", str(tmp_path / "c.db"), "--space", "x", "--conversation", "c3"]
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(
            {
                "notes": [{"text": "ok", "kind": "fact"}, {"text": "", "kind": "fact"}, 7],
                "pins": [{"text": "keep me"}, {"nope": 1}],
            }
        )
    )
    main([*dst, "import", str(bad)])
    out = capsys.readouterr().out
    assert "Added 1 notes and 1 pins" in out and "2 invalid" not in out and "and 3 invalid" in out

    bad.write_text("[1, 2]")
    with pytest.raises(SystemExit):
        main([*dst, "import", str(bad)])
    bad.write_text("not json")
    with pytest.raises(SystemExit):
        main([*dst, "import", str(bad)])
