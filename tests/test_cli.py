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
