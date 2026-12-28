"""저장소에 커밋된 테슬라 데이터 파일 자체를 점검하는 스텝."""
import json
import os
import re

from pytest_bdd import then, when

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")


def _read(name):
    with open(os.path.join(DATA_DIR, name), encoding="utf-8") as f:
        return json.load(f)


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
