"""슈퍼차저 병합(tesla_merge) 시나리오의 스텝."""
import json

from pytest_bdd import given, parsers, then, when

import fetch_chargers
import geojson_store
import tesla_merge
from support import REGIONS, gov_item, page

BASE_LAT, BASE_LNG = 37.5, 127.0


def _north(meters):
    return BASE_LAT + meters / 111000


def _state(world):
    if not hasattr(world, "merge"):
        world.merge = {"sites": [], "gov": {}, "matches": {}, "official": [], "no_site": []}
    return world.merge


def _site(world, name, v3):
    _state(world)["sites"].append(
        {"statId": "TESLA-1", "statNm": name, "lat": BASE_LAT, "lng": BASE_LNG, "v3": v3,
         "teslaSummary": "충전기 6개", "parkingFree": "", "location": "", "addrDetail": "",
         "floorType": "", "floorNum": "", "isTesla": True, "chargers": []}
    )


@given(parsers.re(r'V3 슈퍼차저 "(?P<name>.+)"가 있다'))
def v3_site(world, name):
    _site(world, name, True)


@given(parsers.re(r'V3 미만 슈퍼차저 "(?P<name>.+)"가 있다'))
def old_site(world, name):
    _site(world, name, False)


@given(parsers.re(r'(?P<meters>\d+)m 떨어진 곳에 주차가 "(?P<parking>.)"이고 (?P<kw>\d+)kW인 테슬라코리아 충전소 "(?P<stat_id>.+)"이 있다'))
def gov_station(world, meters, parking, kw, stat_id):
    _state(world)["gov"][stat_id] = {
        "statId": stat_id, "statNm": f"정부 충전소 {stat_id}", "lat": _north(int(meters)), "lng": BASE_LNG,
        "parkingFree": parking, "location": "상업시설 주차장", "addrDetail": "", "floorType": "B",
        "floorNum": "2", "chargers": [{"output": kw}, {"output": kw}],
    }


@given(parsers.parse('대응표가 "{gov_id}"을 "{site_id}"에 잇는다'))
def manual_match(world, gov_id, site_id):
    _state(world)["matches"][gov_id] = site_id


@given(parsers.parse('테슬라 목록에 {meters:d}m 떨어진 "{name}"이 있다'))
def official_entry(world, meters, name):
    _state(world)["official"].append({"name": name, "lat": _north(meters), "lng": BASE_LNG})


@when("슈퍼차저를 합치면")
def do_merge(world):
    state = _state(world)
    world.merged = tesla_merge.merge(
        state["sites"], state["gov"], {"matches": state["matches"], "no_site": state["no_site"]}, {"stations": state["official"]}
    )


@then(parsers.parse("합친 슈퍼차저는 {count:d}개소다"))
def merged_count(world, count):
    assert len(world.merged) == count


@then(parsers.re(r'첫 슈퍼차저의 주차는 "(?P<parking>.*)"이고 상세 위치는 "(?P<location>.*)"이며 층은 "(?P<floor>.*)"이다'))
def merged_parking(world, parking, location, floor):
    first = world.merged[0]
    assert first["parkingFree"] == parking
    assert first["location"] == location
    assert first["floorType"] + first["floorNum"] == floor


@then(parsers.parse('첫 슈퍼차저의 요약은 "{summary}"이다'))
def merged_summary(world, summary):
    assert world.merged[0]["teslaSummary"] == summary


@then(parsers.parse('첫 슈퍼차저의 이름은 "{name}"이다'))
def merged_name(world, name):
    assert world.merged[0]["statNm"] == name


def _gov_tesla_features():
    return [f for f in geojson_store.load_geojson()["features"]
            if f["properties"].get("busiNm") == "테슬라코리아"]


