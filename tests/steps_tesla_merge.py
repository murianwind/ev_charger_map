"""슈퍼차저 병합(tesla_merge) 시나리오의 스텝."""
import json

from pytest_bdd import given, parsers, then, when

import geojson_store
import tesla_merge

BASE_LAT, BASE_LNG = 37.5, 127.0


def _north(meters):
    return BASE_LAT + meters / 111000


def _state(world):
    if not hasattr(world, "merge"):
        world.merge = {"sites": [], "gov": {}, "matches": {}, "official": []}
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
        state["sites"], state["gov"], {"matches": state["matches"]}, {"stations": state["official"]}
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
