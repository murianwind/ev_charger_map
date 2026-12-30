// 지도 화면(index.html)이 쓰는 순수 함수 모음.
//
// 지도 SDK(kakao)나 DOM에 기대지 않는 함수만 둔다 — 필터, 운영시간 판단, 이스케이프,
// 팝업 HTML 생성, 상태줄 문구. 브라우저에서는 index.html이 <script src>로 불러
// 전역 함수로 쓰고, 테스트는 Node에서 require로 같은 코드를 불러 검증한다.
// 화면 상태(고른 필터, 토글 값)는 전역 변수로 읽지 않고 인자로 받는다.

const STATUS_COLOR = {
  "2": "#2f7d5a", // 충전가능
  "3": "#c98a2c", // 충전중
  DEFAULT: "#9a968a", // 통신이상 / 운영중지 / 점검중 / 알수없음
};

// 운영시간은 한국 시각 기준이다. 브라우저의 현지 시각을 쓰면 해외에서
// 접속했을 때 엉뚱한 요일/시각으로 판단하므로, UTC에 9시간을 더한 값을
// UTC 메서드로 읽어 KST의 요일/시/분을 얻는다.
const KST_OFFSET_MS = 9 * 60 * 60 * 1000;

// 헤더의 AC완속/NACS/DC콤보+NACS/수퍼차저 칩 필터. 여러 개 선택하면
// 그중 하나라도 해당하는 충전소를 전부 표시한다(합집합). 아무것도
// 선택 안 하면(기본값) 전체를 표시한다.
function stationMatchesTypeFilter(feature, activeTypes) {
  if (activeTypes.size === 0) return true;
  const props = feature.properties;
  if (activeTypes.has("TESLA") && props.isTesla) return true;
  return (props.chargers || []).some((c) => activeTypes.has(c.chgerType));
}

// 기본값(꺼짐): 무료 주차만 표시. 켜면 유료주차 충전소도 같이 보여준다.
// parkingFree가 "Y"가 아닌 경우(유료 또는 확인 필요) 전부 "유료주차 포함"
// 토글 대상으로 묶는다 — 정보가 불확실한 것도 무조건 숨기기보다는, 켜면
// 볼 수 있게 해두는 쪽이 안전하다.
function stationMatchesParkingFilter(feature, showPaidParking) {
  if (showPaidParking) return true;
  const props = feature.properties;
  // 슈퍼차저는 주차 정보가 없는 곳이 많아, 유료로 확인된 곳만 숨긴다.
  if (props.isTesla) return props.parkingFree !== "N";
  return props.parkingFree === "Y";
}

// start/end는 자정 기준 분(0~1439). start > end면 자정을 넘기는(익일까지)
// 운영시간으로 보고 감싸서 비교한다(예: 22:00~06:00).
function isWithinRange(nowMinutes, start, end) {
  if (start === end) return true;
  if (start < end) return nowMinutes >= start && nowMinutes < end;
  return nowMinutes >= start || nowMinutes < end;
}

// hours.kind가 "unknown"(파싱 실패/정보 없음)이면 판단할 근거가 없으니
// 안전하게 항상 운영중으로 본다. nowMs는 테스트에서 시각을 고정할 때만 넘긴다.
function isOpenNow(hours, nowMs = Date.now()) {
  if (!hours || hours.kind === "always" || hours.kind === "unknown") return true;

  const now = new Date(nowMs + KST_OFFSET_MS);
  const isWeekend = now.getUTCDay() === 0 || now.getUTCDay() === 6; // 0=일, 6=토
  const nowMinutes = now.getUTCHours() * 60 + now.getUTCMinutes();

  if (hours.kind === "daily") {
    return isWithinRange(nowMinutes, hours.start, hours.end);
  }
  if (hours.kind === "weekday_only") {
    if (isWeekend) return false; // 주말 언급이 없는 평일 전용은 주말엔 숨긴다
    return isWithinRange(nowMinutes, hours.start, hours.end);
  }
  if (hours.kind === "weekday_weekend") {
    return isWeekend
      ? isWithinRange(nowMinutes, hours.weekendStart, hours.weekendEnd)
      : isWithinRange(nowMinutes, hours.start, hours.end);
  }
  return true;
}

// 기본값(꺼짐): 지금 시각 기준으로 운영시간이 아닌 곳은 숨긴다.
// 켜면(운영종료 포함) 그런 곳도 같이 보여준다.
function stationMatchesHoursFilter(feature, showClosedStations, nowMs = Date.now()) {
  if (showClosedStations) return true;
  return isOpenNow(feature.properties.hours, nowMs);
}

function stationColor(chargers) {
  const stats = chargers.map((c) => c.stat);
  if (stats.includes("2")) return STATUS_COLOR["2"];
  if (stats.includes("3")) return STATUS_COLOR["3"];
  return STATUS_COLOR.DEFAULT;
}

