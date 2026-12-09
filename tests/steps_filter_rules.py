"""충전소 제외 규칙(filter_rules.json)과 제외 로그 시나리오의 스텝."""
import json
import types

import pytest
from pytest_bdd import given, parsers, then, when

import filter_rules
import gov_charger_api
from support import gov_item


@pytest.fixture
def rules_case(monkeypatch):
    monkeypatch.delenv("KAKAO_REST_API_KEY", raising=False)
    return types.SimpleNamespace(items=[], stations=None, out="", rules=None)


@given("정부 API 항목이 임직원 전용 충전소 2곳, 불가 문구 충전소 1곳, 정상 충전소 1곳이다")
def items_with_text_exclusions(rules_case):
    items = [gov_item("부산", i) for i in range(4)]
    items[0]["limitDetail"] = items[1]["limitDetail"] = "임직원 전용"
    items[2]["limitDetail"] = "일반차량 이용불가"
    rules_case.items = items


@given("정부 API 항목이 전기차 전용 문구 충전소 2곳, 입주민 한정 문구 충전소 1곳, 문구 없는 충전소 1곳이다")
def items_with_benign_phrase(rules_case):
    items = [gov_item("부산", i) for i in range(4)]
    items[0]["limitDetail"] = items[1]["limitDetail"] = "전기차 전용 주차구역"
    items[2]["limitDetail"] = "전기차 전용 입주민 한정"  # 예외 문구를 지워도 '입주민'에 걸려 제외된다
    rules_case.items = items


@given(parsers.parse('정부 API 항목이 "{limit_detail}" 문구 충전소 {count:d}곳이다'))
def items_with_limit_detail(rules_case, limit_detail, count):
    # 여러 번 부르면 항목이 이어서 쌓인다(충전소 ID가 겹치지 않게 번호를 이어 붙인다).
    start = len(rules_case.items)
    rules_case.items += [{**gov_item("부산", start + i), "limitDetail": limit_detail} for i in range(count)]


@given(
    parsers.re(r'정부 API 항목이 이용제한 사유 "(?P<limit_detail>.*)", 이용시간 "(?P<use_time>.*)"인 충전소 (?P<count>\d+)곳이다')
)
def items_with_both_fields(rules_case, limit_detail, use_time, count):
    # 이용제한 사유를 비워 두는 경우가 있어 빈 문자열도 받는 정규식을 쓴다.
    start = len(rules_case.items)
    rules_case.items += [
        {**gov_item("부산", start + i), "limitDetail": limit_detail, "useTime": use_time} for i in range(int(count))
    ]


@when("충전소 목록을 만들면")
def build_stations(rules_case, capsys):
    rules_case.stations = gov_charger_api.build_stations(rules_case.items)
    rules_case.out = capsys.readouterr().out


@then(parsers.parse("충전소 목록은 {count:d}곳이다"))
def station_count(rules_case, count):
    assert len(rules_case.stations) == count


@then(parsers.parse('로그에 "{keyword}" 사유로 제외된 충전소 {count:d}곳이 적혀 있다'))
def exclusion_logged(rules_case, keyword, count):
    assert f"{keyword} {count}곳" in rules_case.out


@then("제외된 충전소의 이름이 예시로 로그에 적혀 있다")
def exclusion_samples_logged(rules_case):
    assert "예: 부산 새 충전소 0, 부산 새 충전소 1" in rules_case.out


@then(parsers.parse('로그에 "{phrase}" 예외 문구로 제외를 면한 충전소 {count:d}곳이 적혀 있다'))
def rescue_logged(rules_case, phrase, count):
    line = next(l for l in rules_case.out.splitlines() if l.startswith("예외 문구로 제외를 면한 충전소:"))
    assert f"{phrase} {count}곳(예: " in line, line


def _text_line(rules_case, keyword):
    prefix = f"제외 문구[{keyword}]: "
    return next(l for l in rules_case.out.splitlines() if l.startswith(prefix))[len(prefix):]


@then(parsers.parse('로그의 "{keyword}" 제외 문구에 "{text}" {count:d}곳이 적혀 있다'))
def excluded_text_logged(rules_case, keyword, text, count):
    assert f"{text} {count}곳" in _text_line(rules_case, keyword)


@then(parsers.parse('로그의 "{keyword}" 제외 문구에 "{text}"은 없다'))
def excluded_text_not_logged(rules_case, keyword, text):
    assert text not in _text_line(rules_case, keyword)


@then(parsers.parse('로그의 "{keyword}" 제외 문구는 "{text}" {count:d}곳으로 시작한다'))
def excluded_text_logged_first(rules_case, keyword, text, count):
    assert _text_line(rules_case, keyword).startswith(f"{text} {count}곳")


@then(parsers.parse('로그의 "{keyword}" 제외 문구는 "{suffix}"으로 끝난다'))
def excluded_text_logged_suffix(rules_case, keyword, suffix):
    assert _text_line(rules_case, keyword).endswith(suffix)


@then(parsers.parse('로그의 "{keyword}" 제외 문구는 40자 안으로 줄어 "…"로 끝난다'))
def excluded_text_shortened(rules_case, keyword):
    text = _text_line(rules_case, keyword).rsplit(" ", 1)[0]  # 뒤의 "1곳"을 뗀 문구
    assert text.endswith("…") and len(text) <= 40, text


@then("제외를 면한 충전소의 이름이 예시로 로그에 적혀 있다")
def rescue_samples_logged(rules_case):
    assert "예: 부산 새 충전소 0, 부산 새 충전소 1" in rules_case.out


@then("정상 충전소는 제외 로그에 없다")
def normal_station_not_logged(rules_case):
    assert "부산 새 충전소 3" not in rules_case.out


@when("제외 규칙 파일을 읽으면")
def read_rules_file(rules_case):
    rules_case.rules = json.loads(filter_rules.RULES_PATH.read_text(encoding="utf-8"))


def _entries(rules_case):
    for section in ("non_open_keywords", "benign_phrases", "restricted_name_keywords"):
        for entry in rules_case.rules[section]:
            yield section, entry


@then("모든 키워드와 예외 문구에 설명이 있다")
def every_entry_has_reason(rules_case):
    entries = list(_entries(rules_case))
    assert entries
    for section, entry in entries:
        assert (entry.get("keyword") or entry.get("phrase")), (section, entry)
        assert entry.get("reason", "").strip(), (section, entry)


@then("키워드에 중복이 없다")
def no_duplicate_keywords(rules_case):
    for section in ("non_open_keywords", "restricted_name_keywords"):
        words = [entry["keyword"] for entry in rules_case.rules[section]]
        assert len(words) == len(set(words)), section


@then("예외 문구는 모두 어떤 키워드를 포함한다")
def benign_phrases_contain_a_keyword(rules_case):
    keywords = [entry["keyword"] for entry in rules_case.rules["non_open_keywords"]]
    for entry in rules_case.rules["benign_phrases"]:
        assert any(keyword in entry["phrase"] for keyword in keywords), entry