@given(parsers.parse("지도에 테슬라코리아 정부 충전소가 {count:d}개소 있다"))
def map_has_gov_tesla(world, count):
    geojson = geojson_store.load_geojson()
    geojson["features"] += [
        geojson_store.station_to_feature(
            {"statId": f"TE{i}", "statNm": "테슬라", "busiNm": "테슬라코리아", "zcode": "11",
             "isTesla": False, "lat": 37.5, "lng": 127.0, "chargers": []}
        )
        for i in range(count)
    ]
    geojson_store.save_geojson(geojson)


@then("지도에 테슬라코리아 정부 충전소는 없다")
def map_has_no_gov_tesla(world):
    assert _gov_tesla_features() == []


@then(parsers.parse("보관한 테슬라코리아 충전소는 {count:d}개소다"))
def cache_count(world, count):
    assert len(tesla_merge.load_gov()) == count


@given(parsers.parse("supercharge.info가 한국 내 운영중 V2 {count:d}개소를 응답한다"))
def responds_v2(world, count):
    world.tesla_sites = [
        {"id": i, "name": f"Old {i}", "status": "OPEN", "address": {"country": "South Korea"},
         "gps": {"latitude": 37.5, "longitude": 127.0}, "stalls": {"v2": 4}, "stallCount": 4,
         "powerKilowatt": 120}
        for i in range(count)
    ]


@then(parsers.parse("스냅샷 {index:d}번은 V3 미만이다"))
def snapshot_is_old(world, index):
    import tesla_snapshot

    assert tesla_snapshot.load_snapshot()["stations"][index]["v3"] is False


@given(parsers.parse('테슬라 목록이 확인한 사이트는 "{stat_id}"이다'))
def reviewed_sites(world, capsys, stat_id):
    with open(tesla_merge.OFFICIAL_PATH, "w", encoding="utf-8") as f:
        json.dump({"siteIds": [stat_id], "stations": []}, f)


@then(parsers.parse('로그에 "{text}"이 있다'))
def log_has(world, capsys, text):
    assert text in capsys.readouterr().out


@given(parsers.parse('"{gov_id}"은 짝이 될 슈퍼차저가 없다고 적어 두었다'))
def no_site(world, gov_id):
    _state(world)["no_site"].append(gov_id)


@when("짝이 없는 충전소를 찾으면")
def find_unmatched(world):
    state = _state(world)
    world.unmatched = tesla_merge.unmatched_gov(state["sites"], state["gov"], {"matches": state["matches"], "no_site": state["no_site"]}, {"stations": state["official"]})


@given(parsers.parse('대응표가 "{gov_id}"을 ""에 잇는다'))
def block_match(world, gov_id):
    _state(world)["matches"][gov_id] = ""


@then(parsers.re(r'짝이 없는 충전소는 "(?P<expected>.*)"이다'))
def unmatched_is(world, expected):
    assert ", ".join(world.unmatched) == expected


@given(parsers.parse("정부 API가 {region}은 {count:d}개소를 응답하고 그중 {tesla:d}개소는 테슬라코리아다"))
def gov_with_tesla(world, region, count, tesla):
    items = [gov_item(region, i) for i in range(count)]
    for item in items[:tesla]:
        item["busiNm"] = "테슬라코리아"
    world.gov_api.region_plans[REGIONS[region][0]] = lambda page_no, _call: page(
        items if page_no == 1 else [], count
    )


@then(parsers.parse("{region}의 지역별 개소 수는 {count:d}다"))
def region_count(world, region, count):
    updates = geojson_store.load_geojson()["meta"]["regionUpdates"]
    assert updates[REGIONS[region][0]]["count"] == count


@given(parsers.parse('보관 목록에 {region}의 테슬라코리아 충전소 "{stat_id}"이 있다'))
def cached_gov(world, region, stat_id):
    zcode, _addr, lat, lng = REGIONS[region]
    with open(tesla_merge.GOV_PATH, "w", encoding="utf-8") as f:
        json.dump({"stations": {stat_id: {"statId": stat_id, "zcode": zcode, "lat": lat, "lng": lng, "chargers": []}}}, f)