// 마커 테두리 종류: 채우기 색(충전 상태)은 그대로 두고 "왜 이 상태로 보이는지"만
// 테두리로 구분한다. 운영종료+유료가 둘 다 해당하면 운영종료를 우선한다.
function markerBorderKind(props, nowMs = Date.now()) {
  if (props.isTesla) return "tesla";
  if (!isOpenNow(props.hours, nowMs)) return "closed";
  if (props.parkingFree !== "Y") return "paid";
  return "normal";
}

// 마커 지름(px). 숫자 마커는 휴대폰에서 숫자를 읽고 누를 수 있게 크게 그린다
// (터치 대상 최소 24px: WCAG 2.2 성공 기준 2.5.8).
const MARKER_SIZE = 12;
const GROUP_MARKER_SIZE = 26;

// 숫자 마커는 흰 글자를 올리므로, 충전 상태 색을 글자가 읽히는 진한 색으로 바꿔 쓴다.
const GROUP_STATUS_COLOR = {
  "#2f7d5a": "#236044",
  "#c98a2c": "#8a5a12",
  "#9a968a": "#615e54",
};

function groupFillColor(propsList) {
  return GROUP_STATUS_COLOR[stationColor(propsList.flatMap((p) => p.chargers || []))];
}

// 숫자 마커의 테두리: 수퍼차저가 하나라도 있으면 빨강, 아니면 가장 제약이 적은 곳 기준.
function groupBorderKind(propsList, nowMs = Date.now()) {
  const kinds = propsList.map((p) => markerBorderKind(p, nowMs));
  return ["tesla", "normal", "paid", "closed"].find((kind) => kinds.includes(kind));
}

// 화면 좌표(px)에서 마커가 겹치는 두 묶음. 두 곳 이상인 묶음은 커진 숫자 마커의 크기로 본다.
function markersOverlap(a, b) {
  const size = (group) => (group.members.length > 1 ? GROUP_MARKER_SIZE : MARKER_SIZE);
  return Math.hypot(a.anchor.x - b.anchor.x, a.anchor.y - b.anchor.y) < (size(a) + size(b)) / 2;
}

// 겹치는 마커가 남지 않을 때까지 묶어, 묶음마다 원래 순번 배열을 돌려준다.
// 묶음의 위치는 가장 앞 순번의 위치로 고정해, 마커가 실제 좌표에서 밀려나지 않게 한다.
function groupOverlapping(points) {
  const groups = points.map((anchor, index) => ({ anchor, members: [index] }));
  let merged = true;
  while (merged) {
    merged = false;
    for (let i = 0; i < groups.length; i++) {
      for (let j = i + 1; j < groups.length; j++) {
        if (!markersOverlap(groups[i], groups[j])) continue;
        groups[i].members.push(...groups.splice(j, 1)[0].members);
        j--;
        merged = true;
      }
    }
  }
  return groups.map((group) => group.members);
}

// 검색 결과를 수퍼차저와 그 밖의 충전소로 나눈다(각각의 순서는 유지).
function splitSuperchargers(features) {
  return {
    superchargers: features.filter((f) => f.properties.isTesla),
    others: features.filter((f) => !f.properties.isTesla),
  };
}

// API 원본 문자열을 HTML에 넣기 전에 이스케이프한다. 태그 본문뿐 아니라 속성값
// (data-*, title 등)에 넣어도 안전하도록 따옴표까지 바꾼다. 값이 비었을 때 "-"를
// 보여주는 일은 textOrDash가 맡는다(이스케이프와 표시 규칙을 한 함수에 섞지 않는다).
function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// 화면에 보여줄 텍스트: 값이 없으면 "-", 있으면 이스케이프해서 돌려준다.
function textOrDash(value) {
  if (value === undefined || value === null || value === "") return "-";
  return escapeHtml(value);
}

// 층 번호(floorNum)는 API 원본 값이라 HTML에 넣기 전에 이스케이프한다.
function floorLabel(props) {
  const type = props.floorType === "B" ? "지하" : props.floorType === "F" ? "지상" : "";
  if (!type) return "-";
  const num = props.floorNum ? `${escapeHtml(props.floorNum)}층` : "";
  return `${type} ${num}`.trim();
}

// 원본 주소가 잘려 "번길 36", "번지"처럼 도로명·지번의 끝 조각이 앞에 남은
// 값이 있다. 주차 위치 문구에서는 떼고, 주소 줄이 그 앞에서 잘렸으면
// (fullAddress) 거기에 이어 붙인다.
function stripAddressFragment(text) {
  return (text || "").trim().replace(/^(?:(?:번길|번안길)\s*\d+(?:-\d+)?|번지)(?=\s|$)/, "").trim();
}

