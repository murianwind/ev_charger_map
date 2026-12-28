"""supercharge.info 슈퍼차저(기준)에 정부 API와 테슬라 웹페이지 목록을 합친다.

- 정부 API에서 운영기관이 테슬라코리아인 충전소는 지도에서 빼고 따로 보관한
  뒤(data/gov_tesla.json), 같은 곳의 주차 유무료·위치·층을 슈퍼차저에 넣는다.
- V3 미만인 슈퍼차저는 뺀다. 다만 정부 데이터가 250kW 이상이면 보여준다.
- 테슬라 웹페이지 목록(data/tesla_official.json)은 영어 이름을 한글로 바꾸고,
  supercharge.info에 아직 없는 곳을 목록 정보로 표시한다(올라오면 그쪽을 쓴다).
  자동으로 받아올 수 없어(403) 브라우저로 열어 갱신한다.
"""
import json
import math
import os
import re

from atomic_file import write_json_atomic

_DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
GOV_PATH = os.path.join(_DATA_DIR, "gov_tesla.json")
MATCHES_PATH = os.path.join(_DATA_DIR, "tesla_matches.json")
OFFICIAL_PATH = os.path.join(_DATA_DIR, "tesla_official.json")

GOV_TESLA_OPERATOR = "테슬라코리아"
MATCH_DISTANCE_M = 150
NAME_DISTANCE_M = 500
MIN_KW_WITHOUT_V3 = 250
PAID_PARKING_MARK = "주차비 있음"
LIST_ONLY_PREFIX = "TESLA-LIST-"

_HANGUL = re.compile("[가-힣]")


