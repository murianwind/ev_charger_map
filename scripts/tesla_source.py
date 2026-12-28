"""supercharge.info(테슬라 슈퍼차저 커뮤니티 오픈 데이터베이스) 전용 로직."""
import os

from http_client import fetch_json
from kakao_geocoder import KakaoUnavailableError, find_nearby_place_name, reverse_geocode
from operating_hours import parse_use_time

SUPERCHARGE_INFO_URL = "https://supercharge.info/service/supercharge/allSites"

# 전 세계 사이트를 한 번에 내려주는 큰 응답이고 서버가 느릴 때가 많아서,
# 다른 API보다 훨씬 길게 기다리고 압축 전송을 요청한다.
SUPERCHARGE_INFO_TIMEOUT_SEC = 240

# supercharge.info의 stalls 필드 키 -> 표시 라벨
STALL_VERSION_LABELS = {
    "v2": "V2",
    "v3": "V3",
    "v4": "V4",
    "urban": "Urban",
    "other": "기타",
}

# 카카오맵에 등록된 실제 장소명은 "OO 수퍼차저(DC콤보) 전기차충전소 (테슬라전용)"처럼
# "수퍼차저" 뒤에 커넥터 타입/카테고리 설명이 덧붙는 경우가 많다. 이 정보는
# 팝업에 이미 배지/커넥터 목록으로 따로 나오니 중복이라, "수퍼차저"까지만
# 남기고 뒤는 잘라낸다. 표기가 "슈퍼차저"인 경우도 대비해둔다.
_SUPERCHARGER_KEYWORDS = ("수퍼차저", "슈퍼차저")


def _truncate_after_supercharger(name):
    for keyword in _SUPERCHARGER_KEYWORDS:
        idx = name.find(keyword)
        if idx != -1:
            return name[: idx + len(keyword)]
    return name


# 근처에서 "테슬라"로 찾은 장소가 매장·서비스센터 같은 관계없는 곳일 수 있어서,
# 이름이나 분류로 충전소임이 확인되는 장소만 채택한다. 카카오 표기가
# "전기차충전소"/"전기차 충전소"로 섞여 있어 공백을 빼고 비교한다.
# "카카오T 테슬라충전소 오토파크점 주차장"처럼 분류는 주차장이어도 이름에
# "테슬라충전소"가 들어간 곳은 실제 충전소다.
_CHARGER_PLACE_KEYWORDS = (*_SUPERCHARGER_KEYWORDS, "전기차충전소", "테슬라충전소")


def _is_charger_place(document):
    text = f"{document.get('place_name') or ''} {document.get('category_name') or ''}".replace(" ", "")
    return any(keyword in text for keyword in _CHARGER_PLACE_KEYWORDS)


def _korean_name(lat, lng, english_name, previous):
    """카카오맵의 충전소 장소명(한글). 충전소로 확인되는 장소가 없으면 영문 이름,
    카카오에 물어보지 못했으면 기존 스냅샷의 이름(없으면 영문 이름)을 쓴다."""
    try:
        place_name = find_nearby_place_name(lat, lng, "테슬라", accept=_is_charger_place)
    except KakaoUnavailableError:
        return previous["statNm"] if previous else english_name
    return _truncate_after_supercharger(place_name) if place_name else english_name


def _korean_address(lat, lng, english_addr, english_detail, previous):
    """(주소, 상세주소, 카카오 응답 여부). 카카오가 응답했는데 결과가 없으면 영문 주소,
    물어보지 못했으면 기존 스냅샷의 주소(없으면 영문 주소)를 쓴다."""
    try:
        korean_addr = reverse_geocode(lat, lng)
    except KakaoUnavailableError:
        if previous:
            return previous.get("addr", english_addr), previous.get("addrDetail", english_detail), False
        return english_addr, english_detail, False
    if korean_addr:
        return korean_addr, "", True
    return english_addr, english_detail, True


