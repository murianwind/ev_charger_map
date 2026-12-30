// docs/index.html의 인라인 스크립트를 가짜 카카오 지도·DOM 위에서 그대로 실행한다.
// 사용법: node run_page.js <docs 폴더> <silent|denied|granted> [시나리오 JSON 파일]
// 위치 요청의 결과(응답 없음·거부·허용)를 고르고, 화면에 남은 마커 수와 상태줄 문구를 JSON으로 출력한다.
// 시나리오 파일을 주면 충전소(features), 확대 레벨(level), 투영 배율(pixelsPerDegree),
// 사용자 동작(actions)을 바꿔 실행하고 마커 모양·팝업·검색 결과도 함께 출력한다.
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const [docsDir, geolocationMode, scenarioFile] = process.argv.slice(2);

const defaultFeature = {
  geometry: { coordinates: [127.38, 36.35] },
  properties: {
    statNm: "테스트 충전소",
    addr: "대전광역시 유성구 테스트로 1",
    parkingFree: "Y",
    hours: { kind: "always" },
    chargers: [{ chgerType: "02", stat: "2" }],
  },
};

const scenario = scenarioFile ? JSON.parse(fs.readFileSync(scenarioFile, "utf-8")) : {};
const features = scenario.features || [defaultFeature];
const actions = scenario.actions || [];
let level = scenario.level || 5;
let pixelsPerDegree = scenario.pixelsPerDegree || 100000;
const OPEN_ITEM_TOP = 300; // 펼친 항목이 팝업 안에서 놓인 위치(가짜 값)
let fakeMap;

const visible = new Set(); // 지금 지도에 올라가 있는 마커

function fakeElement() {
  return {
    textContent: "",
    innerHTML: "",
    value: "",
    dataset: {},
    classList: { add() {}, remove() {}, toggle: () => false, contains: () => true },
    addEventListener() {},
    appendChild() {},
    contains: () => false,
    querySelectorAll: () => [],
  };
}

// 검색 결과 상자만은 innerHTML에서 항목을 읽어, 누를 수 있는 가짜 항목을 돌려준다.
let resultItems = [];
function searchResultsElement() {
  const box = fakeElement();
  box.querySelectorAll = () => {
    const pattern = /data-kind="(\w+)"(?: data-idx="(\d+)")?[^>]*><div class="name">([^<]*)</g;
    resultItems = [...box.innerHTML.matchAll(pattern)].map(([, kind, idx, name]) => ({
      name,
      dataset: { kind, idx },
      addEventListener(_type, handler) {
        this.click = handler;
      },
    }));
    return resultItems;
  };
  return box;
}

const elements = {};
const document = {
  getElementById: (id) =>
    (elements[id] = elements[id] || (id === "searchResults" ? searchResultsElement() : fakeElement())),
  // 팝업이 있으면 스크롤 위치를 기억하는 가짜 팝업 요소를 돌려준다.
  querySelector: (selector) => {
    if (!popup) return null;
    if (selector === ".popup") return popupElement;
    if (selector === ".popup .group-item.open" && popup.includes("group-item open")) return { offsetTop: OPEN_ITEM_TOP };
    return null;
  },
  querySelectorAll: () => [],
  createElement: () => fakeElement(),
  addEventListener() {},
};

class LatLng {
  constructor(lat, lng) {
    this.lat = lat;
    this.lng = lng;
  }
  getLat() {
    return this.lat;
  }
  getLng() {
    return this.lng;
  }
}
class Any {
  addControl() {}
  setPosition() {}
  setMap() {}
  close() {}
}
class FakeMap extends Any {
  constructor() {
    super();
    fakeMap = this;
  }
  getBounds() {
    return { contain: () => true };
  }
  setBounds() {}
  getLevel() {
    return level;
  }
  getProjection() {
    return {
      containerPointFromCoords: (p) => ({ x: p.getLng() * pixelsPerDegree, y: -p.getLat() * pixelsPerDegree }),
    };
  }
  setLevel() {}
  setCenter() {}
}
class Marker extends Any {
  constructor(options = {}) {
    super();
    this.options = options;
  }
  getPosition() {
    return this.options.position;
  }
  setMap(map) {
    if (map) visible.add(this);
    else visible.delete(this);
  }
}
class MarkerImage {
  constructor(src, size) {
    this.svg = Buffer.from(src.split(",")[1], "base64").toString("utf-8");
    this.size = size.width;
  }
}
class Size {
  constructor(width) {
    this.width = width;
  }
}
let popup = "";
let popupElement = { scrollTop: 0 };
class InfoWindow extends Any {
  setContent(content) {
    popup = content;
    popupElement = { scrollTop: 0 };
  }
  open() {}
  close() {
    popup = "";
  }
}
class MarkerClusterer {
  addMarkers(markers) {
    markers.forEach((m) => visible.add(m));
  }
  clear() {
    visible.clear();
  }
}

