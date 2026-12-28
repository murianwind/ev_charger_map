"""저장소에 커밋된 테슬라 데이터 파일 자체를 점검하는 스텝."""
import json
import os
import re

from pytest_bdd import parsers, then, when

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")


def _no_duplicates(pairs):
    # json은 같은 키가 두 번 나오면 마지막 값만 남겨, 기존 연결이 조용히 사라진다.
    keys = [key for key, _ in pairs]
    duplicated = sorted({key for key in keys if keys.count(key) > 1})
    if duplicated:
        raise ValueError(f"중복 키: {duplicated}")
    return dict(pairs)


def _parse(text):
    return json.loads(text, object_pairs_hook=_no_duplicates)


def _read(name):
    with open(os.path.join(DATA_DIR, name), encoding="utf-8") as f:
        return _parse(f.read())


@when("저장소의 대응표를 읽으면")
def read_matches(world):
    world.data_file = _read("tesla_matches.json")


@when("저장소의 테슬라 목록을 읽으면")
def read_official(world):
    world.data_file = _read("tesla_official.json")


@then('대응표의 모든 연결은 "TE" ID에서 "TESLA-" ID 또는 빈 값으로 이어진다')
def matches_well_formed(world):
    wrong = {
        gov_id: site_id
        for gov_id, site_id in world.data_file["matches"].items()
        if not re.fullmatch(r"TE\d{6}", gov_id) or not re.fullmatch(r"(TESLA-\d+)?", site_id)
    }
    assert wrong == {}


@then("슈퍼차저 한 곳에 정부 충전소가 둘 이상 이어지지 않는다")
def matches_one_to_one(world):
    site_ids = [site_id for site_id in world.data_file["matches"].values() if site_id]
    assert sorted({i for i in site_ids if site_ids.count(i) > 1}) == []


@then("목록의 모든 항목에 이름과 주소와 국내 좌표가 있다")
def official_complete(world):
    wrong = [
        station
        for station in world.data_file["stations"]
        if not station.get("name")
        or not station.get("addr")
        or not (33 <= station.get("lat", 0) <= 39 and 124 <= station.get("lng", 0) <= 132)
    ]
    assert world.data_file["stations"] and wrong == []


@when("같은 정부 충전소 ID가 두 줄 적힌 대응표를 점검하면")
def check_duplicated(world):
    text = '{"matches": {"TE000001": "TESLA-1", "TE000001": "TESLA-2"}}'
    try:
        _parse(text)
        world.data_error = None
    except ValueError as err:
        world.data_error = str(err)


@then(parsers.parse('중복 키 "{key}"을 알리며 실패한다'))
def duplicated_reported(world, key):
    assert world.data_error and key in world.data_error