def fetch_tesla_superchargers(previous_stations=()):
    """한국 소재의 '운영중(OPEN)' 슈퍼차저만 받아와 station dict 리스트로 반환한다.
    조회에 실패하면 None을 반환한다 — 빈 리스트("한국에 슈퍼차저가 없다")와
    구분해야 호출부가 기존 목록을 지울지 말지 판단할 수 있다.

    슈퍼차저의 기준 데이터다. 환경공단 API의 테슬라코리아 충전소는 여기에
    합친다(tesla_merge). 정부 API 일일 한도와 무관한 외부 무료 API라 매일
    갱신해도 부담이 없다.

    이 API는 실시간 사용 가능 여부를 제공하지 않아서, 개별 커넥터 상태를
    지어내지 않고 "충전기 N개 (V3 N개) 최대 250kW" 형태의 요약 텍스트
    (teslaSummary)만 만들어 저장한다.

    주소도 영문(state/city/street)만 제공돼서, KAKAO_REST_API_KEY가 설정돼
    있으면 좌표를 한글 주소로 변환(reverse geocoding)해 표시한다. 카카오가
    결과 없이 응답하면 영문 state/city를 쓴다.

    사이트 이름("Daejeon - DCC" 같은 영문 축약 이름)은 번역이 아니라, 카카오맵에
    그 좌표 근처 "테슬라"로 등록된 장소 중 충전소로 확인되는 곳이 있으면 그 한글
    이름으로 대체한다. 그런 장소가 없으면(아직 카카오맵에 안 올라온 경우)
    영문 이름을 정리해서 그대로 쓴다.

    카카오 호출이 실패한 사이트는(결과 없음과 구분) previous_stations(기존
    스냅샷)의 같은 statId에 있던 이름과 주소를 그대로 둔다 — 일시 장애로
    한글 이름·주소가 영문으로 덮어써지지 않게 하기 위함이다.

    V2 전용(또는 버전 구분이 없는) 슈퍼차저도 "v3": False로 담는다 — 정부 데이터가
    250kW 이상이면 지도에 올리기 때문이다(tesla_merge).
    """
    try:
        sites = fetch_json(SUPERCHARGE_INFO_URL, timeout_sec=SUPERCHARGE_INFO_TIMEOUT_SEC, compressed=True)
    except Exception as err:  # noqa: BLE001 - 어떤 이유로 실패하든 "조회 실패"로 통일한다
        print(f"경고: 테슬라 슈퍼차저(supercharge.info) 조회 실패: {err}")
        return None

    # 휴업 항목에는 이름·주소가 없어 "직전 값"으로 쓸 수 없다.
    previous_by_id = {
        station.get("statId"): station for station in previous_stations if not station.get("closed")
    }
    stations = []
    below_v3 = 0
    closed = []
    kakao_answered_count = 0
    for site in sites:
        addr = site.get("address") or {}
        country = addr.get("country") or ""
        if "korea" not in country.lower():
            continue
        status = site.get("status") or ""
        if status != "OPEN" and not status.startswith("CLOSED"):
            continue

        gps = site.get("gps") or {}
        lat, lng = gps.get("latitude"), gps.get("longitude")
        if lat is None or lng is None:
            continue

        if status != "OPEN":
            # 휴업·폐쇄는 지도에 올리지 않고 위치만 남긴다 — 테슬라 목록에 남아
            # 있어도 "supercharge.info에 없는 곳"으로 다시 올리지 않기 위함이다.
            closed.append({"statId": f"TESLA-{site.get('id')}", "lat": lat, "lng": lng, "closed": True})
            continue

        stalls = site.get("stalls") or {}

        # V3 이상인지 표시만 해 둔다. 지도에 올릴지는 정부 데이터의 출력까지 보고
        # tesla_merge가 정한다.
        is_v3 = bool(stalls.get("v3") or stalls.get("v4"))
        if not is_v3:
            below_v3 += 1

        total_stalls = site.get("stallCount") or sum(
            v for k, v in stalls.items() if k in STALL_VERSION_LABELS
        )
        version_parts = [
            f"{STALL_VERSION_LABELS[k]} {stalls[k]}개"
            for k in STALL_VERSION_LABELS
            if stalls.get(k)
        ]
        power_kw = site.get("powerKilowatt")

        summary = f"충전기 {total_stalls}개"
        if version_parts:
            summary += f" ({', '.join(version_parts)})"
        if power_kw:
            summary += f" 최대 {power_kw}kW"

        stat_id = f"TESLA-{site.get('id')}"
        previous = previous_by_id.get(stat_id)
        raw_name = site.get("name") or "테슬라 수퍼차저"
        cleaned_english_name = raw_name.replace(", South Korea", "").replace("South Korea - ", "")
        station_name = _korean_name(lat, lng, cleaned_english_name, previous)

        # supercharge.info의 주소는 영문(state/city/street)뿐이라, 이미 갖고
        # 있는 좌표로 카카오 좌표->한글주소 변환(reverse geocoding)을 해서
        # 한글 주소로 바꿔 보여준다.
        display_addr, display_addr_detail, kakao_answered = _korean_address(
            lat,
            lng,
            " ".join(filter(None, [addr.get("state"), addr.get("city")])),
            addr.get("street") or "",
            previous,
        )
        if kakao_answered:
            kakao_answered_count += 1

        display_use_time = site.get("hours") or "24시간 이용가능"

        stations.append(
            {
                "statId": stat_id,
                "statNm": station_name,
                "addr": display_addr,
                "addrDetail": display_addr_detail,
                "location": site.get("facilityName") or "",
                "useTime": display_use_time,
                "hours": parse_use_time(display_use_time),
                "busiNm": "테슬라",
                "busiCall": "",
                "parkingFree": "",
                "limitYn": "N",
                "limitDetail": "",
                "floorType": "",
                "floorNum": "",
                "isTesla": True,
                "teslaSummary": summary,
                "lat": lat,
                "lng": lng,
                "chargers": [],
                "v3": is_v3,
            }
        )

    if stations and kakao_answered_count == 0 and os.environ.get("KAKAO_REST_API_KEY"):
        # 카카오 키가 있는데 주소 변환이 한 번도 응답하지 않았다 — 카카오 API에
        # 못 닿은 것이다. 새로 생긴 사이트는 영문으로만 남으므로 조회 실패로
        # 취급하고 기존 스냅샷을 지킨다.
        print("경고: 카카오 좌표→주소 변환이 전부 실패했습니다 — 슈퍼차저 조회를 실패로 처리합니다.")
        return None

    print(f"[supercharge.info] 한국 내 운영중 슈퍼차저 {len(stations)}개소 (그중 V3 미만: {below_v3}곳, 휴업·폐쇄: {len(closed)}곳)")
    return stations + closed
