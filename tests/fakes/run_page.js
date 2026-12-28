// docs/index.html의 인라인 스크립트를 가짜 카카오 지도·DOM 위에서 그대로 실행한다.
// 사용법: node run_page.js <docs 폴더> <silent|denied|granted>
// 위치 요청의 결과(응답 없음·거부·허용)를 고르고, 화면에 남은 마커 수와 상태줄 문구를 JSON으로 출력한다.
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const [docsDir, geolocationMode] = process.argv.slice(2);

const feature = {
  geometry: { coordinates: [127.38, 36.35] },
  properties: {
    statNm: "테스트 충전소",
    addr: "대전광역시 유성구 테스트로 1",
    parkingFree: "Y",
    hours: { kind: "always" },
    chargers: [{ chgerType: "02", stat: "2" }],
  },
};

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

const elements = {};
const document = {
  getElementById: (id) => (elements[id] = elements[id] || fakeElement()),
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
  getBounds() {
    return { contain: () => true };
  }
  setBounds() {}
  getLevel() {
    return 5;
  }
  setLevel() {}
  setCenter() {}
}
class Marker extends Any {
  setMap(map) {
    if (map) visible.add(this);
    else visible.delete(this);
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
    MarkerImage: Any,
    MarkerClusterer,
    InfoWindow: Any,
    ZoomControl: Any,
    CustomOverlay: Any,
    Circle: Any,
    Size: Any,
    Point: Any,
    ControlPosition: { RIGHT: 1 },
    event: { addListener() {} },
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
  fetch: async () => ({ ok: true, json: async () => ({ features: [feature] }) }),
  btoa: (s) => Buffer.from(s).toString("base64"),
  setTimeout,
  clearTimeout,
});

const html = fs.readFileSync(path.join(docsDir, "index.html"), "utf-8");
const inline = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).join("\n");
vm.runInContext(fs.readFileSync(path.join(docsDir, "map-core.js"), "utf-8"), context);
vm.runInContext(inline, context);

setTimeout(() => {
  console.log(
    JSON.stringify({ markers: visible.size, status: elements["status-bar"].textContent })
  );
}, 50);
