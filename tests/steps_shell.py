"""홈 스케줄러(combined-stack)의 셸 스크립트 시나리오 스텝.

스크립트를 실제로 bash로 실행하되 curl만 가짜(tests/fakes/curl)로 바꾼다.
"""
import json
import shutil
import subprocess
import types

import pytest
from pytest_bdd import given, parsers, then, when

from support import REPO_ROOT, run_shell

STACK = REPO_ROOT / "combined-stack"
TOKEN = "TOKEN-SECRET-789"
WEBHOOK = "https://discord.example.com/api/webhooks/SECRET-WEBHOOK-ID"
RUNNER = "test-runner"


@pytest.fixture
def shell_case(fake_curl, tmp_path):
    case = types.SimpleNamespace(result=None, extra_env={}, terminated=None)
    case.tmp = tmp_path / "tmp"
    case.tmp.mkdir()

    def env():
        return {
            **fake_curl.env,
            "ACCESS_TOKEN": TOKEN,
            "REPO_URL": "https://github.com/example/repo",
            "RUNNER_NAME": RUNNER,
            "TMPDIR": str(case.tmp),
            "DISCORD_WEBHOOK_URL": "",
            **case.extra_env,
        }

    case.env = env
    return case


def _all_curl_text(fake_curl, field):
    return "\n".join(
        " ".join(call[field]) if field == "argv" else call[field] for call in fake_curl.calls()
    )


# ---------- trigger_workflow.sh ----------

@given("curl이 dispatch를 받아들인다")
def curl_accepts_dispatch(fake_curl):
    fake_curl.set_plan([{"status": 204, "body": ""}])


@given(parsers.parse('curl이 404와 "{message}" 응답을 돌려준다'))
def curl_rejects_dispatch(fake_curl, message):
    fake_curl.set_plan([{"status": 404, "body": json.dumps({"message": message})}])


@given("curl이 연결하지 못한다")
def curl_cannot_connect(fake_curl):
    fake_curl.set_plan([{"exit": 7}])


@when(parsers.re(r'워크플로 "(?P<workflow>[^"]*)"을 dispatch하면'))
def dispatch_plain(shell_case, workflow):
    shell_case.result = run_shell(STACK / "trigger_workflow.sh", workflow, env=shell_case.env())


@when(parsers.re(r"워크플로 \"(?P<workflow>[^\"]*)\"을 inputs '(?P<inputs>.*)'로 dispatch하면"))
def dispatch_with_inputs(shell_case, workflow, inputs):
    shell_case.result = run_shell(STACK / "trigger_workflow.sh", workflow, inputs, env=shell_case.env())


@then("dispatch는 성공으로 끝난다")
def dispatch_succeeded(shell_case):
    assert shell_case.result.returncode == 0, shell_case.result.stderr
    assert "dispatch 성공" in shell_case.result.stdout


@then("dispatch는 실패로 끝난다")
def dispatch_failed(shell_case):
    assert shell_case.result.returncode == 1


@then(parsers.parse('출력에 "{text}"가 있다'))
def output_contains(shell_case, text):
    assert text in shell_case.result.stdout + shell_case.result.stderr


@then(parsers.re(r"요청 본문은 '(?P<body>.*)'이다"))
def request_body_is(fake_curl, body):
    argv = fake_curl.calls()[0]["argv"]
    assert argv[argv.index("-d") + 1] == body


@then("임시 폴더에 남은 파일이 없다")
def no_leftover_temp_files(shell_case):
    assert list(shell_case.tmp.iterdir()) == []


# ---------- 토큰·웹훅 주소가 curl 명령행에 나타나는지 ----------

@then("토큰은 curl 명령행에 나타나지 않는다")
def token_not_in_argv(fake_curl):
    assert fake_curl.calls()
    assert TOKEN not in _all_curl_text(fake_curl, "argv")


@then("토큰은 curl이 표준입력으로 받은 설정에만 있다")
def token_only_in_stdin(fake_curl):
    assert TOKEN not in _all_curl_text(fake_curl, "argv")
    assert TOKEN in _all_curl_text(fake_curl, "stdin")


@then("디스코드 웹훅 주소는 curl 명령행에 나타나지 않는다")
def webhook_not_in_argv(fake_curl):
    assert WEBHOOK not in _all_curl_text(fake_curl, "argv")


