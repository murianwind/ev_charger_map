"""겹친 충전소·검색 분류 시나리오의 스텝. index.html을 가짜 지도 위에서 실행한다."""
import json
import re
import subprocess

import pytest
from pytest_bdd import given, parsers, then, when

from steps_frontend import RUN_PAGE_JS, node_path
from support import REPO_ROOT

# 가짜 지도의 투영 배율: 경도·위도 1도가 화면에서 몇 픽셀인지.
PIXELS_PER_DEGREE = 100000
OFFICE_LNG, OFFICE_LAT = 128.0495, 37.2533
CROWD_SIZE = 500


def _station(name, lng, lat, **props):
    base = {"statNm": name, "addr": "강원특별자치도 원주시", "parkingFree": "Y",
            "hours": {"kind": "always"}, "isTesla": False, "chargers": []}
    return {"geometry": {"coordinates": [lng, lat]}, "properties": {**base, **props}}


class OverlapPage:
    """화면에 넣을 충전소와 사용자 동작을 쌓아 두고, 확인할 때 한 번 실행한다."""

    def __init__(self, scenario_file):
        self.scenario_file = scenario_file
        self.features = []
        self.level = 3
        self.actions = []

    def result(self):
        scenario = {"features": self.features, "level": self.level,
                    "pixelsPerDegree": PIXELS_PER_DEGREE, "actions": self.actions}
        self.scenario_file.write_text(json.dumps(scenario), encoding="utf-8")
        out = subprocess.run(
            [node_path(), str(RUN_PAGE_JS), str(REPO_ROOT / "docs"), "silent", str(self.scenario_file)],
            capture_output=True, text=True, check=True, timeout=30,
        )
        assert out.stderr == ""
        return json.loads(out.stdout)


@pytest.fixture
def overlap_page(tmp_path):
    return OverlapPage(tmp_path / "scenario.json")


@given('같은 자리의 "치악 수퍼차저"와 "워터 치악"이 있다')
def two_stations_same_spot(overlap_page):
    overlap_page.features = [
        _station("치악 수퍼차저", OFFICE_LNG, OFFICE_LAT, isTesla=True, teslaSummary="충전기 4개 (V4 4개)"),
        _station("워터 치악", OFFICE_LNG + 0.000001, OFFICE_LAT, busiNm="브라이트에너지",
                 chargers=[{"chgerType": "10", "stat": "2", "statName": "충전대기"}]),
    ]


@given(parsers.parse('"워터 치악"이 화면에서 {pixels:d}픽셀 떨어져 있다'))
def move_apart(overlap_page, pixels):
    overlap_page.features[1]["geometry"]["coordinates"][0] = OFFICE_LNG + pixels / PIXELS_PER_DEGREE


@given(parsers.parse("화면에 다른 충전소 {count:d}곳이 더 있고 축소해서 보고 있다"))
def crowd(overlap_page, count):
    assert count == CROWD_SIZE
    overlap_page.features += [
        _station(f"기타 {i}", OFFICE_LNG + 0.01 * (i + 1), OFFICE_LAT) for i in range(count)
    ]
    overlap_page.level = 9


@when("겹침 지도를 연다")
def open_page(overlap_page):
    pass  # 동작은 확인 단계에서 한 번에 실행한다.


@when("첫 번째 마커를 누른다")
def click_marker(overlap_page):
    overlap_page.actions.append({"type": "marker", "index": 0})


@when(parsers.parse('목록의 "{name}"을 누른다'))
def click_item(overlap_page, name):
    overlap_page.actions.append({"type": "item", "name": name})


@when(parsers.re(r'"(?P<query>[^"]+)"(을|를) 검색한다'))
def search(overlap_page, query):
    overlap_page.actions.append({"type": "search", "query": query})


@when(parsers.parse('검색 결과의 "{name}"을 고른다'))
def pick_result(overlap_page, name):
    overlap_page.actions.append({"type": "result", "name": name})


@then(parsers.re(r'마커는 (?P<count>\d+)개이고 숫자는 "(?P<label>\d+)"이다'))
def numbered_marker(overlap_page, count, label):
    result = overlap_page.result()
    assert result["markers"] == int(count)
    assert [m["label"] for m in result["markerImages"]] == [label]


@then(parsers.re(r"마커는 (?P<count>\d+)개이고 숫자가 없다"))
def plain_markers(overlap_page, count):
    result = overlap_page.result()
    assert result["markers"] == int(count)
    assert {m["label"] for m in result["markerImages"]} == {""}


@then(parsers.parse("숫자 마커는 지름 {size:d}픽셀 이상이고 수퍼차저 테두리를 가진다"))
def numbered_marker_style(overlap_page, size):
    image = overlap_page.result()["markerImages"][0]
    assert image["size"] >= size
    assert 'stroke="#cc0000"' in image["svg"]


@then(parsers.parse("팝업에는 '{text}'이 있다"))
def popup_has(overlap_page, text):
    assert text in overlap_page.result()["popup"]


@then("팝업에 펼친 상세는 없다")
def popup_collapsed(overlap_page):
    popup = overlap_page.result()["popup"]
    assert "group-item" in popup
    assert "group-detail" not in popup


@then(parsers.parse('"{name}" 아래에만 \'{text}\' 상세가 있다'))
def detail_under(overlap_page, name, text):
    popup = overlap_page.result()["popup"]
    assert popup.count('class="group-detail"') == 1
    # 항목 버튼 다음, 다음 항목 버튼 전까지가 그 항목의 영역이다.
    sections = re.split(r'(?=<button type="button" class="group-item)', popup)
    section = next(s for s in sections if f">{name}<" in s)
    assert 'class="group-detail"' in section and text in section


@then(parsers.parse('검색 결과의 구역은 "{titles}"이다'))
def section_titles(overlap_page, titles):
    found = re.findall(r'class="search-result-section-title">([^<]+)<', overlap_page.result()["search"])
    assert " > ".join(found) == titles


@then(parsers.parse('검색 결과의 "{first}"은 "{second}"보다 위에 있다'))
def result_order(overlap_page, first, second):
    html = overlap_page.result()["search"]
    assert html.index(f">{first}<") < html.index(f">{second}<")


@given(parsers.parse("{pixels:d}픽셀 떨어진 곳에도 겹친 충전소 2곳이 있다"))
def second_pair(overlap_page, pixels):
    lng = OFFICE_LNG + pixels / PIXELS_PER_DEGREE
    overlap_page.features += [_station(f"옆 충전소 {i}", lng, OFFICE_LAT) for i in (1, 2)]
