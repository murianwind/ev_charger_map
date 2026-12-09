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
        path=tmp_path / "etc" / "environment", env=dict(VALUES), result=None, move_states=None, empty=None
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


OLD_TOKEN = "OLD-TOKEN-111"


@given("크론 환경변수 파일이 권한 644로 이전 토큰과 함께 이미 있다")
def loose_file_exists(cron_env):
    cron_env.path.parent.mkdir(parents=True, exist_ok=True)
    cron_env.path.write_text(f"ACCESS_TOKEN={OLD_TOKEN}\n", encoding="utf-8")
    cron_env.path.chmod(0o644)


@when("크론 환경변수 파일을 만들면")
def write_env_file(cron_env):
    cron_env.path.parent.mkdir(parents=True, exist_ok=True)
    cron_env.result = run_shell(SCRIPT, str(cron_env.path), env=cron_env.env)


@when("옮기는 순간의 상태를 기록하며 크론 환경변수 파일을 만들면")
def write_env_file_recording_move(cron_env, tmp_path):
    """토큰을 쓴 임시 파일을 제자리로 옮기는 순간(mv 호출 직전)의 상태를 기록한다.

    토큰이 느슨한 권한의 파일에 들어간 적이 없어야 한다. BASH_ENV로 `mv`를 가로채 (1) 옮기려는
    임시 파일의 권한과 (2) 그 시점에 목적지 파일에 새 토큰이 이미 들어 있는지를 남긴다.
    """
    cron_env.path.parent.mkdir(parents=True, exist_ok=True)
    log = tmp_path / "move_state.txt"
    hook = tmp_path / "mv_hook.sh"
    hook.write_text(
        'mv() {\n'
        '  local src="${@: -2:1}" dest="${@: -1}" found\n'
        f'  found=$(grep -c "ACCESS_TOKEN={TOKEN}" "$dest" 2>/dev/null || true)\n'
        f'  echo "$(stat -c %a "$src") ${{found:-0}}" >> "{log}"\n'
        '  command mv "$@"\n'
        '}\n',
        encoding="utf-8",
    )
    env = {**cron_env.env, "BASH_ENV": str(hook)}
    cron_env.result = run_shell(SCRIPT, str(cron_env.path), env=env)
    cron_env.move_states = log.read_text(encoding="utf-8").splitlines() if log.exists() else []


@when("출력 폴더가 없는 채로 크론 환경변수 파일을 만들면")
def write_env_file_without_directory(cron_env):
    assert not cron_env.path.parent.exists()
    cron_env.result = run_shell(SCRIPT, str(cron_env.path), env=cron_env.env)


@when("파일을 옮기는 단계가 실패하도록 만들고 크론 환경변수 파일을 만들면")
def write_env_file_with_failing_move(cron_env, tmp_path):
    cron_env.path.parent.mkdir(parents=True, exist_ok=True)
    hook = tmp_path / "failing_mv_hook.sh"
    hook.write_text("mv() { return 1; }\n", encoding="utf-8")  # 임시 파일을 만든 뒤 옮기기에서 실패
    cron_env.result = run_shell(SCRIPT, str(cron_env.path), env={**cron_env.env, "BASH_ENV": str(hook)})


STALE_TEMP_NAMES = ("environment.tmp.ABCDEF", "environment.tmp.uvwx12")  # 스크립트의 임시 파일 이름(.tmp. + 6글자)


@given("이전 실행이 남긴 임시 파일 두 개와 이름이 비슷한 다른 파일이 출력 폴더에 있다")
def stale_temp_and_lookalikes(cron_env):
    folder = cron_env.path.parent
    folder.mkdir(parents=True, exist_ok=True)
    for name in STALE_TEMP_NAMES:
        stale = folder / name
        stale.write_text(f"ACCESS_TOKEN={OLD_TOKEN}\n", encoding="utf-8")
        stale.chmod(0o600)
    # 접미사가 6글자(backup)여도 .tmp. 모양이 아니면 지우면 안 된다.
    (folder / "environment.backup").write_text("다른 용도의 파일\n", encoding="utf-8")
    (folder / "environment.d").mkdir()


@then("이전 실행이 남긴 임시 파일은 모두 지워졌다")
def stale_temp_removed(cron_env):
    assert cron_env.result.returncode == 0, cron_env.result.stderr
    for name in STALE_TEMP_NAMES:
        assert not (cron_env.path.parent / name).exists(), name


@then("이름이 비슷한 다른 파일은 그대로 남아 있다")
def lookalikes_untouched(cron_env):
    folder = cron_env.path.parent
    assert (folder / "environment.backup").read_text(encoding="utf-8") == "다른 용도의 파일\n"
    assert (folder / "environment.d").is_dir()


@then("출력 폴더에는 환경변수 파일만 남아 있다")
def only_env_file_left(cron_env):
    assert cron_env.result.returncode == 0, cron_env.result.stderr
    assert [p.name for p in cron_env.path.parent.iterdir()] == [cron_env.path.name]


@then("출력 폴더에는 아무 파일도 남아 있지 않다")
def nothing_left(cron_env):
    assert list(cron_env.path.parent.iterdir()) == []


@then("출력 폴더는 만들어지지 않았다")
def directory_not_created(cron_env):
    assert not cron_env.path.parent.exists()


@then(parsers.parse("크론 환경변수 파일의 권한은 {mode}이다"))
def file_mode_is(cron_env, mode):
    assert cron_env.result.returncode == 0, cron_env.result.stderr
    assert _mode(cron_env.path) == f"0o{mode}"


@then(parsers.parse("옮기기 직전의 임시 파일 권한은 {mode}이다"))
def temp_file_mode_is(cron_env, mode):
    assert len(cron_env.move_states) == 1, cron_env.move_states  # 옮기기는 정확히 한 번
    assert cron_env.move_states[0].split()[0] == mode, cron_env.move_states


@then("그때까지 기존 파일에는 새 토큰이 들어 있지 않았다")
def destination_had_no_new_token(cron_env):
    assert cron_env.move_states[0].split()[1] == "0", cron_env.move_states


@then("크론 환경변수 파일에 이전 토큰이 남아 있지 않다")
def old_token_gone(cron_env):
    assert OLD_TOKEN not in cron_env.path.read_text(encoding="utf-8")


@then(parsers.parse('크론 환경변수 파일에 "{line}" 줄이 있다'))
def file_has_line(cron_env, line):
    assert line in cron_env.path.read_text(encoding="utf-8").splitlines()


@then("크론 환경변수 스크립트는 성공으로 끝난다")
def script_succeeded(cron_env):
    assert cron_env.result.returncode == 0, cron_env.result.stderr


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
    if cron_env.empty:
        # 스크립트가 없어서 실패한 것과 구분하려고, 비어 있는 변수 이름을 알려 주는지까지 본다.
        assert cron_env.empty in cron_env.result.stderr, cron_env.result.stderr


@then("크론 환경변수 파일은 만들어지지 않았다")
def file_not_created(cron_env):
    assert not cron_env.path.exists()