// 주소 줄이 "황새울로 312"에서 끊기고 상세 주소가 "번길 36"으로 시작하면
// 원래 주소는 "황새울로 312번길 36"이다.
function fullAddress(addr, addrDetail) {
  const fragment = (addrDetail || "").trim().match(/^(?:번길|번안길)\s*\d+(?:-\d+)?(?=\s|$)/);
  if (!fragment || !/로\s*\d+$/.test(addr || "")) return addr;
  return `${addr}${fragment[0]}`;
}

// 팝업·검색 목록·검색어가 함께 쓰는 주소. 수퍼차저의 주소는 테슬라 쪽 값이고
// 상세 주소는 정부 데이터라 출처가 달라 잇지 않는다.
function displayAddress(props) {
  return props.isTesla ? props.addr : fullAddress(props.addr, props.addrDetail);
}

function searchText(props) {
  return `${props.statNm} ${displayAddress(props)} ${props.location}`;
}

// 상세 주소(addrDetail)와 위치(location)는 둘 다 API 원본이라 같은 말이 겹쳐
// 들어오기도 한다. 그대로 이어붙이면 "바다쏭 카페 카페 주차장"처럼 보인다.
function joinLocation(addrDetail, location) {
  const detail = stripAddressFragment(addrDetail);
  let place = stripAddressFragment(location);
  if (detail.includes(place)) return detail;
  if (place.includes(detail)) return place;

  // "휴게소 주차장"처럼 "<시설> 주차장" 꼴인데 시설이 상세 주소에 이미 있으면
  // "주차장"만 덧붙인다.
  const words = place.split(/\s+/);
  if (words.length === 2 && words[1].endsWith("주차장") && detail.split(/\s+/).includes(words[0])) {
    place = words[1];
  }
  return `${detail} ${place}`;
}

// 이름 아래에 오는 상세 내용. 단독 팝업과 겹친 충전소 목록이 함께 쓴다.
function buildStationDetail(props) {
  // addr는 저희가 정리한 깨끗한 주소만 담고 있지만, addrDetail은 API 원본
  // 그대로라 "지하1층" 같은 짧은 정보뿐 아니라 "청주시 평생학습관"처럼
  // 시설명 전체가 들어있는 경우도 많다. 그래서 addrDetail을 주소 줄에
  // 붙이지 않고, location(우리가 추출한 시설명)과 같은 줄로 보낸다.
  const addrLine = textOrDash(displayAddress(props));

  const locationText = joinLocation(props.addrDetail, props.location);
  const locationLine = locationText ? `<div class="location">${textOrDash(locationText)}</div>` : "";

  if (props.isTesla) {
    const parking = props.parkingFree === "Y" ? "무료" : props.parkingFree === "N" ? "유료" : "";
    const teslaParking = [
      parking ? `<div class="field"><span class="k">주차료</span><span class="v">${parking}</span></div>` : "",
      props.floorType ? `<div class="field"><span class="k">지상/지하</span><span class="v">${floorLabel(props)}</span></div>` : "",
    ].join("");
    // supercharge.info는 실시간 사용 가능 여부를 제공하지 않아서,
    // 개별 커넥터 상태를 지어내지 않고 요약 정보만 보여준다.
    return `
      <div class="addr">${addrLine}</div>
      ${locationLine}
      <div class="field"><span class="k">이용시간</span><span class="v">${textOrDash(props.useTime)}</span></div>
      ${teslaParking}
      <div class="note">충전기 상태 정보 미제공</div>
      <div class="field"><span class="k">${textOrDash(props.teslaSummary)}</span></div>`;
  }

  const chargerRows = props.chargers
    .map((c) => {
      const color = STATUS_COLOR[c.stat] || STATUS_COLOR.DEFAULT;
      return `
        <div class="charger-row">
          <span>${textOrDash(c.chgerTypeName)}${c.output ? ` (${textOrDash(c.output)}kW)` : ""}</span>
          <span class="badge" style="background:${color}">${textOrDash(c.statName)}</span>
        </div>`;
    })
    .join("");

  // limitYn=N으로 필터링된 항목이라도 limitDetail에 값이 남아있는 경우,
  // 추후 필터 조건 보강을 위해 그대로 노출한다.
  const limitNote = props.limitDetail
    ? `<div class="note">이용제한 사유(참고): ${textOrDash(props.limitDetail)}</div>`
    : "";

  const limitLabel =
    props.limitYn === "N" ? "없음" : props.limitYn === "Y" ? "있음" : "확인 필요";
  const parkingLabel =
    props.parkingFree === "Y" ? "무료" : props.parkingFree === "N" ? "유료" : "확인 필요";

  return `
    <div class="addr">${addrLine}</div>
    ${locationLine}
    <div class="field"><span class="k">이용시간</span><span class="v">${textOrDash(props.useTime)}</span></div>
    <div class="field"><span class="k">운영기관</span><span class="v">${textOrDash(props.busiNm)}</span></div>
    <div class="field"><span class="k">이용자 제한</span><span class="v">${limitLabel}</span></div>
    <div class="field"><span class="k">주차료</span><span class="v">${parkingLabel}</span></div>
    <div class="field"><span class="k">지상/지하</span><span class="v">${floorLabel(props)}</span></div>
    <div class="chargers">${chargerRows}</div>
    ${limitNote}`;
}

