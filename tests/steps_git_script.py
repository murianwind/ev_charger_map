"""scripts/commit_and_push.sh 시나리오의 스텝. 실제 git으로 임시 저장소를 만들어 실행한다."""
import os
import shutil
import subprocess

import pytest
from pytest_bdd import given, parsers, then, when

from support import FAKES_DIR, GitSandbox


@pytest.fixture
def sandbox(tmp_path):
    root = tmp_path / "git"
    root.mkdir()
    return GitSandbox(root)


@given("원격 저장소에 data.txt와 other.txt가 있고 러너 작업 폴더가 그 복제본이다")
def sandbox_ready(sandbox):
    assert sandbox.remote_commit_count() == 1


@given("GitHub Actions 안에서 실행 중이다")
def inside_actions(sandbox):
    sandbox.in_actions = True


@given("GitHub Actions 밖에서 실행 중이다")
def outside_actions(sandbox):
    sandbox.in_actions = False


@given(parsers.parse("push 시도는 최대 {count:d}번까지 허용된다"))
def limit_push_attempts(sandbox, count):
    sandbox.extra_env["COMMIT_PUSH_MAX_ATTEMPTS"] = str(count)


@given(parsers.parse('push 시도 횟수 환경변수가 "{value}"이다'))
def set_attempts_variable(sandbox, value):
    sandbox.extra_env["COMMIT_PUSH_MAX_ATTEMPTS"] = value


@given(parsers.parse('재시도 대기 시간 환경변수가 "{value}"이다'))
def set_retry_delay_variable(sandbox, value):
    sandbox.extra_env["COMMIT_PUSH_RETRY_DELAY_SEC"] = value


@given(parsers.parse('다른 사람이 {name}를 "{content}"로 고쳐 먼저 push했다'))
def rival_pushes(sandbox, name, content):
    sandbox.rival_pushes(name, content)


@given(parsers.parse('러너가 {name}를 "{content}"로 고쳤다'))
def runner_edits(sandbox, name, content):
    sandbox.runner_edits(name, content)


def _fail_pulls(sandbox, tmp_path, count):
    state = tmp_path / "fake_git"
    state.mkdir()
    sandbox.extra_env.update(
        {
            "PATH": f"{FAKES_DIR}{os.pathsep}{os.environ['PATH']}",
            "REAL_GIT": shutil.which("git"),
            "FAKE_GIT_STATE": str(state),
            "FAKE_GIT_PULL_FAILURES": str(count),
        }
    )


@given("러너의 첫 git pull이 충돌 없이 실패한다")
def first_pull_fails(sandbox, tmp_path):
    _fail_pulls(sandbox, tmp_path, 1)


@given("러너의 git pull이 매번 충돌 없이 실패한다")
def every_pull_fails(sandbox, tmp_path):
    _fail_pulls(sandbox, tmp_path, 99)


@when(parsers.re(r'다시 실행 명령 "(?P<command>.*)"(?:으로|로) 커밋·푸시 스크립트를 실행하면'))
def run_commit_and_push(sandbox, command):
    sandbox.result = sandbox.run_script(command, "data.txt")


@then(parsers.re(r"스크립트는 종료 코드 (?P<code>\d+)(?:으로|로) 끝난다"))
def exit_code_is(sandbox, code):
    result = sandbox.result
    assert result.returncode == int(code), result.stdout + result.stderr


@then(parsers.parse("원격 저장소의 커밋은 {count:d}개다"))
def remote_commit_count(sandbox, count):
    assert sandbox.remote_commit_count() == count


@then(parsers.re(r'원격 (?P<name>\S+)는 "(?P<content>[^"]*)"(?:이)?다'))
def remote_file_is(sandbox, name, content):
    assert sandbox.remote_file(name) == content + "\n"


@then(parsers.re(r'원격 (?P<name>\S+)는 "(?P<first>[^"]*)"과 "(?P<second>[^"]*)" 두 줄이다'))
def remote_file_has_two_lines(sandbox, name, first, second):
    assert sandbox.remote_file(name) == f"{first}\n{second}\n"


@then("다시 실행 명령은 실행되었다")
def rerun_command_ran(sandbox):
    assert (sandbox.runner / "rerun-marker").exists()


@then("다시 실행 명령은 실행되지 않았다")
def rerun_command_did_not_run(sandbox):
    assert not (sandbox.runner / "rerun-marker").exists()


@then(parsers.parse('러너 작업 폴더의 data.txt는 커밋하지 않은 "{content}" 그대로다'))
def runner_tree_untouched(sandbox, content):
    assert (sandbox.runner / "data.txt").read_text(encoding="utf-8") == content + "\n"
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=sandbox.runner, capture_output=True, text=True, check=True
    ).stdout
    assert "data.txt" in status
    commits = subprocess.run(
        ["git", "rev-list", "--count", "HEAD"], cwd=sandbox.runner, capture_output=True, text=True, check=True
    ).stdout.strip()
    assert commits == "1"