@when("부산을 갱신하지 않고 슈퍼차저를 합치면")
def merge_without_refresh(world):
    fetch_chargers.merge_tesla_snapshot(geojson_store.load_geojson(), [])


@given("120m 간격의 V3 슈퍼차저 2곳과 그 곁의 테슬라코리아 충전소 2곳이 있다")
def two_pairs(world):
    state = _state(world)
    for site_id, gov_id, parking, meters in (("TESLA-1", "TE1", "Y", 0), ("TESLA-2", "TE2", "N", 120)):
        state["sites"].append({"statId": site_id, "statNm": "강남", "lat": _north(meters), "lng": BASE_LNG, "v3": True})
        state["gov"][gov_id] = {"statNm": gov_id, "lat": _north(meters + 20), "lng": BASE_LNG,
                                "parkingFree": parking, "chargers": []}


@then("각 슈퍼차저는 가까운 충전소의 주차를 하나씩 받는다")
def each_gets_own(world):
    assert [s["parkingFree"] for s in world.merged] == ["Y", "N"]


@then(parsers.re(r'목록 충전소 "(?P<name>.+)"의 주차는 "(?P<parking>.*)"이고 요약은 "(?P<summary>.+)"이다'))
def list_only_station(world, name, parking, summary):
    found = next(s for s in world.merged if s["statNm"] == name)
    assert found["statId"].startswith("TESLA-LIST-")
    assert (found["parkingFree"], found["teslaSummary"], found["isTesla"]) == (parking, summary, True)


@given("버전 표시가 없는 예전 스냅샷의 슈퍼차저가 있다")
def old_snapshot_site(world):
    _site(world, "강남 수퍼차저", True)
    del _state(world)["sites"][-1]["v3"]


@given(parsers.parse("{meters:d}m 떨어진 곳에 휴업 중인 사이트가 있다"))
def closed_site(world, meters):
    _state(world)["sites"].append({"statId": "TESLA-9", "lat": _north(meters), "lng": BASE_LNG, "closed": True})


@given("supercharge.info가 한국 내 운영중 V3 이상 1개소와 휴업 1개소를 응답한다")
def responds_with_closed(world):
    def site(i, status):
        return {"id": i, "name": f"Site {i}", "status": status, "address": {"country": "South Korea"},
                "gps": {"latitude": 37.5 + i / 100, "longitude": 127.0}, "stalls": {"v3": 4},
                "stallCount": 4, "powerKilowatt": 250}

    world.tesla_sites = [site(0, "OPEN"), site(1, "CLOSED_TEMP")]


@then(parsers.parse("스냅샷 {index:d}번은 휴업이다"))
def snapshot_closed(world, index):
    import tesla_snapshot

    assert tesla_snapshot.load_snapshot()["stations"][index]["closed"] is True


@given(parsers.parse("이전 스냅샷의 {index:d}번은 휴업 항목이다"))
def previous_closed(world, index):
    import tesla_snapshot

    tesla_snapshot.save_snapshot(
        [{"statId": f"TESLA-{index}", "lat": 37.5, "lng": 127.0, "closed": True}], "2026-12-28T04:00:00+09:00"
    )


@given(parsers.parse("supercharge.info가 휴업 {count:d}개소만 응답한다"))
def responds_only_closed(world, capsys, count):
    responds_v2(world, count)
    for site in world.tesla_sites:
        site["status"] = "CLOSED_TEMP"


@then(parsers.parse("휴업이 아닌 슈퍼차저가 {count:d}개소 저장된다"))
def open_saved(world, count):
    import tesla_snapshot

    stations = tesla_snapshot.load_snapshot()["stations"]
    assert len([s for s in stations if not s.get("closed")]) == count


@then(parsers.parse('로그에 "{text}"가 없다'))
def log_lacks(world, capsys, text):
    assert text not in capsys.readouterr().out