function popupFrame(content) {
  return `
    <div class="popup" style="position:relative;">
      <button type="button" class="popup-close" onclick="closePopup()">✕</button>
      ${content}
    </div>`;
}

function buildPopup(props) {
  const teslaBadge = props.isTesla
    ? `<div class="tesla-badge">⚡ 테슬라 슈퍼차저</div>`
    : "";
  return popupFrame(`${teslaBadge}
      <h3>${textOrDash(props.statNm)}</h3>
      ${buildStationDetail(props)}`);
}

// 목록 항목 오른쪽에 붙는 한 단어: 수퍼차저는 실시간 상태가 없어 종류를 적는다.
function groupItemTag(props) {
  if (props.isTesla) return { text: "수퍼차저", color: "#cc0000" };
  const color = stationColor(props.chargers || []);
  const text =
    color === STATUS_COLOR["2"] ? "충전가능" : color === STATUS_COLOR["3"] ? "충전중" : "충전불가";
  return { text, color: GROUP_STATUS_COLOR[color] };
}

// 겹친 충전소 목록. openIndex 항목의 상세를 그 항목 바로 아래에 펼친다(null이면 모두 접힘).
function buildGroupPopup(propsList, openIndex) {
  const items = propsList
    .map((props, index) => {
      const open = index === openIndex;
      const tag = groupItemTag(props);
      const detail = open ? `<div class="group-detail">${buildStationDetail(props)}</div>` : "";
      return `
        <button type="button" class="group-item${open ? " open" : ""}" aria-expanded="${open}" onclick="toggleGroupItem(${index})">
          <span class="group-name">${textOrDash(props.statNm)}</span>
          <span class="badge" style="background:${tag.color}">${tag.text}</span>
        </button>${detail}`;
    })
    .join("");
  return popupFrame(`<h3>이 위치 충전소 ${propsList.length}곳</h3>${items}`);
}

// 상태줄에는 두 종류의 안내가 따로 들어온다: 마커가 너무 많아 일부만 그렸다는
// 안내(화면을 다시 그릴 때마다 바뀜)와 위치를 못 받았다는 안내(위치 요청 때만
// 바뀜). 한쪽을 갱신해도 다른 쪽이 지워지지 않도록 둘을 따로 받아 합친다.
function composeStatusText(markerNotice, locationNotice) {
  return [markerNotice, locationNotice].filter(Boolean).join(" · ");
}

// 두 안내를 따로 들고 있다가 바뀔 때마다 합친 문구를 render(text)로 넘긴다.
// renderVisible은 setMarkerNotice만, 위치 요청은 setLocationNotice만 부른다.
function createStatusNotices(render) {
  let markerNotice = "";
  let locationNotice = "";
  const update = () => render(composeStatusText(markerNotice, locationNotice));
  return {
    setMarkerNotice(text) {
      markerNotice = text;
      update();
    },
    setLocationNotice(text) {
      locationNotice = text;
      update();
    },
  };
}

// 위치 오류 콜백은 권한 거부뿐 아니라 시간 초과·위치 확인 불가에도 불린다.
// 권한을 허용한 사용자에게 "권한이 없어"를 보여주지 않도록 이유를 나눈다.
// GeolocationPositionError.PERMISSION_DENIED는 표준에서 1로 정해진 상수다.
const GEOLOCATION_PERMISSION_DENIED = 1;

function locationErrorNotice(err) {
  if (err && err.code === GEOLOCATION_PERMISSION_DENIED) {
    return "위치 권한이 없어 현재 화면 기준으로 표시합니다.";
  }
  return "현재 위치를 확인하지 못해 현재 화면 기준으로 표시합니다.";
}

// 브라우저에서는 위 함수들이 그대로 전역으로 쓰이고, Node(테스트)에서는 require로 불러온다.
if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    STATUS_COLOR,
    stationMatchesTypeFilter,
    stationMatchesParkingFilter,
    isWithinRange,
    isOpenNow,
    stationMatchesHoursFilter,
    stationColor,
    markerBorderKind,
    escapeHtml,
    textOrDash,
    floorLabel,
    displayAddress,
    searchText,
    buildPopup,
    buildGroupPopup,
    groupOverlapping,
    groupFillColor,
    groupBorderKind,
    splitSuperchargers,
    composeStatusText,
    createStatusNotices,
    locationErrorNotice,
  };
}
