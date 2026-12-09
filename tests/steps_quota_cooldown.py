"""quota_cooldown 시나리오의 스텝."""
import os
import tempfile
import types
from datetime import datetime

import pytest
from pytest_bdd import given, parsers, then, when

import quota_cooldown


@pytest.fixture
def cooldown_case(tmp_path, monkeypatch):
    path = tmp_path / "volume" / ".ev_quota_cooldown"  # 폴더부터 아직 없다
    monkeypatch.setattr(quota_cooldown, "COOLDOWN_FILE", str(path))
    # 시각을 따로 정하지 않은 시나리오는 이 시각을 "지금"으로 본다.
    default_now = datetime.fromisoformat("2026-12-03T12:00:00+09:00")
    case = types.SimpleNamespace(path=path, env={}, result=None, until=None, out="", now=default_now)
    monkeypatch.setattr(quota_cooldown, "now_kst", lambda: case.now)
    return case


@given(parsers.parse('환경변수 EV_QUOTA_COOLDOWN_FILE이 "{path}"이다'))
def env_cooldown_file(cooldown_case, path):
    cooldown_case.env = {"EV_QUOTA_COOLDOWN_FILE": path}


@given("쿨다운 관련 환경변수가 없다")
def no_cooldown_env(cooldown_case):
    cooldown_case.env = {}


@when("쿨다운 기록 경로를 정하면")
def decide_path(cooldown_case):
    cooldown_case.result = quota_cooldown.default_cooldown_path(cooldown_case.env)


@then(parsers.parse('쿨다운 기록 경로는 "{expected}"이다'))
def path_is(cooldown_case, expected):
    assert cooldown_case.result == expected


@then(parsers.parse('쿨다운 기록 경로는 임시 폴더 안의 "{name}"이다'))
def path_is_in_temp_dir(cooldown_case, name):
    assert cooldown_case.result == os.path.join(tempfile.gettempdir(), name)


@given(parsers.parse('지금은 "{iso}"이다'))
def now_is(cooldown_case, iso):
    cooldown_case.now = datetime.fromisoformat(iso)


@when("쿨다운을 시작하면")
def start_cooldown(cooldown_case, capsys):
    cooldown_case.until = quota_cooldown.start_cooldown()
    cooldown_case.out = capsys.readouterr().out


@then(parsers.parse('쿨다운은 "{iso}"까지다'))
def cooldown_until(cooldown_case, iso):
    assert cooldown_case.until == datetime.fromisoformat(iso)


@then(parsers.parse('"{iso}"에는 쿨다운 중이다'))
def in_cooldown_at(cooldown_case, iso):
    cooldown_case.now = datetime.fromisoformat(iso)
    assert quota_cooldown.in_cooldown() is True


@then(parsers.parse('"{iso}"에는 쿨다운 중이 아니다'))
def not_in_cooldown_at(cooldown_case, iso):
    cooldown_case.now = datetime.fromisoformat(iso)
    assert quota_cooldown.in_cooldown() is False


@given("쿨다운 기록 폴더가 아직 없다")
def cooldown_dir_missing(cooldown_case):
    assert not cooldown_case.path.parent.exists()


@then("쿨다운 기록 파일이 만들어졌다")
def cooldown_file_created(cooldown_case):
    assert datetime.fromisoformat(cooldown_case.path.read_text(encoding="utf-8").strip())


@given(parsers.parse('쿨다운 기록에 "{text}"이라고 적혀 있다'))
def cooldown_file_has(cooldown_case, text):
    cooldown_case.path.parent.mkdir(parents=True, exist_ok=True)
    cooldown_case.path.write_text(text, encoding="utf-8")


@given("쿨다운 기록이 없다")
def cooldown_file_absent(cooldown_case):
    assert not cooldown_case.path.exists()


@when("쿨다운 중인지 확인하면")
def check_in_cooldown(cooldown_case, capsys):
    cooldown_case.result = quota_cooldown.in_cooldown()
    cooldown_case.out = capsys.readouterr().out


@then("쿨다운 중이다")
def in_cooldown_now(cooldown_case):
    assert cooldown_case.result is True


@then("로그에 쿨다운 기록 위치가 적혀 있다")
def cooldown_location_logged(cooldown_case):
    # 컨테이너를 다시 만든 뒤에도 기록이 남았는지 로그만 보고 확인할 수 있어야 한다.
    assert str(cooldown_case.path) in cooldown_case.out


@then("쿨다운 중이 아니다")
def not_in_cooldown(cooldown_case):
    assert cooldown_case.result is False


@then("로그에 쿨다운 기록 형식 경고가 있다")
def format_warning_logged(cooldown_case):
    assert "쿨다운 기록" in cooldown_case.out and "형식" in cooldown_case.out


@then("로그에는 아무것도 없다")
def nothing_logged(cooldown_case):
    assert cooldown_case.out == ""


@given("쿨다운 기록 경로가 파일 아래로 잡혀 있어 쓸 수 없다")
def cooldown_path_unwritable(cooldown_case, tmp_path, monkeypatch):
    blocker = tmp_path / "blocker"
    blocker.write_text("파일이라 그 아래에는 폴더를 만들 수 없다", encoding="utf-8")
    monkeypatch.setattr(quota_cooldown, "COOLDOWN_FILE", str(blocker / "sub" / ".ev_quota_cooldown"))


@then("로그에 쿨다운 기록 저장 실패 경고가 있다")
def save_failure_logged(cooldown_case):
    assert "저장하지 못했습니다" in cooldown_case.out
