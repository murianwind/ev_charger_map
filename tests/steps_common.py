"""여러 시나리오가 같이 쓰는 fixture와 공통 스텝(가짜 curl 호출 횟수)."""
import pytest
from pytest_bdd import parsers, then

from support import FakeCurl


@pytest.fixture
def fake_curl(tmp_path):
    return FakeCurl(tmp_path / "fake_curl")


@then(parsers.parse("curl은 {count:d}번 호출되었다"))
def curl_call_count(fake_curl, count):
    assert len(fake_curl.calls()) == count


@then("curl은 호출되지 않았다")
def curl_not_called(fake_curl):
    assert fake_curl.calls() == []


@pytest.fixture
def broken_json_dump(monkeypatch):
    """json.dump가 내용 일부만 쓰고 실패하게 만든다(디스크 가득 참, 중단 등 흉내)."""
    import json

    def failing_dump(_obj, fp, **_kwargs):
        fp.write('{"type": "FeatureCollection", "features": [')
        raise OSError("쓰기 실패(테스트)")

    def install():
        monkeypatch.setattr(json, "dump", failing_dump)

    return install
