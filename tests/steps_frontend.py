"""docs/map-core.js의 순수 함수를 Node로 직접 불러 검증하는 스텝.

브라우저나 DOM 없이 map-core.js를 require해서 돌린다. Node가 없는 환경에서는 건너뛴다.
"""
import json
import os
import shutil
import subprocess
import types
from datetime import datetime, timedelta, timezone

import pytest
from pytest_bdd import given, parsers, then, when

from support import REPO_ROOT

MAP_CORE_JS = REPO_ROOT / "docs" / "map-core.js"
KST = timezone(timedelta(hours=9))


RUN_PAGE_JS = REPO_ROOT / "tests" / "fakes" / "run_page.js"


def node_path():
    node = shutil.which("node")
    if node is None:
        # CI에서 Node가 사라졌는데 조용히 건너뛰면 화면 함수 검증이 통째로 빠진다.
        if os.environ.get("CI"):
            pytest.fail("CI에 Node.js가 없습니다")
        pytest.skip("Node.js가 없어 화면 함수 시나리오를 건너뜁니다")
    return node


def _run_js(expression):
    """map-core.js를 core로 불러 expression을 계산하고 JSON으로 돌려받는다."""
    node = node_path()
    code = f"const core = require({json.dumps(str(MAP_CORE_JS))});\n"
    code += f"console.log(JSON.stringify({expression}));"
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout
    return json.loads(out)


@pytest.fixture
def js_case():
    return types.SimpleNamespace(result=None)


@when(parsers.re(r"문자열 '(?P<text>.*)'을 이스케이프하면"))
def escape_text(js_case, text):
    js_case.result = _run_js(f"core.escapeHtml({json.dumps(text)})")


@when("빈 문자열을 이스케이프하면")
def escape_empty(js_case):
    js_case.result = _run_js('core.escapeHtml("")')


@then(parsers.re(r"이스케이프 결과는 '(?P<expected>.*)'이다"))
def escape_result(js_case, expected):
    assert js_case.result == expected


@when(parsers.re(r"자바스크립트 값 '(?P<expression>.*)'을 표시용 문자열로 바꾸면"))
def to_display_text(js_case, expression):
    js_case.result = _run_js(f"core.textOrDash({expression})")


@then(parsers.re(r"표시용 문자열은 '(?P<expected>.*)'이다"))
def display_text_result(js_case, expected):
    assert js_case.result == expected


@when(parsers.re(r"층 구분 '(?P<floor_type>.*)'과 층 번호 '(?P<floor_num>.*)'로 층 표시를 만들면"))
def make_floor_label(js_case, floor_type, floor_num):
    props = {"floorType": floor_type, "floorNum": floor_num}
    js_case.result = _run_js(f"core.floorLabel({json.dumps(props)})")


@then(parsers.re(r"층 표시는 '(?P<expected>.*)'이다"))
def floor_label_result(js_case, expected):
    assert js_case.result == expected


@when(parsers.re(r"층 번호가 '(?P<floor_num>.*)'인 충전소의 팝업을 만들면"))
def make_popup_with_floor(js_case, floor_num):
    props = {
        "statNm": "테스트 충전소",
        "addr": "대전광역시 유성구 테스트로 1",
        "floorType": "B",
        "floorNum": floor_num,
        "chargers": [{"chgerTypeName": "AC완속", "stat": "2", "statName": "충전가능"}],
    }
    js_case.result = _run_js(f"core.buildPopup({json.dumps(props)})")


@then(parsers.re(r"팝업에는 '(?P<text>.*)'이 들어 있다"))
def popup_contains(js_case, text):
    assert text in js_case.result


@then(parsers.re(r"팝업에는 '(?P<text>.*)'가 없다"))
def popup_lacks(js_case, text):
    assert text not in js_case.result


@when(parsers.re(r"마커 안내 '(?P<marker>.*)'와 위치 안내 '(?P<location>.*)'로 상태줄 문구를 만들면"))
def make_status_text(js_case, marker, location):
    js_case.result = _run_js(f"core.composeStatusText({json.dumps(marker)}, {json.dumps(location)})")


@then(parsers.re(r"상태줄 문구는 '(?P<expected>.*)'이다"))
def status_text_result(js_case, expected):
    assert js_case.result == expected


@when(
    parsers.re(
        r"고른 종류가 '(?P<types>.*)'일 때 충전기 '(?P<charger>.*)' "
        r"테슬라 '(?P<tesla>맞음|아님)'인 충전소를 거르면"
    )
)
def filter_by_type(js_case, types, charger, tesla):
    feature = {
        "properties": {
            "isTesla": tesla == "맞음",
            "chargers": [{"chgerType": charger}] if charger else [],
        }
    }
    chosen = [t for t in types.split(",") if t]
    js_case.result = _run_js(
        f"core.stationMatchesTypeFilter({json.dumps(feature)}, new Set({json.dumps(chosen)}))"
    )


@when(parsers.re(r"운영시간 '(?P<hours>.*)'인 충전소를 한국 시각 '(?P<when>.*)'에 거르면"))
def filter_by_hours(js_case, hours, when):
    now_ms = int(datetime.fromisoformat(when).replace(tzinfo=KST).timestamp() * 1000)
    feature = {"properties": {"hours": json.loads(hours)}}
    js_case.result = _run_js(f"core.stationMatchesHoursFilter({json.dumps(feature)}, false, {now_ms})")


@then(parsers.re(r"필터 결과는 '(?P<expected>true|false)'이다"))
def filter_result(js_case, expected):
    assert js_case.result is (expected == "true")


