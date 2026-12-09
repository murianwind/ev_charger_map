"""combined-stack/write_cron_env.sh(크론 환경변수 파일 만들기) 시나리오의 스텝."""
import os
import subprocess
import types

import pytest
from pytest_bdd import given, parsers, then, when

from support import REPO_ROOT, run_shell

SCRIPT = REPO_ROOT / "combined-stack" / "write_cron_env.sh"
TOKEN = "TOKEN-SECRET-789"
VALUES = {
    "ACCESS_TOKEN": TOKEN,
    "REPO_URL": "https://github.com/example/repo",
    "RUNNER_NAME": "test-runner",
    "DISCORD_WEBHOOK_URL": "",
}


@pytest.fixture
def cron_env(tmp_path):
    return types.SimpleNamespace(
        path=tmp_path / "etc" / "environment", env=dict(VALUES), result=None, creation_mode=None, empty=None
    )


def _mode(path):
    return oct(os.stat(path).st_mode & 0o777)


@given("ACCESS_TOKEN, REPO_URL, RUNNER_NAME이 설정되어 있다")
def required_variables_set(cron_env):
    cron_env.env.update({k: VALUES[k] for k in ("ACCESS_TOKEN", "REPO_URL", "RUNNER_NAME")})


@given("DISCORD_WEBHOOK_URL이 설정되어 있다")
def webhook_set(cron_env):
    cron_env.env["DISCORD_WEBHOOK_URL"] = "https://discord.example.com/api/webhooks/123/ABC-def"


@given(parsers.parse("{name}가 비어 있다"))
def variable_empty(cron_env, name):
    cron_env.env[name] = ""
    cron_env.empty = name


@given("크론 환경변수 파일이 권한 644로 이미 있다")
def loose_file_exists(cron_env):
    cron_env.path.parent.mkdir(parents=True, exist_ok=True)
    cron_env.path.write_text("OLD=1\n", encoding="utf-8")
    cron_env.path.chmod(0o644)


@when("크론 환경변수 파일을 만들면")
def write_env_file(cron_env):
    cron_env.path.parent.mkdir(parents=True, exist_ok=True)
    cron_env.result = run_shell(SCRIPT, str(cron_env.path), env=cron_env.env)


@when("파일을 만드는 순간의 권한을 기록하며 크론 환경변수 파일을 만들면")
def write_env_file_recording_creation_mode(cron_env, tmp_path):
    """스크립트가 파일을 열어 내용을 쓰는 첫 순간의 권한을 본다.

    만든 뒤에 chmod하면 그 사이에 다른 사용자가 읽을 수 있다. BASH_ENV로 `chmod`를 가로채
    호출 시점의 파일 권한을 기록해(= chmod 직전의 권한) 만들 때부터 막혀 있었는지 확인한다.
    """
    cron_env.path.parent.mkdir(parents=True, exist_ok=True)
    log = tmp_path / "mode_before_chmod.txt"
    hook = tmp_path / "chmod_hook.sh"
    hook.write_text(
        f'chmod() {{ stat -c %a "${{@: -1}}" >> "{log}"; command chmod "$@"; }}\n', encoding="utf-8"
    )
    env = {**cron_env.env, "BASH_ENV": str(hook)}
    cron_env.result = run_shell(SCRIPT, str(cron_env.path), env=env)
    cron_env.creation_mode = log.read_text(encoding="utf-8").split() if log.exists() else []


@then(parsers.parse("크론 환경변수 파일의 권한은 {mode}이다"))
def file_mode_is(cron_env, mode):
    assert cron_env.result.returncode == 0, cron_env.result.stderr
    assert _mode(cron_env.path) == f"0o{mode}"


@then(parsers.parse("만들어진 순간의 권한은 {mode}이다"))
def creation_mode_is(cron_env, mode):
    # chmod를 부르기 직전(= 파일을 만들고 내용을 쓴 직후)의 권한이 이미 600이어야 한다.
    assert cron_env.creation_mode == [mode], cron_env.creation_mode


@then("크론 환경변수 파일에 ACCESS_TOKEN, REPO_URL, RUNNER_NAME이 들어 있다")
def file_has_variables(cron_env):
    lines = cron_env.path.read_text(encoding="utf-8").splitlines()
    for name in ("ACCESS_TOKEN", "REPO_URL", "RUNNER_NAME"):
        assert f"{name}={VALUES[name]}" in lines


@then("셸이 그 파일을 읽으면 네 변수가 모두 복원된다")
def shell_restores_variables(cron_env):
    # cron 줄이 하는 것과 같다: `. /etc/environment` 한 뒤 변수를 쓴다.
    out = subprocess.run(
        ["bash", "-c", '. "$1"; echo "$ACCESS_TOKEN|$REPO_URL|$RUNNER_NAME|$DISCORD_WEBHOOK_URL"', "_", str(cron_env.path)],
        capture_output=True, text=True, check=True, env={"PATH": os.environ["PATH"]},
    ).stdout.strip()
    assert out == f"{TOKEN}|{VALUES['REPO_URL']}|{VALUES['RUNNER_NAME']}|https://discord.example.com/api/webhooks/123/ABC-def"


@then("크론 환경변수 스크립트는 실패로 끝난다")
def script_failed(cron_env):
    assert cron_env.result.returncode != 0
    # 스크립트가 없어서 실패한 것과 구분하려고, 비어 있는 변수 이름을 알려 주는지까지 본다.
    assert cron_env.empty in cron_env.result.stderr, cron_env.result.stderr


@then("크론 환경변수 파일은 만들어지지 않았다")
def file_not_created(cron_env):
    assert not cron_env.path.exists()
