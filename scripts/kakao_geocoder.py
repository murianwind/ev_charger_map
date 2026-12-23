"""카카오 로컬 API(주소 검색)로, 정부 API가 준 좌표가 실제 주소와 맞는지
검증하고 필요하면 보정한다.

한국환경공단 API는 위/경도 값 자체가 틀린 경우가 있다 (예: 주소는 대전인데
좌표는 이천 근방). 매일 갱신하는 지역이 전국이 아니라 하루치 분량(몇백~천
개소 수준)이라, 충전소마다 지오코딩을 해도 카카오 로컬 API의 무료 한도
(하루 30만 건)에 전혀 부담이 없다.

KAKAO_REST_API_KEY 환경변수가 없으면 지오코딩 자체를 건너뛴다(선택 사항 —
설정 안 해도 나머지 파이프라인은 정상 동작하고, address_parser의 대략적인
도(道) 사각형 검증만으로 최소한의 안전망을 유지한다).
"""
import os
import urllib.parse
from math import asin, cos, radians, sin, sqrt

from http_client import fetch_json

KAKAO_GEOCODE_URL = "https://dapi.kakao.com/v2/local/search/address.json"
KAKAO_COORD2ADDR_URL = "https://dapi.kakao.com/v2/local/geo/coord2address.json"
KAKAO_KEYWORD_SEARCH_URL = "https://dapi.kakao.com/v2/local/search/keyword.json"

# 이 거리(km)보다 많이 벌어지면 원본 좌표를 못 믿을 걸로 보고 카카오 좌표로
# 교체한다. GPS 오차나 지오코딩 자체의 오차 범위를 감안한 여유값이다.
MISMATCH_THRESHOLD_KM = 3.0

# 카카오 API는 평소 1초 안에 응답한다. 장애 때 충전소 수천 곳이 저마다 긴
# 시간 초과를 기다리면 갱신 작업이 몇 시간씩 러너를 붙잡으므로, 짧게
# 기다리고, 연속으로 이만큼 실패하면 이번 실행에서는 더 호출하지 않는다.
KAKAO_TIMEOUT_SEC = 10
MAX_CONSECUTIVE_FAILURES = 5
_consecutive_failures = 0

# 좌표 근처에서 이 키워드로 장소를 검색해 실제 등록된 한글 이름을 찾는다
# (예: 테슬라 슈퍼차저의 영문 사이트명을 한글 장소명으로 대체하기 위함).
NEARBY_PLACE_SEARCH_RADIUS_M = 300


def _haversine_km(lat1, lng1, lat2, lng2):
    r = 6371
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * r * asin(sqrt(a))


class KakaoUnavailableError(Exception):
    """카카오에 물어보지 못했다(키 없음, 호출 실패, 연속 실패로 호출 중단).
    "물어봤는데 결과가 없다"와 구분하기 위한 예외다 — 결과 없음은 None이다."""


def _kakao_documents(url):
    """카카오 API를 호출해 documents 리스트를 반환한다(결과가 없으면 빈 리스트).
    키가 없거나, 호출이 실패하거나, 연속 실패로 호출을 멈춘 상태면
    KakaoUnavailableError를 낸다 — 호출부가 "실패"와 "결과 없음"을 구분해
    다르게 처리할 수 있게 하기 위함이다.
    """
    global _consecutive_failures
    key = os.environ.get("KAKAO_REST_API_KEY")
    if not key:
        raise KakaoUnavailableError("KAKAO_REST_API_KEY가 설정되지 않았습니다")
    if _consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
        raise KakaoUnavailableError("연속 실패로 이번 실행에서는 카카오 호출을 멈췄습니다")
    try:
        data = fetch_json(
            url, extra_headers={"Authorization": f"KakaoAK {key}"}, timeout_sec=KAKAO_TIMEOUT_SEC
        )
    except Exception as err:  # noqa: BLE001 - 어떤 이유로 실패하든 "물어보지 못함"으로 통일한다
        _consecutive_failures += 1
        if _consecutive_failures == MAX_CONSECUTIVE_FAILURES:
            print(f"경고: 카카오 API가 {MAX_CONSECUTIVE_FAILURES}번 연속 실패 — 이번 실행에서는 더 호출하지 않습니다.")
        raise KakaoUnavailableError(str(err)) from err
    _consecutive_failures = 0
    return data.get("documents") or []


def geocode_address(addr):
    """addr 문자열을 지오코딩해서 (lat, lng)을 반환한다. 키가 없거나
    실패하거나 결과가 없으면 None을 반환한다(호출부가 원본 좌표를 유지하도록).
    """
    if not addr:
        return None
    url = f"{KAKAO_GEOCODE_URL}?query={urllib.parse.quote(addr)}"
    try:
        documents = _kakao_documents(url)
    except KakaoUnavailableError:
        return None  # 좌표 검증은 선택 사항이라 실패해도 원본 좌표로 진행한다
    if not documents:
        return None

    doc = documents[0]
    try:
        return float(doc["y"]), float(doc["x"])  # 카카오는 x=경도, y=위도
    except (KeyError, TypeError, ValueError):
        return None


def reverse_geocode(lat, lng):
    """좌표를 한글 주소로 변환한다 (도로명주소 우선, 없으면 지번주소).
    결과가 없으면 None, 카카오에 물어보지 못했으면 KakaoUnavailableError —
    테슬라 슈퍼차저처럼 영문 주소만 있는 데이터를 한글 주소로 바꿔 표시하기
    위한 용도다.
    """
    url = f"{KAKAO_COORD2ADDR_URL}?x={lng}&y={lat}"
    documents = _kakao_documents(url)
    if not documents:
        return None

    doc = documents[0]
    road_address = doc.get("road_address") or {}
    if road_address.get("address_name"):
        return road_address["address_name"]

    address = doc.get("address") or {}
    return address.get("address_name") or None


def find_nearby_place_name(lat, lng, keyword, accept=None, radius_m=NEARBY_PLACE_SEARCH_RADIUS_M):
    """좌표 근처(radius_m 이내)에서 keyword로 장소를 검색해, 가까운 순으로
    accept(document)를 만족하는 첫 결과의 실제 등록된 이름(한글)을 반환한다.
    accept가 없으면 가장 가까운 결과를 쓴다. 이건 번역이 아니라 "이 위치에
    카카오맵상 등록된 장소가 있는지" 찾는 것이다 — 맞는 장소가 없으면 None,
    카카오에 물어보지 못했으면 KakaoUnavailableError를 낸다.
    """
    if not keyword:
        return None
    params = urllib.parse.urlencode(
        {"query": keyword, "x": lng, "y": lat, "radius": radius_m, "sort": "distance"}
    )
    url = f"{KAKAO_KEYWORD_SEARCH_URL}?{params}"
    for document in _kakao_documents(url):
        if accept is None or accept(document):
            return document.get("place_name") or None
    return None


def verify_and_correct(addr, lat, lng):
    """카카오 지오코딩 결과와 비교해 필요하면 좌표를 교체한다.

    반환값: (최종 lat, 최종 lng, status)
    status:
      - "verified"    : 카카오 결과와 충분히 가까워서 원본 좌표를 그대로 씀
      - "corrected"    : 카카오 좌표로 교체함
      - "unavailable" : 지오코딩 실패(키 미설정/주소 인식 불가 등) — 검증 못 함
    """
    geocoded = geocode_address(addr)
    if geocoded is None:
        return lat, lng, "unavailable"

    glat, glng = geocoded
    if _haversine_km(lat, lng, glat, glng) > MISMATCH_THRESHOLD_KM:
        return glat, glng, "corrected"
    return lat, lng, "verified"
