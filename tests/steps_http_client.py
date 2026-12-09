"""http_client.fetch_json 시나리오의 스텝. 실제 curl 대신 tests/fakes/curl을 쓴다."""
import types

import pytest
from pytest_bdd import given, parsers, then, when

import http_client

QUOTA_MARKER = "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR"
SECRET_KEY = "SECRET-KEY-123"
SECRET_HEADER = "KakaoAK SECRET-HEADER-456"
OK_BODY = '{"ok": true}'
KEY_URL = f"https://api.example.com/data?serviceKey={SECRET_KEY}&pageNo=1"


@pytest.fixture
def request_case(fake_curl, monkeypatch):
    for name, value in fake_curl.env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(http_client.time, "sleep", lambda _sec: None)
    return types.SimpleNamespace(result=None, error=None, output="")


@given("curl이 계속 시간 초과로 실패한다")
def curl_always_times_out(fake_curl):
    fake_curl.set_plan([{"exit": 28}])


@given("curl이 처음엔 시간 초과로 실패하고 그다음엔 정상 응답한다")
def curl_recovers(fake_curl):
    fake_curl.set_plan([{"exit": 28}, {"body": OK_BODY}])


@given("curl이 정상 응답한다")
def curl_ok(fake_curl):
    fake_curl.set_plan([{"body": OK_BODY}])


@given("curl이 한도 초과 문구가 든 응답을 돌려준다")
def curl_quota_exceeded(fake_curl):
    fake_curl.set_plan([{"body": f"<OpenAPI_ServiceResponse>{QUOTA_MARKER}</OpenAPI_ServiceResponse>"}])


@given("curl이 JSON이 아닌 응답을 돌려준다")
def curl_not_json(fake_curl):
    fake_curl.set_plan([{"body": "<html>not json</html>"}])


def _request(request_case, capsys, url, **kwargs):
    try:
        request_case.result = http_client.fetch_json(url, **kwargs)
    except Exception as err:  # noqa: BLE001 - 어떤 오류로 끝나는지가 시나리오의 검증 대상이다
        request_case.error = err
    request_case.output = capsys.readouterr().out


@when("JSON을 요청하면")
def request_plain(request_case, capsys):
    _request(request_case, capsys, "https://api.example.com/data")


@when("인증키가 든 주소로 JSON을 요청하면")
def request_with_key(request_case, capsys):
    _request(request_case, capsys, KEY_URL)


@when("한도 초과 문구를 감시하며 JSON을 요청하면")
def request_with_quota_marker(request_case, capsys):
    _request(request_case, capsys, "https://api.example.com/data", quota_marker=QUOTA_MARKER)


@when("인증키가 든 주소와 인증 헤더로 JSON을 요청하면")
def request_with_key_and_header(request_case, capsys):
    _request(request_case, capsys, KEY_URL, extra_headers={"Authorization": SECRET_HEADER})


@when("따옴표가 든 주소로 JSON을 요청하면")
def request_with_quote(request_case, capsys):
    _request(request_case, capsys, 'https://api.example.com/data?q=a"b')


@when(parsers.parse("줄바꿈이 든 {target}로 JSON을 요청하면"))
def request_with_newline(request_case, capsys, target):
    if target == "주소":
        _request(request_case, capsys, "https://api.example.com/data\nHost: evil")
    else:
        _request(request_case, capsys, "https://api.example.com/data", extra_headers={"X-Key": "a\nb"})


@then("요청은 잘못된 입력 오류로 끝난다")
def ended_with_value_error(request_case):
    # 호출부의 프로그래밍 오류라서 재시도 대상(FetchError)이 아니다. 줄바꿈을 그대로 넘기면
    # curl 설정 줄이 하나 더 끼어들 수 있으므로 curl을 부르기 전에 막는다.
    assert isinstance(request_case.error, ValueError)
    assert not isinstance(request_case.error, http_client.FetchError)


@then("응답은 정상 응답이다")
def response_ok(request_case):
    assert request_case.error is None
    assert request_case.result == {"ok": True}


@then("요청은 재시도 실패 오류로 끝난다")
def ended_with_fetch_error(request_case):
    assert isinstance(request_case.error, http_client.FetchError)


@then("요청은 한도 초과 오류로 끝난다")
def ended_with_quota_error(request_case):
    assert isinstance(request_case.error, http_client.QuotaExceededError)


@then("오류 메시지와 로그에 인증키가 없다")
def key_not_leaked(request_case):
    assert SECRET_KEY not in str(request_case.error)
    assert SECRET_KEY not in request_case.output
    assert "serviceKey=***" in request_case.output  # 가려서 남기긴 했다


@then("curl 명령행에는 인증키와 헤더 값이 없다")
def secrets_not_in_argv(fake_curl):
    calls = fake_curl.calls()
    assert calls
    for call in calls:
        command_line = " ".join(call["argv"])
        assert SECRET_KEY not in command_line
        assert SECRET_HEADER not in command_line


@then("curl이 표준입력으로 받은 설정에는 주소와 헤더가 들어 있다")
def secrets_in_stdin_config(fake_curl):
    stdin = fake_curl.calls()[0]["stdin"]
    assert f'url = "{KEY_URL}"' in stdin
    assert f'header = "Authorization: {SECRET_HEADER}"' in stdin


@then("curl이 표준입력으로 받은 설정에서 따옴표는 이스케이프되어 있다")
def quote_escaped_in_config(fake_curl):
    assert 'url = "https://api.example.com/data?q=a\\"b"' in fake_curl.calls()[0]["stdin"]
