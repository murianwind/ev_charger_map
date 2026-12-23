"""geojson_store 시나리오의 스텝. 지도 파일은 conftest의 world fixture가 임시 폴더로 돌려둔다."""
import os
import types

import pytest
from pytest_bdd import given, parsers, then, when

import geojson_store
from support import REGIONS


def _station(statId, zcode, **extra):
    return {"statId": statId, "statNm": statId, "zcode": zcode, "isTesla": False, "lat": 36.0, "lng": 127.0,
            "chargers": [], **extra}


def _feature(statId, zcode, **extra):
    return geojson_store.station_to_feature(_station(statId, zcode, **extra))


def _tesla_feature(index):
    return geojson_store.station_to_feature(_station(f"TESLA-{index}", None, isTesla=True))


@pytest.fixture
def store_case(world):
    return types.SimpleNamespace(removed=None)


def _update_map(change):
    geojson = geojson_store.load_geojson()
    result = change(geojson)
    geojson_store.save_geojson(geojson)
    return result


@given(parsers.parse("지도에 부산 {busan:d}개소, 대전 {daejeon:d}개소, 슈퍼차저 {tesla:d}개소가 있다"))
def map_with_regions_and_tesla(store_case, busan, daejeon, tesla):
    features = [_feature(f"OLD-26-{i}", "26") for i in range(busan)]
    features += [_feature(f"OLD-30-{i}", "30") for i in range(daejeon)]
    features += [_tesla_feature(i) for i in range(tesla)]
    geojson_store.save_geojson({"type": "FeatureCollection", "features": features})


@given(parsers.parse("지도에 지역 코드가 없는 항목이 {count:d}개 있다"))
def map_with_codeless_items(store_case, count):
    def add(geojson):
        for i in range(count):
            feature = _feature(f"SAMPLE-{i}", None)
            del feature["properties"]["zcode"]
            geojson["features"].append(feature)
    _update_map(add)


@given(parsers.parse('지도에 유효하지 않은 지역 코드("{zcode}")의 항목이 {count:d}개 있다'))
def map_with_invalid_zcode_items(store_case, zcode, count):
    _update_map(lambda g: g["features"].extend(_feature(f"BAD-{i}", zcode) for i in range(count)))


@when(parsers.parse("부산을 새 충전소 {count:d}개소로 교체하면"))
def replace_busan(store_case, count):
    stations = [_station(f"NEW-26-{i}", "26") for i in range(count)]
    _update_map(lambda g: geojson_store.replace_regions(g, ["26"], stations))


@when(parsers.parse("슈퍼차저를 새 {count:d}개소로 교체하면"))
def replace_tesla(store_case, count):
    stations = [_station(f"TESLA-NEW-{i}", None, isTesla=True) for i in range(count)]
    _update_map(lambda g: geojson_store.replace_tesla(g, stations))


@when("부산과 대전만 유효한 지역으로 두고 오래된 항목을 정리하면")
def prune_orphans(store_case):
    def prune(geojson):
        _geojson, store_case.removed = geojson_store.prune_orphaned(geojson, {"26", "30"})
    _update_map(prune)


@then(parsers.parse("정리된 항목은 {count:d}개다"))
def removed_count(store_case, count):
    assert store_case.removed == count


@given(parsers.parse('{region}이 "{since}"부터 재시도 대기 중이다'))
def region_pending_since(store_case, region, since):
    _update_map(lambda g: geojson_store.mark_pending(g, [REGIONS[region][0]], since))


@when(parsers.parse('"{now}"에 {region}의 갱신이 다시 실패하면'))
def region_fails_again(store_case, now, region):
    _update_map(lambda g: geojson_store.mark_pending(g, [REGIONS[region][0]], now))


@when(parsers.parse("{region}의 갱신에 성공하면"))
def region_succeeds(store_case, region):
    _update_map(lambda g: geojson_store.clear_pending(g, [REGIONS[region][0]]))


@then(parsers.parse('{region}의 재시도 대기는 "{since}"부터이고 시도는 {attempts:d}번이다'))
def pending_entry_is(store_case, region, since, attempts):
    entry = geojson_store.load_geojson()["meta"]["pendingRegions"][REGIONS[region][0]]
    assert entry == {"since": since, "attempts": attempts}


@when(parsers.parse("부산을 새 충전소 {count:d}개소로 교체하다 실패하면"))
def replace_busan_fails(store_case, count):
    stations = [_station(f"NEW-26-{i}", "26") for i in range(count)]
    with pytest.raises(OSError):
        _update_map(lambda g: geojson_store.replace_regions(g, ["26"], stations))


@then("지도 폴더에 임시 파일이 남지 않는다")
def no_map_temp_files(store_case):
    folder = os.path.dirname(geojson_store.GEOJSON_PATH)
    assert os.listdir(folder) == [os.path.basename(geojson_store.GEOJSON_PATH)]


@then("지도 파일은 다른 사용자도 읽을 수 있다")
def map_file_world_readable(store_case):
    # 임시 파일(mkstemp)은 0600으로 만들어지므로, 바꿔 넣은 뒤에도 웹 서버 등 다른
    # 사용자가 읽을 수 있는 권한이어야 한다.
    assert os.stat(geojson_store.GEOJSON_PATH).st_mode & 0o044 == 0o044