const kakao = {
  maps: {
    load: (callback) => callback(),
    Map: FakeMap,
    LatLng,
    LatLngBounds: Any,
    Marker,
    MarkerImage,
    MarkerClusterer,
    InfoWindow,
    ZoomControl: Any,
    CustomOverlay: Any,
    Circle: Any,
    Size,
    Point: Any,
    ControlPosition: { RIGHT: 1 },
    event: {
      addListener(target, type, handler) {
        if (type === "click") target.onClick = handler;
        if (type === "idle") target.onIdle = handler;
      },
      preventMap() {},
    },
    services: {
      Status: { OK: "OK" },
      Geocoder: class {
        addressSearch(query, callback) {
          callback([{ address_name: query, x: "128.0", y: "37.0" }], "OK");
        }
      },
    },
  },
};

const geolocation = {
  getCurrentPosition(success, error) {
    // silent: 권한 창을 그대로 둔 상태 — 성공·실패 콜백 모두 불리지 않는다.
    if (geolocationMode === "denied") setImmediate(() => error({ code: 1, message: "denied" }));
    if (geolocationMode === "granted") {
      setImmediate(() => success({ coords: { latitude: 36.35, longitude: 127.38 } }));
    }
  },
};

const context = vm.createContext({
  document,
  kakao,
  navigator: { geolocation },
  console: { log() {}, warn() {}, error: (e) => process.stderr.write(String((e && e.stack) || e) + "\n") },
  fetch: async () => ({ ok: true, json: async () => ({ features }) }),
  btoa: (s) => Buffer.from(s).toString("base64"),
  setTimeout,
  clearTimeout,
});

const html = fs.readFileSync(path.join(docsDir, "index.html"), "utf-8");
const inline = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).join("\n");
vm.runInContext(fs.readFileSync(path.join(docsDir, "map-core.js"), "utf-8"), context);
vm.runInContext(inline, context);

// 팝업 목록 항목의 onclick에 적힌 코드를 그대로 실행한다(브라우저의 인라인 핸들러와 같게).
function clickPopupItem(name) {
  const items = [...popup.matchAll(/<button[^>]*class="group-item[^>]*onclick="([^"]*)"[^>]*>([\s\S]*?)<\/button>/g)];
  const item = items.find(([, , body]) => body.includes(`>${name}<`));
  if (!item) throw new Error(`팝업에 "${name}" 항목이 없습니다`);
  vm.runInContext(item[1], context);
}

async function act(action) {
  if (action.type === "marker") [...visible][action.index].onClick();
  if (action.type === "scroll") popupElement.scrollTop = action.top;
  if (action.type === "idle") {
    level = action.level || level;
    pixelsPerDegree = action.pixelsPerDegree || pixelsPerDegree;
    fakeMap.onIdle();
  }
  if (action.type === "item") clickPopupItem(action.name);
  if (action.type === "search") {
    document.getElementById("searchInput").value = action.query;
    await context.performSearch();
  }
  if (action.type === "result") resultItems.find((item) => item.name === action.name).click();
}

setTimeout(async () => {
  for (const action of actions) await act(action);
  const markerImages = [...visible].map((marker) => {
    const image = marker.options.image;
    const label = (image.svg.match(/<text[^>]*>(\d+)<\/text>/) || [])[1] || "";
    return { label, size: image.size, svg: image.svg };
  });
  console.log(
    JSON.stringify({
      markers: visible.size,
      status: elements["status-bar"].textContent,
      markerImages,
      popup,
      popupScrollTop: popupElement.scrollTop,
      openItemTop: OPEN_ITEM_TOP,
      search: elements.searchResults ? elements.searchResults.innerHTML : "",
    })
  );
  // 지도 SDK의 비동기 콜백이 남아 있어도 여기서 끝낸다.
}, 50);