@then("디스코드 웹훅 주소는 curl이 표준입력으로 받은 설정에만 있다")
def webhook_only_in_stdin(fake_curl):
    assert WEBHOOK not in _all_curl_text(fake_curl, "argv")
    assert WEBHOOK in _all_curl_text(fake_curl, "stdin")


# ---------- check_runner_health.sh ----------

def _runners_body(status):
    return json.dumps({"runners": [{"name": RUNNER, "status": status}]})


@given("curl이 러너 목록 대신 오류 응답을 돌려준다")
def curl_returns_error_instead_of_runners(fake_curl):
    fake_curl.set_plan([{"body": json.dumps({"message": "Bad credentials"})}])


@given("curl이 러너가 online이라고 응답한다")
def curl_runner_online(fake_curl):
    fake_curl.set_plan([{"body": _runners_body("online")}])


@given("curl이 러너가 offline이라고 응답한다")
def curl_runner_offline(fake_curl):
    fake_curl.set_plan([{"body": _runners_body("offline")}])


@given("디스코드 웹훅 주소가 설정되어 있다")
def webhook_configured(shell_case):
    shell_case.extra_env["DISCORD_WEBHOOK_URL"] = WEBHOOK


@when("러너 상태를 점검하면")
def check_runner_health(shell_case):
    # 스크립트는 PID 1에 종료 신호를 보낸다. 시험에서는 대신 맞을 프로세스를 따로 둔다.
    target = subprocess.Popen(["sleep", "60"])
    try:
        shell_case.extra_env["RESTART_TARGET_PID"] = str(target.pid)
        shell_case.result = run_shell(STACK / "check_runner_health.sh", env=shell_case.env())
        try:
            target.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
        shell_case.terminated = target.poll() is not None
    finally:
        if target.poll() is None:
            target.kill()
        target.wait()


@then("재시작은 보류된다")
def restart_deferred(shell_case):
    assert "보류" in shell_case.result.stdout
    assert shell_case.terminated is False


@then("재시작 신호는 보내지 않는다")
def restart_not_signalled(shell_case):
    assert shell_case.terminated is False


@then("재시작 신호가 전달된다")
def restart_signalled(shell_case):
    assert shell_case.terminated is True


# ---------- retry_failed_update.sh ----------

@pytest.fixture
def retry_dir(tmp_path):
    """스크립트를 임시 폴더로 복사하고, 실제 dispatch 대신 인자를 기록하는 가짜를 둔다."""
    scripts = tmp_path / "repo_scripts"
    scripts.mkdir()
    for name in ("retry_failed_update.sh", "secure_curl.sh"):
        shutil.copy(STACK / name, scripts / name)
    fake_trigger = scripts / "trigger_workflow.sh"
    fake_trigger.write_text(f'#!/bin/bash\necho "$@" >> "{tmp_path}/dispatched.txt"\n', encoding="utf-8")
    fake_trigger.chmod(0o755)
    return tmp_path


@given(parsers.parse('최근 지역 갱신 실행 결과가 최신순으로 "{conclusions}"이다'))
def recent_run_conclusions(fake_curl, conclusions):
    runs = [{"conclusion": c.strip()} for c in conclusions.split(",")]
    fake_curl.set_plan([{"body": json.dumps({"workflow_runs": runs})}])


@given("GitHub API가 응답하지 않는다")
def github_api_down(fake_curl):
    fake_curl.set_plan([{"exit": 7}])


@when("재시도 스케줄이 돌면")
def run_retry_schedule(retry_dir, fake_curl):
    env = {**fake_curl.env, "ACCESS_TOKEN": TOKEN, "REPO_URL": "https://github.com/example/repo"}
    result = run_shell(retry_dir / "repo_scripts" / "retry_failed_update.sh", env=env)
    assert result.returncode == 0, result.stderr


@then(parsers.parse("재시도 요청은 {expected}"))
def retry_dispatch_result(retry_dir, fake_curl, expected):
    dispatched = retry_dir / "dispatched.txt"
    if expected == "보내진다":
        assert dispatched.read_text(encoding="utf-8").strip() == 'update-chargers.yml {"retry_pending":"true"}'
    else:
        assert not dispatched.exists()
    assert TOKEN not in _all_curl_text(fake_curl, "argv")
