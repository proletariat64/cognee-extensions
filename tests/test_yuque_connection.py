import sys

from cognee_yuque_connector.client import YuqueCLI


def test_connection_lists_personal_and_team_repositories_across_pages(tmp_path):
    cli = tmp_path / "yuque"
    cli.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        "args = sys.argv[1:]\n"
        "assert args.pop() == '--json'\n"
        "if args == ['whoami']:\n"
        "    result = {'id': 19, 'name': 'Test author'}\n"
        "else:\n"
        "    _, _, _, scope, _, offset, _, limit = args\n"
        "    assert int(limit) > 0\n"
        "    rows = {'User': [(1, 'Design')], 'Group': [(1, 'Design'), (2, 'Team')]}\n"
        "    result = [{'id': n, 'name': name, 'namespace': 'owner/' + name.lower()}\n"
        "              for n, name in rows[scope][int(offset):int(offset)+1]]\n"
        "print(json.dumps(result))\n"
    )
    cli.chmod(0o755)
    client = YuqueCLI(str(cli))
    assert client.identity().id == "19"
    assert [(r.id, r.name, r.namespace) for r in client.repositories()] == [
        ("1", "Design", "owner/design"),
        ("2", "Team", "owner/team"),
    ]


def test_expired_authorization_shows_recovery_command(tmp_path):
    import pytest
    from cognee_yuque_connector.client import AuthorizationRequired

    cli = tmp_path / "yuque"
    cli.write_text(f"#!{sys.executable}\nimport sys\nsys.exit(3)")
    cli.chmod(0o755)
    with pytest.raises(AuthorizationRequired, match="yuque --force whoami"):
        YuqueCLI(str(cli)).identity()


def test_noninteractive_cli_auth_prompt_returns_action_and_keeps_url_private(
    monkeypatch,
):
    import subprocess

    import pytest
    from cognee_yuque_connector.client import AuthorizationRequired

    def pending(*args, **kwargs):
        raise subprocess.TimeoutExpired(
            args[0], 15, stderr=b"Open this URL to authenticate: private-device-url"
        )

    monkeypatch.setattr(subprocess, "run", pending)
    with pytest.raises(AuthorizationRequired, match="yuque --force whoami") as error:
        YuqueCLI().identity()
    assert "private-device-url" not in str(error.value)