def _read(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_gov():
    return _read(GOV_PATH, {}).get("stations", {})


def load_matches():
    return _read(MATCHES_PATH, {})


def load_official():
    return _read(OFFICIAL_PATH, {})


def absorb_gov_tesla(geojson, refreshed_zcodes):
    """지도의 테슬라코리아 정부 충전소를 빼내 보관하고, 보관 목록 전체를 반환한다.
    이번에 새로 받은 지역(refreshed_zcodes)의 예전 보관분은 버린다."""
    refreshed = set(refreshed_zcodes)
    cache = {k: v for k, v in load_gov().items() if v.get("zcode") not in refreshed}
    kept = []
    for feature in geojson["features"]:
        props = feature["properties"]
        if props.get("isTesla") or props.get("busiNm") != GOV_TESLA_OPERATOR:
            kept.append(feature)
            continue
        lng, lat = feature["geometry"]["coordinates"]
        cache[props["statId"]] = {**props, "lat": lat, "lng": lng}
    geojson["features"] = kept
    write_json_atomic(GOV_PATH, {"stations": dict(sorted(cache.items()))}, ensure_ascii=False)
    return cache


def _distance_m(a, b):
    lat_m = (a["lat"] - b["lat"]) * 111000
    lng_m = (a["lng"] - b["lng"]) * 111000 * math.cos(math.radians(a["lat"]))
    return math.hypot(lat_m, lng_m)


def _match(sites, gov, manual):
    """{슈퍼차저 statId: 정부 충전소}. 대응표를 먼저 쓰고, 나머지는 가까운 순서로
    150m 안에서 하나씩 짝짓는다. 대응표에 빈 값이 있으면 어디에도 잇지 않는다."""
    site_ids = {s["statId"] for s in sites}
    matched = {site_id: gov[gov_id] for gov_id, site_id in manual.items() if gov_id in gov and site_id in site_ids}
    pairs = sorted(
        (_distance_m(site, station), site["statId"], gov_id)
        for site in sites
        for gov_id, station in gov.items()
        if gov_id not in manual
    )
    used = set()
    for distance, site_id, gov_id in pairs:
        if distance <= MATCH_DISTANCE_M and site_id not in matched and gov_id not in used:
            matched[site_id] = gov[gov_id]
            used.add(gov_id)
    return matched


def _list_only_sites(sites, official_stations):
    """테슬라 목록에는 있고 supercharge.info에는 아직 없는 곳. 버전을 알 수 없어
    v3는 None이다. V3 미만 사이트를 담지 않던 예전 스냅샷(v3 표시 없음)으로는
    "없는 곳"을 가릴 수 없어 아무것도 만들지 않는다."""
    if not any("v3" in site for site in sites):
        return []
    return [
        {
            "statId": f"{LIST_ONLY_PREFIX}{o['lat']:.5f}-{o['lng']:.5f}",
            "statNm": o["name"],
            "addr": o.get("addr", ""),
            "addrDetail": "",
            "location": "",
            "useTime": "",
            "hours": {"kind": "unknown"},
            "busiNm": "테슬라",
            "busiCall": "",
            "parkingFree": "",
            "limitYn": "N",
            "limitDetail": "",
            "floorType": "",
            "floorNum": "",
            "isTesla": True,
            "teslaSummary": "충전기 정보 확인 전",
            "lat": o["lat"],
            "lng": o["lng"],
            "chargers": [],
            "v3": None,
        }
        for o in official_stations
        if all(_distance_m(o, site) > NAME_DISTANCE_M for site in sites)
    ]


def _open_and_list_only(sites, official_stations):
    """지도에 올릴 후보. 휴업·폐쇄 사이트는 "목록에만 있는 곳"을 가릴 때만 쓴다."""
    open_sites = [site for site in sites if not site.get("closed")]
    return open_sites + _list_only_sites(sites, official_stations)


def unmatched_gov(sites, gov, matches, official):
    """어느 슈퍼차저에도 이어지지 않은 정부 충전소("statId 이름"). 대응표에 빈 값으로
    둔 곳(잇지 않기)과 no_site에 적은 곳(지금은 슈퍼차저가 없어 알림만 끄기)은 뺀다.
    no_site에 적은 곳은 나중에 가까운 슈퍼차저가 생기면 자동으로 이어진다."""
    manual = matches.get("matches", {})
    sites = _open_and_list_only(sites, official.get("stations", []))
    used = {id(station) for station in _match(sites, gov, manual).values()}
    return [
        f"{gov_id} {station.get('statNm', '')}"
        for gov_id, station in sorted(gov.items())
        if id(station) not in used and manual.get(gov_id) != "" and gov_id not in matches.get("no_site", [])
    ]


def _max_kw(station):
    values = [float(c.get("output") or 0) for c in station.get("chargers", [])]
    return max(values, default=0)


def _official_name(site, official_stations):
    near = [(_distance_m(site, o), o["name"]) for o in official_stations if _HANGUL.search(o["name"])]
    distance, name = min(near, default=(None, ""))
    return name if distance is not None and distance <= NAME_DISTANCE_M else ""


def _with_suffix(name):
    return name if "수퍼차저" in name or "슈퍼차저" in name else f"{name} 수퍼차저"


def merge(sites, gov, matches, official):
    """지도에 올릴 슈퍼차저 station 목록을 만든다. 입력은 바꾸지 않는다."""
    official_stations = official.get("stations", [])
    sites = _open_and_list_only(sites, official_stations)
    matched = _match(sites, gov, matches.get("matches", {}))
    names = matches.get("names", {})
    merged = []
    for site in sites:
        station = matched.get(site["statId"])
        result = dict(site)
        # v3 표시가 없는 예전 스냅샷은 V3 이상만 담고 있었다.
        # None은 목록에만 있어 버전을 모르는 곳 — 정부 데이터가 250kW 미만이라고
        # 할 때만 뺀다.
        version = result.pop("v3", True)
        if not version:
            too_slow = station is not None and _max_kw(station) < MIN_KW_WITHOUT_V3
            if too_slow or (version is False and station is None):
                continue
        if not version and station is not None:
            result["teslaSummary"] = f"충전기 {len(station['chargers'])}개 최대 {_max_kw(station):.0f}kW"

        official_name = _official_name(site, official_stations)
        parking = "N" if PAID_PARKING_MARK in f"{site['statNm']} {official_name}" else ""
        if station is not None:
            parking = station.get("parkingFree") or parking
            for key in ("location", "addrDetail", "floorType", "floorNum"):
                result[key] = station.get(key) or result.get(key, "")
        result["parkingFree"] = parking

        if result["statId"] in names:
            result["statNm"] = names[result["statId"]]
        elif not _HANGUL.search(result["statNm"]):
            better = (station or {}).get("statNm") or official_name
            if better:
                result["statNm"] = _with_suffix(better)
        if result["statId"].startswith(LIST_ONLY_PREFIX):
            result["statNm"] = _with_suffix(result["statNm"])
        merged.append(result)
    return merged


def unreviewed_site_ids(sites, official):
    """테슬라 목록과 대조한 적 없는 사이트. 대조 기록이 없으면 알리지 않는다."""
    reviewed = set(official.get("siteIds", []))
    if not reviewed:
        return []
    return [s["statId"] for s in sites if s["statId"] not in reviewed]