@given(parsers.re(r'상태줄에 위치 안내 "(?P<notice>.*)"가 떠 있다'))
def status_with_location_notice(js_case, notice):
    # 상태줄 동작을 순서대로 쌓아 두고, 확인 단계에서 한 번에 Node로 돌린다.
    js_case.steps = [f"bar.setLocationNotice({json.dumps(notice)})"]


@when("화면을 다시 그려 마커 안내를 비우면")
def rerender_clears_marker_notice(js_case):
    js_case.steps.append('bar.setMarkerNotice("")')


@when("위치를 받아 위치 안내를 비우면")
def location_received(js_case):
    js_case.steps.append('bar.setLocationNotice("")')


@then(parsers.re(r'상태줄은 "(?P<expected>.*)"이다'))
def status_bar_text(js_case, expected):
    steps = "; ".join(js_case.steps)
    expression = (
        "(() => { let text = null; const bar = core.createStatusNotices((t) => { text = t; }); "
        f"{steps}; return text; }})()"
    )
    assert _run_js(expression) == expected


@when(parsers.parse("위치 오류 코드 {code:d}의 안내 문구를 만들면"))
def make_location_error_notice(js_case, code):
    js_case.result = _run_js(f"core.locationErrorNotice({{ code: {code} }})")


@then(parsers.re(r"위치 안내 문구는 '(?P<expected>.*)'이다"))
def location_error_notice_result(js_case, expected):
    assert js_case.result == expected


_GEOLOCATION_MODES = {"응답하지 않으면": "silent", "거부하면": "denied", "허용하면": "granted"}


@when(parsers.re(r"지도 화면을 열고 위치 권한 창에 (?P<answer>응답하지 않으면|거부하면|허용하면)"))
def open_map_page(js_case, answer):
    out = subprocess.run(
        [node_path(), str(RUN_PAGE_JS), str(REPO_ROOT / "docs"), _GEOLOCATION_MODES[answer]],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout
    js_case.result = json.loads(out)


@then(parsers.parse("지도에 마커 {count:d}개가 보인다"))
def markers_shown(js_case, count):
    assert js_case.result["markers"] == count


@then(parsers.re(r'지도 상태줄은 "(?P<expected>.*)"이다'))
def page_status_text(js_case, expected):
    assert js_case.result["status"] == expected


@when(parsers.re(r"주차가 '(?P<parking>.*?)\s*'인 슈퍼차저를 유료주차 포함 '(?P<include>.+?)\s*'으로 거르면"))
def filter_tesla_parking(js_case, parking, include):
    feature = {"properties": {"isTesla": True, "parkingFree": parking.strip()}}
    show = "true" if include.strip() == "켬" else "false"
    js_case.result = _run_js(f"core.stationMatchesParkingFilter({json.dumps(feature)}, {show})")


@then(parsers.re(r"거른 결과는 '(?P<expected>.+?)\s*'이다"))
def filter_result(js_case, expected):
    assert js_case.result is (expected.strip() == "true")


@when("주차가 'N'이고 지하 2층인 슈퍼차저의 팝업을 만들면")
def tesla_popup(js_case):
    props = {"isTesla": True, "statNm": "테스트", "parkingFree": "N", "floorType": "B", "floorNum": "2", "chargers": []}
    js_case.result = _run_js(f"core.buildPopup({json.dumps(props)})")


@then("팝업에 '유료'와 '지하 2층'이 있다")
def tesla_popup_has(js_case):
    assert "유료" in js_case.result and "지하 2층" in js_case.result


@when(parsers.re(r"상세 주소가 '(?P<detail>.*)'이고 위치가 '(?P<location>.*)'인 충전소의 팝업을 만들면"))
def popup_with_location(js_case, detail, location):
    props = json.dumps({"addrDetail": detail, "location": location, "chargers": []})
    js_case.result = _run_js(f"core.buildPopup({props})")


@then(parsers.parse("주차 위치 문구는 '{text}'이다"))
def location_text(js_case, text):
    assert f'<div class="location">{text}</div>' in js_case.result


@when(parsers.parse("주소가 '{addr}'이고 상세 주소가 '{detail}'인 충전소의 팝업을 만들면"))
def popup_with_addr(js_case, addr, detail):
    props = json.dumps({"addr": addr, "addrDetail": detail, "location": "지하 주차장", "chargers": []})
    js_case.result = _run_js(f"core.buildPopup({props})")


@then(parsers.parse("주소 줄은 '{text}'이다"))
def address_line(js_case, text):
    assert f'<div class="addr">{text}</div>' in js_case.result


@when(parsers.parse("주소가 '{addr}'이고 상세 주소가 '{detail}'인 충전소의 목록 주소와 검색 대상을 만들면"))
def list_address(js_case, addr, detail):
    props = json.dumps({"statNm": "테스트", "addr": addr, "addrDetail": detail})
    js_case.result = _run_js(f"[core.displayAddress({props}), core.searchText({props})]")


@then(parsers.parse("목록 주소는 '{text}'이다"))
def list_address_is(js_case, text):
    assert js_case.result[0] == text


@then(parsers.parse("검색 대상에는 '{text}'이 있다"))
def search_text_has(js_case, text):
    assert text in js_case.result[1]


@when(parsers.parse("주소가 '{addr}'이고 상세 주소가 '{detail}'인 수퍼차저의 팝업을 만들면"))
def tesla_popup_with_addr(js_case, addr, detail):
    props = json.dumps({"isTesla": True, "addr": addr, "addrDetail": detail, "chargers": []})
    js_case.result = _run_js(f"core.buildPopup({props})")
