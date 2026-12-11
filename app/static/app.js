"use strict";

// ---------- i18n ----------
// Russian text is the key; i18n.json holds the Ukrainian and English versions.
let LANG = "ru";
let DICT = {};
const LANGS = ["ru", "uk", "en"];
const t = (s, v) => {
  let r = (LANG !== "ru" && DICT[LANG] && DICT[LANG][s]) || s;
  if (v) r = r.replace(/\{(\w+)\}/g, (_, k) => (v[k] ?? ""));
  return r;
};
const PLURALS = {
  ru: { passenger: ["пассажир", "пассажира", "пассажиров"], night: ["ночь", "ночи", "ночей"], country: ["страна", "страны", "стран"],
    day: ["день", "дня", "дней"], stop: ["пересадка", "пересадки", "пересадок"], flight: ["рейс", "рейса", "рейсов"], option: ["вариант", "варианта", "вариантов"], adult: ["взрослый", "взрослых", "взрослых"], city: ["город", "города", "городов"] },
  uk: { passenger: ["пасажир", "пасажири", "пасажирів"], night: ["ніч", "ночі", "ночей"], country: ["країна", "країни", "країн"],
    day: ["день", "дні", "днів"], stop: ["пересадка", "пересадки", "пересадок"], flight: ["рейс", "рейси", "рейсів"], option: ["варіант", "варіанти", "варіантів"], adult: ["дорослий", "дорослих", "дорослих"], city: ["місто", "міста", "міст"] },
  en: { passenger: ["passenger", "passengers"], night: ["night", "nights"], country: ["country", "countries"],
    day: ["day", "days"], stop: ["stop", "stops"], flight: ["flight", "flights"], option: ["option", "options"], adult: ["adult", "adults"], city: ["city", "cities"] },
};
const pl = (n, key) => {
  const f = PLURALS[LANG][key];
  if (f.length === 2) return f[n === 1 ? 0 : 1];
  const a = Math.abs(n) % 100, b = a % 10;
  return a > 10 && a < 20 ? f[2] : b === 1 ? f[0] : b > 1 && b < 5 ? f[1] : f[2];
};
const npl = (n, key) => `${n} ${pl(n, key)}`;
const MONTHS = {
  ru: ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"],
  uk: ["січ", "лют", "бер", "кві", "тра", "чер", "лип", "сер", "вер", "жов", "лис", "гру"],
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
};
const WDS = {
  ru: ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"],
  uk: ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"],
  en: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
};
const WD = () => WDS[LANG];
const LOCALE = { ru: "ru-RU", uk: "uk-UA", en: "en-CA" };

// ---------- helpers ----------
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const app = $("#app");

const ICONS = {
  plane: '<path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
  play: '<path d="m6 3 14 9-14 9z"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  sliders: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
  send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  ext: '<path d="M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
  back: '<path d="m15 18-6-6 6-6"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  key: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="m10.7 12.3 9.8-9.8M17 6l3 3M14 9l2 2"/>',
  camera: '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z"/><circle cx="12" cy="13" r="3.5"/>',
};
const icon = (n, cls = "i") => `<svg class="${cls}" viewBox="0 0 24 24">${ICONS[n]}</svg>`;

const fmtDay = (iso) => {
  const [, m, d] = iso.slice(0, 10).split("-").map(Number);
  return LANG === "en" ? `${MONTHS.en[m - 1]} ${d}` : `${d} ${MONTHS[LANG][m - 1]}`;
};
const isoDay = (d) => d.toISOString().slice(0, 10);
const addDays = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return isoDay(d); };
const flagOf = (cc) => (cc && cc.length === 2 ? String.fromCodePoint(...[...cc.toUpperCase()].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65)) : "🌍");
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } },
  del(k) { try { localStorage.removeItem(k); } catch { /* private mode */ } },
};

async function api(path, opts = {}) {
  const headers = { "X-Lang": LANG };
  if (opts.body) headers["Content-Type"] = "application/json";
  const res = await fetch(path, { ...opts, headers, body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (res.status === 204) return null;
  if (res.status === 401 && ME && !path.startsWith("/api/auth/")) { ME = null; location.hash = "#/login"; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    let msg = data.detail || t("Ошибка {code}", { code: res.status });
    if (Array.isArray(msg)) msg = msg.map((e) => e.msg.replace(/^Value error, /, "")).join("; ");
    throw new Error(msg);
  }
  return data;
}

function toast(msg, err = false) {
  const el = document.createElement("div");
  el.className = "toast" + (err ? " err" : "");
  el.textContent = msg;
  $("#toasts").append(el);
  setTimeout(() => el.remove(), err ? 6000 : 3500);
}

async function busy(btn, fn) {
  const html = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span>${btn.dataset.busy || ""}`;
  try { return await fn(); } finally { btn.disabled = false; btn.innerHTML = html; }
}

// ---------- reference data ----------
const CURRENCIES = ["cad", "usd", "eur", "nok"];
const myCurrency = () => PROFILE?.currency || "cad";

const names = new Map(); // IATA city code -> {name, country, country_code}
let countries = new Map();
let countriesEn = new Map(); // English names too, so "Italy" is found while the UI is in Russian

async function loadCountries() {
  if (countries.size) return;
  try {
    const rows = await api("/api/countries");
    countries = new Map(rows.map((c) => [c.code, c.name]));
    countriesEn = new Map(rows.map((c) => [c.code, c.en || c.name]));
  } catch { /* names fall back to codes */ }
}

async function resolveNames(codes) {
  const missing = codes.filter((c) => !names.has(c));
  await Promise.all(missing.map(async (code) => {
    try {
      // A city and its main airport often share a code (YWG): show the short city name.
      const hits = (await api(`/api/places?q=${encodeURIComponent(code)}`)).filter((p) => p.code === code);
      const hit = hits.find((p) => p.type !== "airport") || hits[0];
      if (hit) names.set(code, hit);
    } catch { /* keep the bare code */ }
  }));
}

const placeSearch = async (q) => (await api(`/api/places?q=${encodeURIComponent(q)}`)).map((p) => {
  names.set(p.code, p);
  const sub = p.type === "airport" ? `✈ ${t("аэропорт")} · ${esc(p.city)}, ${esc(p.country)}`
    : `${esc(p.country)}${p.airports > 1 ? ` · ${t("все аэропорты ({n})", { n: p.airports })}` : ""}`;
  return { code: p.code, html: `<span class="f">${p.type === "airport" ? "🛫" : flagOf(p.country_code)}</span><span><div class="n">${esc(p.name)}</div><div class="c">${sub}</div></span><span class="code">${p.code}</span>` };
});
const placeLabel = (c) => `${esc(names.get(c)?.name || c)} <b>${c}</b>`;
const countrySearch = async (q) => {
  const s = q.toLowerCase();
  return [...countries].filter(([code, name]) => name.toLowerCase().includes(s) || (countriesEn.get(code) || "").toLowerCase().includes(s)
    || code.toLowerCase() === s).slice(0, 12)
    .map(([code, name]) => ({ code, html: `<span class="f">${flagOf(code)}</span><span class="n">${esc(name)}</span><span class="code">${code}</span>` }));
};
const countryLabel = (c) => `${flagOf(c)} ${esc(countries.get(c) || c)}`;

const COUNTRY_PRESETS = {
  "☀️ Мексика и Карибы": ["MX", "CU", "DO", "JM", "BS", "BB", "AW", "CW", "LC", "TC", "KY", "PR", "CR", "PA", "BZ", "AG", "SX"],
  "🇺🇸 США": ["US"],
  "🇨🇦 Канада": ["CA"],
  "🏰 Европа": ["GB", "IE", "FR", "ES", "PT", "IT", "DE", "NL", "BE", "CH", "AT", "IS", "GR", "HR", "CZ", "PL", "DK", "NO", "SE", "FI", "HU"],
  "🌏 Азия": ["JP", "KR", "TH", "VN", "PH", "ID", "SG", "MY", "TW", "HK", "IN"],
};

// ---------- chip input ----------
// asList: picked values show as rows under the field instead of chips inside it; row(code) gives a row's html.
// single: picking a new value replaces the old one.
function chipInput({ values = [], label, search, placeholder = "", freeText = false, boxed = false, onAdd, onRemove,
                     asList = false, row, single = false, empty = "" }) {
  let list = [...values];
  let items = [];
  let hl = 0;
  const wrap = document.createElement("div");
  wrap.className = boxed ? "rel" : "";
  // In list mode the suggestions must open under the field, not under the list, so the field gets its own box.
  wrap.innerHTML = asList ? `<div class="rel"><div class="chips boxed"></div><div class="ac"></div></div><div class="picked"></div>`
    : `<div class="chips${boxed ? " boxed" : ""}"></div><div class="ac"></div>`;
  const chips = $(".chips", wrap), ac = $(".ac", wrap), picked = $(".picked", wrap);
  const input = document.createElement("input");
  input.placeholder = placeholder;
  input.autocomplete = "off";

  const remove = (i) => {
    const [code] = list.splice(i, 1);  // not inside onRemove?.(), which would skip the splice when there's no callback
    draw();
    onRemove?.(code);
  };
  function draw() {
    if (asList) {
      chips.replaceChildren(input);
      input.placeholder = placeholder;
      picked.innerHTML = list.length ? list.map((c, i) => `<div class="prow">${row(c)}<button type="button" class="btn sm ghost danger" data-i="${i}" title="${t("Убрать")}" aria-label="${t("Убрать")}">${icon("trash")}</button></div>`).join("")
        : empty ? `<p class="hint" style="margin:8px 2px 0">${empty}</p>` : "";
      return;
    }
    chips.innerHTML = list.map((c, i) => `<span class="chip"><span class="cl">${label(c)}</span><button type="button" data-i="${i}" aria-label="${t("Убрать")}">×</button></span>`).join("");
    chips.querySelectorAll(".cl").forEach((e) => { e.title = e.textContent; });  // full name when cut off
    chips.append(input);
    input.placeholder = list.length ? "" : placeholder;
  }
  function add(code) {
    code = code.trim().toUpperCase();
    if (single && code && list[0] !== code) list = [];
    if (code && !list.includes(code)) { list.push(code); onAdd?.(code); }
    input.value = "";
    close();
    draw();
    input.focus();
  }
  function close() { ac.classList.remove("open"); items = []; }
  function drawAc() {
    if (!items.length) return close();
    ac.innerHTML = items.map((it, i) => `<div data-i="${i}" class="${i === hl ? "hl" : ""}">${it.html}</div>`).join("");
    ac.classList.add("open");
  }
  let timer;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) return close();
    timer = setTimeout(async () => {
      try { items = (await search(q)).filter((it) => !list.includes(it.code)); hl = 0; drawAc(); } catch { close(); }
    }, 160);
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" && items.length) { hl = (hl + 1) % items.length; drawAc(); e.preventDefault(); }
    else if (e.key === "ArrowUp" && items.length) { hl = (hl - 1 + items.length) % items.length; drawAc(); e.preventDefault(); }
    else if (e.key === "Enter" || e.key === "," || e.key === "Tab") {
      if (items.length) { add(items[hl].code); e.preventDefault(); }
      else if (freeText && /^[a-z0-9]{2,3}$/i.test(input.value.trim())) { add(input.value); e.preventDefault(); }
      else if (e.key === "Enter") e.preventDefault();
    } else if (e.key === "Backspace" && !input.value && list.length && !asList) remove(list.length - 1);
    else if (e.key === "Escape") close();
  });
  input.addEventListener("blur", () => setTimeout(close, 150));
  ac.addEventListener("mousedown", (e) => { const d = e.target.closest("[data-i]"); if (d) { e.preventDefault(); add(items[+d.dataset.i].code); } });
  chips.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-i]");
    if (b) remove(+b.dataset.i); else input.focus();
  });
  picked?.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-i]");
    if (b) remove(+b.dataset.i);
  });
  draw();
  return {
    el: wrap,
    get values() { return [...list]; },
    set values(v) {
      const focused = document.activeElement === input;  // redrawing moves the input, which drops focus
      list = [...new Set(v)];
      draw();
      if (focused) input.focus();
    },
    redraw: draw,
  };
}

// ---------- params form (shared by search, dates and watch editor) ----------
// What luggage the traveller takes: low-cost fares then include the airline's fee for it.
const defaultBags = () => (PROFILE?.carry_on_bags ? "cabin" : "none");
function bagSelect(value, attrs) {
  const v = value || defaultBags();
  return `<select class="input" ${attrs} title="${t("Багаж: у лоукостеров к цене добавится их сбор")}">${[
    ["none", t("Без багажа")], ["cabin", t("С ручной кладью")], ["checked", t("С чемоданом")]]
    .map(([k, l]) => `<option value="${k}"${k === v ? " selected" : ""}>🧳 ${l}</option>`).join("")}</select>`;
}

function defaultParams() {
  return {
    origins: [PROFILE?.home || "YWG"], destinations: [], exclude_destinations: [], countries: [], exclude_countries: [],
    trip_type: "round_trip", depart_from: addDays(7), depart_to: addDays(90), min_nights: 3, max_nights: 14,
    depart_weekdays: [], return_weekdays: [], max_stops: null, max_duration_hours: null, max_price: null,
    airlines_include: [], airlines_exclude: [], currency: myCurrency(), passengers: 1, bags: defaultBags(),
  };
}

function seg(name, options, value) {
  return `<div class="seg" data-seg="${name}">${options.map(([v, l]) => `<button type="button" data-v="${v}" class="${String(v) === String(value) ? "on" : ""}">${l}</button>`).join("")}</div>`;
}
function readSeg(root, name) {
  const v = $(`[data-seg="${name}"] .on`, root)?.dataset.v;
  return v === "" || v === "null" ? null : v;
}
function weekdayPills(name, sel) {
  return `<div class="pills" data-wd="${name}">${WD().map((d, i) => `<button type="button" class="tog${sel.includes(i) ? " on" : ""}" data-v="${i}">${d}</button>`).join("")}</div>`;
}

function radiusSelect(key, value = 0) {
  return `<select class="input" data-k="${key}" style="width:100%">${[0, 100, 200, 300, 500].map((r) => `<option value="${r}" ${r === (value || 0) ? "selected" : ""}>${r ? t("в радиусе {r} км", { r }) : t("нет, только выбранные")}</option>`).join("")}</select>`;
}

function paramsForm(p, { mode, submitLabel = t("Найти"), hideTrip = false }) {
  const el = document.createElement("div");
  const isSearch = mode === "search";
  el.innerHTML = `
    <div class="trip-switch">
      ${seg("trip", [["round_trip", t("Туда-обратно")], ["one_way", t("В одну сторону")]], p.trip_type)}
      <select class="input" data-k="passengers" title="${t("Пассажиры")}">${[1, 2, 3, 4, 5, 6].map((n) => `<option value="${n}" ${n === p.passengers ? "selected" : ""}>${npl(n, "passenger")}</option>`).join("")}</select>
      <select class="input" data-k="currency" title="${t("Валюта")}">${CURRENCIES.map((c) => `<option value="${c}" ${c === p.currency ? "selected" : ""}>${c.toUpperCase()}</option>`).join("")}</select>
      ${bagSelect(p.bags, 'data-k="bags"')}
      ${isSearch ? `<button type="button" class="btn ghost sm more-toggle">${icon("sliders")} ${t("Ещё фильтры")} <span class="count"></span></button>` : ""}
    </div>
    <div class="fields">
      <div class="field" data-slot="origins"><span class="lbl">${t("Откуда")}</span></div>
      <div class="field" data-slot="destinations"><span class="lbl">${t("Куда")}</span></div>
      <div class="field"><span class="lbl">${t("Вылет между")}</span>
        <div class="duo"><input type="date" data-k="depart_from" data-range="search" value="${p.depart_from}"><span>—</span><input type="date" data-k="depart_to" data-range="search" value="${p.depart_to}"></div></div>
      <div class="field nights"><span class="lbl">${t("Ночей")}</span>
        <div class="duo"><input type="number" min="0" max="60" data-k="min_nights" value="${p.min_nights}"><span>—</span><input type="number" min="0" max="60" data-k="max_nights" value="${p.max_nights}"></div></div>
      ${isSearch ? `<div class="go"><button type="submit" class="btn primary big" data-busy=" ${t("Ищу…")}">${icon("search")} ${submitLabel}</button></div>` : ""}
    </div>
    <div class="more${isSearch ? "" : " open"}">
      <div class="grid-2">
        <div class="opt"><span class="lbl">${t("Пересадки")}</span>${seg("stops", [["", t("Любые")], ["0", t("Прямые")], ["1", "≤ 1"], ["2", "≤ 2"]], p.max_stops ?? "")}</div>
        <div class="opt"><span class="lbl">${t("Вылет и из соседних аэропортов")}</span>${radiusSelect("origin_radius_km", p.origin_radius_km)}</div>
        <div class="opt"><span class="lbl">${t("Прилёт и в соседние аэропорты")}</span>${radiusSelect("dest_radius_km", p.dest_radius_km)}<p class="hint">${t("Работает, если в «Куда» выбран город")}</p></div>
        <div class="opt"><span class="lbl">${t("Цена до, за человека")}</span><input class="input" type="number" min="1" data-k="max_price" placeholder="${t("без лимита")}" value="${p.max_price ?? ""}"></div>
        <div class="opt"><span class="lbl">${t("Время в пути туда, до (часов)")}</span><input class="input" type="number" min="1" max="72" step="0.5" data-k="max_duration_hours" placeholder="${t("любое")}" value="${p.max_duration_hours ?? ""}"></div>
        <div class="opt"><span class="lbl">${t("Дни вылета")}</span>${weekdayPills("depart", p.depart_weekdays)}</div>
        <div class="opt ret"><span class="lbl">${t("Дни возвращения")}</span>${weekdayPills("return", p.return_weekdays)}</div>
        <div class="opt wide"><span class="lbl">${t("Только эти страны")}</span><div class="presets">${Object.keys(COUNTRY_PRESETS).map((k) => `<button type="button" class="preset" data-preset="${esc(k)}">${t(k)}</button>`).join("")}</div><div data-slot="countries"></div></div>
        <div class="opt"><span class="lbl">${t("Кроме стран")}</span><div data-slot="exclude_countries"></div></div>
        <div class="opt"><span class="lbl">${t("Кроме городов")}</span><div data-slot="exclude_destinations"></div></div>
        <div class="opt"><span class="lbl">${t("Только авиакомпании")}</span><div data-slot="airlines_include"></div><p class="hint">${t("IATA-коды: AC, WS, F8…")}</p></div>
        <div class="opt"><span class="lbl">${t("Кроме авиакомпаний")}</span><div data-slot="airlines_exclude"></div></div>
      </div>
    </div>`;

  const ci = {
    origins: chipInput({ values: p.origins, label: placeLabel, search: placeSearch, placeholder: t("Город или код") }),
    destinations: chipInput({ values: p.destinations, label: placeLabel, search: placeSearch, placeholder: t("Куда угодно ✦") }),
    countries: chipInput({ values: p.countries, label: countryLabel, search: countrySearch, placeholder: t("Начни вводить страну…"), boxed: true }),
    exclude_countries: chipInput({ values: p.exclude_countries, label: countryLabel, search: countrySearch, placeholder: t("Страна"), boxed: true }),
    exclude_destinations: chipInput({ values: p.exclude_destinations, label: placeLabel, search: placeSearch, placeholder: t("Город"), boxed: true }),
    airlines_include: chipInput({ values: p.airlines_include, label: (c) => esc(c), search: async () => [], freeText: true, placeholder: t("Код + Enter"), boxed: true }),
    airlines_exclude: chipInput({ values: p.airlines_exclude, label: (c) => esc(c), search: async () => [], freeText: true, placeholder: t("Код + Enter"), boxed: true }),
  };
  for (const [k, c] of Object.entries(ci)) $(`[data-slot="${k}"]`, el).append(c.el);
  resolveNames([...p.origins, ...p.destinations, ...p.exclude_destinations]).then(() => ["origins", "destinations", "exclude_destinations"].forEach((k) => ci[k].redraw()));
  loadCountries().then(() => ["countries", "exclude_countries"].forEach((k) => ci[k].redraw()));

  const syncTrip = () => {
    const rt = readSeg(el, "trip") === "round_trip";
    $(".nights", el).style.display = rt ? "" : "none";
    $(".ret", el).style.display = rt ? "" : "none";
  };
  el.addEventListener("click", (e) => {
    const sb = e.target.closest("[data-seg] button");
    if (sb) { $$("button", sb.parentElement).forEach((b) => b.classList.toggle("on", b === sb)); syncTrip(); countMore(); }
    const tg = e.target.closest(".tog");
    if (tg) { tg.classList.toggle("on"); countMore(); }
    const pr = e.target.closest("[data-preset]");
    if (pr) { ci.countries.values = [...ci.countries.values, ...COUNTRY_PRESETS[pr.dataset.preset]]; countMore(); }
    if (e.target.closest(".more-toggle")) $(".more", el).classList.toggle("open");
  });
  el.addEventListener("input", countMore);
  if (hideTrip) $('[data-seg="trip"]', el).style.display = "none";
  syncTrip();

  function read() {
    const num = (k) => { const v = $(`[data-k="${k}"]`, el).value; return v === "" ? null : Number(v); };
    const wd = (n) => $$(`[data-wd="${n}"] .on`, el).map((b) => Number(b.dataset.v));
    const stops = readSeg(el, "stops");
    return {
      origins: ci.origins.values, destinations: ci.destinations.values,
      exclude_destinations: ci.exclude_destinations.values, countries: ci.countries.values, exclude_countries: ci.exclude_countries.values,
      trip_type: readSeg(el, "trip"),
      depart_from: $('[data-k="depart_from"]', el).value, depart_to: $('[data-k="depart_to"]', el).value,
      min_nights: num("min_nights") ?? 0, max_nights: num("max_nights") ?? 30,
      depart_weekdays: wd("depart"), return_weekdays: wd("return"),
      max_stops: stops === null ? null : Number(stops),
      max_duration_hours: num("max_duration_hours"), max_price: num("max_price"),
      airlines_include: ci.airlines_include.values, airlines_exclude: ci.airlines_exclude.values,
      currency: $('[data-k="currency"]', el).value, passengers: Number($('[data-k="passengers"]', el).value),
      bags: $('[data-k="bags"]', el).value,
      origin_radius_km: num("origin_radius_km") ?? 0, dest_radius_km: num("dest_radius_km") ?? 0,
    };
  }
  function countMore() {
    const c = $(".more-toggle .count", el);
    if (!c) return;
    const r = read();
    const n = [r.origin_radius_km, r.dest_radius_km, r.max_stops !== null, r.max_price, r.max_duration_hours, r.depart_weekdays.length, r.return_weekdays.length,
      r.countries.length, r.exclude_countries.length, r.exclude_destinations.length, r.airlines_include.length, r.airlines_exclude.length].filter(Boolean).length;
    c.textContent = n ? `· ${n}` : "";
  }
  setTimeout(countMore);
  return { el, read };
}

// ---------- offer cards ----------
const cardOffers = [];
function card(o, { deal = false, i = 0 } = {}) {
  const ck = cardOffers.push(o) - 1;
  const time = o.source === "google_calendar" ? "" : o.depart_at.slice(11, 16);  // the calendar has dates only
  const hot = deal && (o.new_low || o.big_drop);
  const chg = deal && o.change_pct != null && Math.abs(o.change_pct) >= 1
    ? `<div class="chg ${o.change_pct < 0 ? "down" : "up"}">${o.change_pct < 0 ? "↓" : "↑"} ${Math.abs(Math.round(o.change_pct))}% ${t("с вчера")}</div>` : "";
  const tags = [
    o.new_low ? `<span class="tag hot">🔥 ${t("новый минимум")}</span>` : "",
    o.stops_text ? `<span class="tag${o.stops === 0 && o.return_stops === 0 ? " good" : ""}">${esc(o.stops_text)}</span>` : "",
    o.duration_text ? `<span class="tag">⏱ ${esc(o.duration_text)}</span>` : "",
    o.airline_name ? `<span class="tag" title="${esc(o.airline)} ${esc(o.flight_number)}">${esc(o.airline_name)}</span>` : "",
    o.bag_fee_text ? `<span class="tag" title="${t("Типичный сбор авиакомпании за багаж, уже в цене; точная сумма зависит от даты")}">🧳 ${t("багаж ≈ {p}", { p: esc(o.bag_fee_text) })}</span>` : "",
    deal && o.lowest_text ? `<span class="tag">${t("мин. {p}", { p: esc(o.lowest_text) })}</span>` : "",
  ].join("");
  return `
  <article class="card${hot ? " hot" : ""}" style="animation-delay:${Math.min(i, 12) * 30}ms">
    <div class="card-top">
      <div class="flag">${o.flag}</div>
      <div class="dest"><div class="city">${esc(o.city)}</div><div class="country">${esc(o.country || "")} · ${esc(o.destination)}</div></div>
      <div class="price"><div class="v">${esc(o.price_text)}</div>${chg || `<div class="s">${o.total !== o.price ? t("всего {p}", { p: esc(o.total_text) }) : t("за человека")}</div>`}</div>
    </div>
    <div class="route">
      <div class="leg"><div class="d">${esc(o.depart_text)}</div><div class="t">${esc(o.origin)}${time ? ` · ${time}` : ""}</div></div>
      <div class="line">${o.return_at ? npl(o.nights, "night") : t("в одну сторону")}</div>
      ${o.return_at ? `<div class="leg r"><div class="d">${esc(o.return_text)}</div><div class="t">${t("обратно")}</div></div>` : `<div class="leg r"><div class="d">${esc(o.destination_airport || o.destination)}</div><div class="t">${t("прилёт")}</div></div>`}
    </div>
    <div class="tags">${tags}</div>
    ${o.legs?.length ? legsBlock(o.legs) : `<div class="card-actions">
      <button class="btn dark sm" data-ck="${ck}" title="${t("Реальные рейсы с пересадками, визами и ручной кладью")}">✓ ${t("Рейсы")}</button>
      <a class="btn primary sm" href="${esc(o.book_url)}" target="_blank" rel="noopener">${t("Купить")} ${icon("ext")}</a>
      <a class="btn sm" href="${esc(o.google_url)}" target="_blank" rel="noopener">Google</a>
    </div>`}
  </article>`;
}

// Self-transfer: every flight is a separate ticket, so each gets its own buy link.
function legsBlock(legs) {
  return `<div class="tickets">
    ${legs.map((l) => `<a class="legrow${l.back ? " back" : ""}" href="${esc(l.link)}" target="_blank" rel="noopener">
      <span class="lr">${l.back ? "↩ " : ""}${esc(l.route)}</span>
      <span class="lw">${esc(l.when)} · ${esc(l.airline_name)}</span>
      <b>${esc(l.price_text)}</b>${icon("ext")}</a>`).join("")}
    <p class="hint">⚠️ ${t("Отдельные билеты: багаж забираешь и сдаёшь заново, а если первый рейс опоздает, второй сгорит. Покупай оба сразу.")}</p>
  </div>`;
}

// The fare cache only knows routes people searched lately; a rare route can be empty even with flights.
function noResults(q) {
  const named = q.destinations.length && q.destinations.length <= 3;
  return empty("🧭", t("Ничего не нашлось"), named
    ? t("В кэше цен нет этого направления: его давно никто не искал. Google Flights знает все рейсы, проверь там.")
    : t("Расширь окно дат, разреши пересадки или убери часть фильтров."),
    named ? `<button class="btn primary" id="gtry">${t("Цены на каждый день из Google Flights")}</button>` : "");
}

// A source was down and older cached prices stood in: say from when, so nobody books on a stale number.
function staleNote(iso) {
  if (!iso) return "";
  const at = new Date(iso);
  const hm = at.toTimeString().slice(0, 5);
  const when = at.toDateString() === new Date().toDateString() ? hm : `${fmtDay(toIso(at))} ${hm}`;
  return `<div class="alert stale">⚠️ ${t("Источник цен сейчас не отвечает, показаны сохранённые цены от {t}. Перед покупкой проверь на сайте.", { t: esc(when) })}</div>`;
}

const skeletons = (n = 6) => `<div class="cards">${'<div class="skel"></div>'.repeat(n)}</div>`;
const empty = (e, h, p, extra = "") => `<div class="empty"><div class="e">${e}</div><h3>${h}</h3><p>${p}</p>${extra}</div>`;

function statsTiles(offers) {
  if (!offers.length) return "";
  const prices = offers.map((o) => o.price).sort((a, b) => a - b);
  const med = prices[Math.floor(prices.length / 2)];
  const c = offers.reduce((a, b) => (b.price < a.price ? b : a));
  const fmt = (v) => c.price_text.replace(/[\d\s,]+/, ` ${Math.round(v).toLocaleString(LOCALE[LANG])}`).replace(/\$ /, "$");
  const dests = new Set(offers.map((o) => o.destination)).size;
  return `<div class="stats">
    <div class="stat"><div class="k">${t("Дешевле всего")}</div><div class="v">${esc(c.price_text)}</div><div class="s">${c.flag} ${esc(c.city)}, ${esc(c.depart_text)}</div></div>
    <div class="stat"><div class="k">${t("Медиана")}</div><div class="v">${esc(fmt(med))}</div><div class="s">${t("вариантов: {n}", { n: offers.length })}</div></div>
    <div class="stat"><div class="k">${t("Направлений")}</div><div class="v">${dests}</div><div class="s">${t("под твои фильтры")}</div></div>
  </div>`;
}

// ---------- pages ----------
const SEARCH_KEY = "f4c.search.v1";

function pageExplore() {
  const saved = store.get(SEARCH_KEY, null);
  const p = { ...defaultParams(), ...(saved || {}) };
  if (p.depart_from < isoDay(new Date())) Object.assign(p, { depart_from: addDays(7), depart_to: addDays(90) });
  let offers = [];
  let staleSince = null;
  let group = store.get("f4c.group", true);
  let sort = "price";

  app.innerHTML = `
    <section class="hero"><div class="wrap">
      <svg class="hero-plane" viewBox="0 0 24 24">${ICONS.plane}</svg>
      <h1>${t("Куда улететь")} <em>${t("подешевле?")}</em></h1>
      <p>${t("Самые дешёвые направления из {home}, когда не важно куда. Цены из кэша недавних поисков и напрямую от лоукостеров, без расхода запросов Google. Сохрани поиск как подписку, и отчёт будет приходить каждое утро.", { home: esc(homeName()) })}</p>
    </div></section>
    <div class="wrap">
      <form class="search-card" autocomplete="off"></form>
      <div id="results"></div>
    </div>`;
  const form = paramsForm(p, { mode: "search" });
  $(".search-card").append(form.el);
  const results = $("#results");

  function renderResults() {
    const sorted = [...offers].sort((a, b) =>
      sort === "date" ? a.depart_at.localeCompare(b.depart_at)
        : sort === "duration" ? (a.duration_minutes || 1e9) - (b.duration_minutes || 1e9)
          : a.price - b.price);
    results.innerHTML = `
      <div class="toolbar">
        <h2>${group ? t("Лучшее по направлениям") : t("Все варианты")}<span class="sub">${offers.length}</span></h2>
        <div class="right">
          ${seg("group", [["1", t("По направлениям")], ["0", t("Все даты")]], group ? "1" : "0")}
          <select class="input" id="sort"><option value="price">${t("Сначала дешёвые")}</option><option value="date">${t("По дате вылета")}</option><option value="duration">${t("Самые быстрые")}</option></select>
          <button class="btn dark sm" id="save">${icon("bell")} ${t("Следить за ценой")}</button>
        </div>
      </div>
      ${staleNote(staleSince)}${statsTiles(offers)}
      ${offers.length ? `<div class="cards">${sorted.map((o, i) => card(o, { i })).join("")}</div>`
        : noResults(form.read())}`;
    $("#gtry")?.addEventListener("click", () => {
      // Same cities and dates on the Search page, which asks Google Flights directly.
      const q = form.read();
      const nights = q.trip_type === "round_trip" ? [Math.min(Math.max(q.min_nights || 7, 3), 14)] : [7];
      store.set(FIND_KEY, { ...findState(), origin: q.origins[0], destinations: q.destinations.slice(0, 3), mode: "flex",
        trip: "round_trip", depart_from: q.depart_from, depart_to: q.depart_to, nights, currency: q.currency });
      location.hash = "#/search";
    });
    $("#sort").value = sort;
    $("#sort").onchange = (e) => { sort = e.target.value; renderResults(); };
    $('[data-seg="group"]').onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      group = b.dataset.v === "1";
      store.set("f4c.group", group);
      run();
    };
    $("#save").onclick = () => saveAsWatch(form.read());
  }

  async function run() {
    const params = form.read();
    store.set(SEARCH_KEY, params);
    results.innerHTML = `<div class="toolbar"><h2>${t("Ищу самые дешёвые варианты…")}</h2></div>${skeletons()}`;
    const btn = $('button[type="submit"]');
    try {
      const data = await busy(btn, () => api(`/api/search?group=${group}`, { method: "POST", body: params }));
      offers = data.offers;
      staleSince = data.stale_since;
      renderResults();
    } catch (e) {
      results.innerHTML = `<div class="alert">⚠️ ${esc(e.message)}</div>`;
    }
  }
  $(".search-card").addEventListener("submit", (e) => { e.preventDefault(); run(); });
  run();
}

// ---------- search: a known destination ----------
const FIND_KEY = "f4c.find.v1";

// A search shared as a link (the Telegram bot sends these): #/search?from=TRD&to=GDN&d=2027-01-10&r=2027-01-17
function linkState() {
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  if (!q.get("to")) return {};
  const out = { destinations: q.get("to").toUpperCase().split(",").slice(0, 3), mode: "exact" };
  if (q.get("from")) out.origin = q.get("from").toUpperCase();
  if (q.get("d")) out.depart = q.get("d");
  out.trip = q.get("r") ? "round_trip" : "one_way";
  if (q.get("r")) out.ret = q.get("r");
  if (q.get("n")) out.adults = Math.max(1, Math.min(6, +q.get("n") || 1));
  return out;
}

function findState() {
  const old = store.get(DATES_KEY, null);  // the retired Dates page's form, carried over once
  const base = { origin: PROFILE?.home || "YWG", destinations: [], mode: "exact", trip: "round_trip",
    depart: addDays(14), ret: addDays(21), depart_from: addDays(7), depart_to: addDays(97), nights: [7],
    adults: 1, currency: myCurrency() };
  const s = { ...base, ...(old ? { origin: old.origin, destinations: old.destinations || [], depart_from: old.depart_from,
    depart_to: old.depart_to, nights: old.nights || [7], mode: "flex" } : {}), ...store.get(FIND_KEY, {}), ...linkState() };
  const today = isoDay(new Date());
  if (s.depart < today) Object.assign(s, { depart: base.depart, ret: base.ret });
  if (s.depart_from < today) Object.assign(s, { depart_from: base.depart_from, depart_to: base.depart_to });
  return s;
}

function nearbyHtml(r) {
  const home = r.home.total_text ? t("из дома {p}", { p: esc(r.home.total_text) }) : t("из дома цены нет");
  const rows = r.options.map((o) => `<div class="near-row${o.saving > 0 ? " win" : ""}">
      <div class="near-where"><b>${o.flag} ${esc(o.city)}</b> <span class="code">${o.airport}</span>
        <small>🚗 ${esc(o.drive_text)} · ${o.km} ${t("км")} · ${t("дорога и парковка {p}", { p: esc(o.ground_text) })}</small></div>
      <div class="near-price">${o.total_text ? `<b>${esc(o.total_text)}</b><small>${t("перелёт {p} с человека", { p: esc(o.flight_text) })}</small>` : `<small>${t("цен нет")}</small>`}</div>
      <div class="near-act">${o.saving_text ? `<span class="tag good">−${esc(o.saving_text)}</span>` : ""}
        ${o.google_url ? `<a class="btn sm" href="${esc(o.google_url)}" target="_blank" rel="noopener">Google ${icon("ext")}</a>` : ""}
        <button type="button" class="btn sm ghost" data-from="${o.airport}">${t("Искать отсюда")}</button></div>
    </div>`).join("");
  return `<div class="toolbar"><h2>${t("Соседние аэропорты")} <span class="sub">${home} · ${r.google ? t("цены Google Flights") : t("цены из кэша и лоукостеров")}</span></h2>
      ${r.google ? "" : `<button type="button" class="btn sm dark" data-near-google>${t("Сравнить по Google ({n} запроса)", { n: r.options.length + 1 })}</button>`}</div>
    <p class="hint">${t("Итог за всех пассажиров: перелёт плюс машина туда и обратно (бензин и износ) и парковка {p} в день.", { p: esc(r.parking_per_day) })}</p>
    <div class="near-list">${rows}</div>`;
}

function pageSearch() {
  const s = findState();
  app.innerHTML = `
    <section class="hero"><div class="wrap">
      <svg class="hero-plane" viewBox="0 0 24 24">${ICONS.plane}</svg>
      <h1>${t("Куда летим?")}</h1>
      <p>${t("Реальные рейсы и цены Google Flights на твои даты, плюс лоукостеры и стыковки. Если не знаешь, куда, загляни в «Куда полететь».")}</p>
    </div></section>
    <div class="wrap">
      <form class="search-card find" autocomplete="off">
        <div class="find-top">
          ${seg("mode", [["exact", t("Точные даты")], ["flex", t("Гибкие даты")]], s.mode)}
          <span data-show="exact">${seg("trip", [["round_trip", t("Туда-обратно")], ["open_jaw", t("Разные города")], ["one_way", t("В одну сторону")]], s.trip)}</span>
          <select class="input" name="adults">${[1, 2, 3, 4, 5, 6].map((n) => `<option value="${n}"${n === s.adults ? " selected" : ""}>${npl(n, "passenger")}</option>`).join("")}</select>
          <select class="input" name="currency">${CURRENCIES.map((c) => `<option value="${c}"${c === s.currency ? " selected" : ""}>${c.toUpperCase()}</option>`).join("")}</select>
          ${bagSelect(s.bags, 'name="bags"')}
        </div>
        <div class="fields findf">
          <div class="field" data-slot="origin"><span class="lbl">${t("Откуда")}</span></div>
          <div class="field" data-slot="dests"><span class="lbl">${t("Куда")}</span></div>
          <div class="field" data-slot="back" data-show="oj"><span class="lbl">${t("Обратно из")}</span></div>
          <div class="field" data-show="exact"><span class="lbl">${t("Даты")}</span>
            <div class="duo"><input type="date" name="depart" data-range="find" value="${s.depart}"><span data-show="rt">—</span><input type="date" name="ret" data-range="find" value="${s.ret}" data-show="rt"></div></div>
          <div class="field" data-show="flex"><span class="lbl">${t("Вылет между")}</span>
            <div class="duo"><input type="date" name="from" data-range="flex" value="${s.depart_from}"><span>—</span><input type="date" name="to" data-range="flex" value="${s.depart_to}"></div></div>
          <div class="go"><button type="submit" class="btn primary big" data-busy=" ${t("Ищу…")}">${icon("search")} ${t("Найти")}</button></div>
        </div>
        <div class="nights-row" data-show="flex">
          <label class="switch-row"><span class="switch"><input type="checkbox" name="weekends" ${s.weekends ? "checked" : ""}><span></span></span>${t("Только выходные")}</label>
          <span class="lbl" data-nights>${t("Ночей, до трёх вариантов")}</span>
          <div class="pills" id="nights" data-nights>${NIGHT_CHOICES.map((n) => `<button type="button" class="tog${s.nights.includes(n) ? " on" : ""}" data-n="${n}">${n}</button>`).join("")}</div></div>
        <p class="hint" id="cost"></p>
      </form>
      <div id="fres"></div>
    </div>`;
  const f = $(".search-card");
  const origin = chipInput({ values: [s.origin], label: placeLabel, search: placeSearch, placeholder: t("Город или код"), single: true });
  const dests = chipInput({ values: s.destinations, label: placeLabel, search: placeSearch, placeholder: t("Например, Los Angeles") });
  $('[data-slot="origin"]', f).append(origin.el);
  $('[data-slot="dests"]', f).append(dests.el);
  const back = chipInput({ values: s.return_from ? [s.return_from] : [], label: placeLabel, search: placeSearch, placeholder: t("Например, San Francisco"), single: true });
  $('[data-slot="back"]', f).append(back.el);
  resolveNames([s.origin, ...s.destinations, ...(s.return_from ? [s.return_from] : [])]).then(() => { origin.redraw(); dests.redraw(); back.redraw(); });
  const res = $("#fres");
  const nightsSel = () => $$("#nights .on").map((b) => +b.dataset.n);
  const mode = () => readSeg(f, "mode") || "exact";
  const trip = () => readSeg(f, "trip") || "round_trip";

  function layout() {
    const m = mode(), oj = m === "exact" && trip() === "open_jaw", rt = m === "flex" || trip() !== "one_way";
    $$("[data-show]", f).forEach((el) => {
      const k = el.dataset.show;
      el.hidden = k === "rt" ? !rt : k === "oj" ? !oj : k !== m;
    });
    f.classList.toggle("oj", oj);
    const wk = f.weekends.checked;
    $$("[data-nights]", f).forEach((el) => { el.hidden = wk; });
    // Google queries this search will make; repeats within 6 hours come from the cache.
    const n = Math.max(1, dests.values.length) * (m === "flex" ? (f.weekends.checked ? 2 : Math.max(1, nightsSel().length)) : 1);
    $("#cost").textContent = t("Это {n} запрос(а) к Google. Повтор того же поиска в течение 6 часов бесплатный.", { n });
  }
  f.addEventListener("click", (e) => {
    const b = e.target.closest("[data-seg] button");
    if (b) {
      $$("button", b.parentElement).forEach((x) => x.classList.toggle("on", x === b));
      layout();
    }
    const n = e.target.closest("[data-n]");
    if (n) {
      if (!n.classList.contains("on") && nightsSel().length >= 3) { toast(t("Можно выбрать до трёх вариантов")); return; }
      n.classList.toggle("on");
      layout();
    }
  });
  f.addEventListener("input", layout);
  layout();

  function read() {
    return { origin: origin.values[0] || PROFILE?.home || "YWG", destinations: dests.values.slice(0, 3), mode: mode(), trip: trip(),
      depart: f.depart.value, ret: f.ret.value, depart_from: f.from.value, depart_to: f.to.value,
      nights: nightsSel().length ? nightsSel() : [7], adults: +f.adults.value, currency: f.currency.value, bags: f.bags.value,
      return_from: back.values[0] || "", weekends: f.weekends.checked };
  }

  async function runExact(q) {
    const oj = q.trip === "open_jaw", rt = q.trip !== "one_way";
    if (oj && !q.return_from) { res.innerHTML = `<div class="alert">⚠️ ${t("Укажи, из какого города летишь обратно")}</div>`; return; }
    if (rt && q.ret <= q.depart) { res.innerHTML = `<div class="alert">⚠️ ${t("Дата возвращения должна быть позже вылета")}</div>`; return; }
    const nights = rt ? Math.round((fromIso(q.ret) - fromIso(q.depart)) / 86400000) : 0;
    const backName = oj ? ` · ${t("обратно из {c}", { c: esc(names.get(q.return_from)?.name || q.return_from) })}` : "";
    res.innerHTML = q.destinations.map((d, i) => `<section class="find-dest">
        <div class="toolbar"><h2>${esc(names.get(d)?.name || d)} <span class="sub">${q.origin} → ${d} · ${fmtDay(q.depart)}${rt ? ` → ${fmtDay(q.ret)}` : ""}${backName}</span></h2></div>
        <div class="find-flights" id="ff${i}"></div></section>`).join("")
      + `<section class="find-dest"><div class="toolbar"><h2>${t("Лоукостеры и стыковки")} <span class="sub">${t("без расхода запросов Google")}</span></h2></div><div id="fcheap">${skeletons(3)}</div></section>`
      + (oj ? "" : `<section class="find-dest" id="fnear"></section>`);
    const flights = Promise.all(q.destinations.map((d, i) => mountFlights($(`#ff${i}`), {
      origin: q.origin, dest: d, depart: q.depart, ret: rt ? q.ret : null, return_from: oj ? q.return_from : "",
      adults: q.adults, currency: q.currency })));
    // The same days through the free sources: Ryanair, Wizz, self-transfers and the fare cache.
    // Open jaw is two one-way trips there.
    const one = (from, to, day, trip, n) => api("/api/search?group=false", { method: "POST", body: { ...defaultParams(),
      origins: [from], destinations: to, trip_type: trip, depart_from: day, depart_to: day, min_nights: n, max_nights: n,
      passengers: q.adults, currency: q.currency, bags: q.bags } });
    const legs = oj ? [one(q.origin, q.destinations, q.depart, "one_way", 0), one(q.return_from, [q.origin], q.ret, "one_way", 0)]
      : [one(q.origin, q.destinations, q.depart, q.trip, nights)];
    const cheap = Promise.all(legs).then((parts) => {
      const block = (data) => data.offers.length ? `<div class="cards">${data.offers.slice(0, 12).map((o, i) => card(o, { i })).join("")}</div>` : "";
      const stale = staleNote(parts.map((x) => x.stale_since).filter(Boolean).sort()[0]);
      const html = oj
        ? [[t("Туда"), parts[0]], [t("Обратно"), parts[1]]].map(([h, d]) => block(d) ? `<div class="section-title">${h}</div>${block(d)}` : "").join("")
        : block(parts[0]);
      $("#fcheap").innerHTML = stale + (html || `<p class="hint">${t("На эти даты у лоукостеров и в кэше ничего: смотри рейсы Google выше.")}</p>`);
    }).catch((e) => { $("#fcheap").innerHTML = `<div class="alert">⚠️ ${esc(e.message)}</div>`; });
    const near = oj ? null : loadNearby(q, false);
    await busy($('button[type="submit"]', f), () => Promise.all([flights, cheap, near]));
  }

  // The same trip from bigger airports within a drive (Minneapolis, Fargo for Winnipeg), drive and parking counted.
  async function loadNearby(q, google) {
    const box = $("#fnear");
    if (!box) return;
    const body = { origin: q.origin, destinations: q.destinations, depart: q.depart, return_date: q.trip === "round_trip" ? q.ret : null,
      adults: q.adults, currency: q.currency, google };
    if (google) box.querySelector(".near-list").innerHTML = skeletons(2);
    try {
      const r = await api("/api/nearby", { method: "POST", body });
      if (!r.options.length) { box.innerHTML = ""; return; }
      box.innerHTML = nearbyHtml(r);
      box.querySelector("[data-near-google]")?.addEventListener("click", () => loadNearby(q, true));
      box.querySelectorAll("[data-from]").forEach((b) => b.addEventListener("click", () => {
        origin.values = [b.dataset.from];
        run();
        window.scrollTo({ top: 0, behavior: "smooth" });
      }));
    } catch (e) { box.innerHTML = ""; }
  }

  async function runFlex(q) {
    res.innerHTML = `<div class="toolbar"><h2>${t("Считаю…")}</h2></div>${skeletons(3)}`;
    const body = { origin: q.origin, destinations: q.destinations, depart_from: q.depart_from, depart_to: q.depart_to,
      nights: q.weekends ? [2, 3] : q.nights, currency: q.currency, passengers: q.adults, weekends: q.weekends };
    try {
      const m = await busy($('button[type="submit"]', f), () => api("/api/dates", { method: "POST", body }));
      renderDates(res, m, body);
    } catch (e) { res.innerHTML = `<div class="alert">⚠️ ${esc(e.message)}</div>`; }
  }

  function run() {
    const q = read();
    store.set(FIND_KEY, q);
    store.del(DATES_KEY);
    if (!q.destinations.length) {
      res.innerHTML = empty("✈️", t("Куда летим?"), t("Выбери город в поле «Куда», например Los Angeles. Не знаешь, куда? Открой «Куда полететь»."),
        `<a class="btn" href="#/explore">${t("Куда полететь")}</a>`);
      return;
    }
    return q.mode === "flex" ? runFlex(q) : runExact(q);
  }
  f.addEventListener("submit", (e) => { e.preventDefault(); run(); });
  if (s.destinations.length) run();
  else res.innerHTML = empty("✈️", t("Куда летим?"), t("Выбери город в поле «Куда», например Los Angeles. Не знаешь, куда? Открой «Куда полететь»."),
    `<a class="btn" href="#/explore">${t("Куда полететь")}</a>`);
}

function saveAsWatch(params) {
  const dests = params.destinations.map((c) => names.get(c)?.name || c);
  const suggested = dests.length ? `${params.origins.join(", ")} → ${dests.slice(0, 3).join(", ")}` : `${params.origins.join(", ")} → ${t("куда угодно")}`;
  saveWatch({ params }, suggested);
}

function saveWatch(extra, suggested) {
  const bg = document.createElement("div");
  bg.className = "modal-bg";
  bg.innerHTML = `<form class="modal">
      <h3>🔔 ${t("Новая подписка")}</h3>
      <div class="row"><input class="input" name="name" value="${esc(suggested)}" maxlength="80" required></div>
      <p class="hint" style="margin:0 2px 16px">${t("Каждое утро проверю эти фильтры и пришлю лучшие варианты. Резкое падение цены и новый минимум подсвечу отдельно.")}</p>
      <div style="display:flex;gap:8px;justify-content:flex-end"><button type="button" class="btn ghost" data-x>${t("Отмена")}</button><button class="btn primary">${t("Сохранить")}</button></div>
    </form>`;
  document.body.append(bg);
  $("input", bg).select();
  bg.addEventListener("click", (e) => { if (e.target === bg || e.target.closest("[data-x]")) bg.remove(); });
  $("form", bg).addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const w = await api("/api/watches", { method: "POST", body: { name: $("input", bg).value, ...extra } });
      bg.remove();
      toast(t("Подписка создана"));
      location.hash = `#/watches/${w.id}`;
    } catch (err) { toast(err.message, true); }
  });
}

function watchTags(w) {
  if (w.kind === "tours") {
    const tp = w.tour;
    return [
      `🏝 ${t("тур")} · ${tp.origin} → ${esc(tp.destinations.map((c) => names.get(c)?.name || c).slice(0, 3).join(", "))}${tp.destinations.length > 3 ? ` +${tp.destinations.length - 3}` : ""}`,
      npl(tp.nights, "night"), npl(tp.adults, "adult"), `${fmtDay(tp.depart_from)} – ${fmtDay(tp.depart_to)}`,
      tp.all_inclusive ? "all-inclusive" : "", (tp.stars || []).length ? tp.stars.map((x) => `${x}★`).join(" ") : "",
      tp.max_price_pp ? t("до {p}", { p: `${tp.max_price_pp} ${tp.currency.toUpperCase()}` }) : "",
    ].filter(Boolean).map((x) => `<span class="tag">${x}</span>`).join("");
  }
  const p = w.params;
  const dest = p.destinations.length ? p.destinations.map((c) => names.get(c)?.name || c).slice(0, 3).join(", ") + (p.destinations.length > 3 ? ` +${p.destinations.length - 3}` : "")
    : p.countries.length ? npl(p.countries.length, "country") : t("куда угодно");
  return [
    `${p.origins.join(", ")} → ${esc(dest)}`,
    p.trip_type === "round_trip" ? `${p.min_nights}–${p.max_nights} ${pl(p.max_nights, "night")}` : t("в одну сторону"),
    `${fmtDay(p.depart_from)} – ${fmtDay(p.depart_to)}`,
    p.max_stops === 0 ? t("прямые") : p.max_stops != null ? `≤ ${npl(p.max_stops, "stop")}` : "",
    p.max_price ? t("до {p}", { p: `${p.max_price} ${p.currency.toUpperCase()}` }) : "",
    p.passengers > 1 ? npl(p.passengers, "passenger") : "",
    p.depart_weekdays.length ? `${t("вылет")}: ${p.depart_weekdays.map((d) => WD()[d]).join(", ")}` : "",
    w.target_price ? `🎯 ${t("цель {p}", { p: `${w.target_price} ${p.currency.toUpperCase()}` })}` : "",
  ].filter(Boolean).map((x) => `<span class="tag">${x}</span>`).join("");
}

const TEMPLATES = {
  sun: { name: "Зимнее солнце ☀️", params: { countries: COUNTRY_PRESETS["☀️ Мексика и Карибы"], min_nights: 5, max_nights: 10, max_stops: 1 } },
  europe: { name: "Европа 🏰", params: { countries: COUNTRY_PRESETS["🏰 Европа"], min_nights: 7, max_nights: 16, depart_to: addDays(240) } },
  weekend: { name: "Выходные в США 🇺🇸", params: { countries: ["US"], min_nights: 2, max_nights: 4, depart_weekdays: [3, 4], return_weekdays: [6, 0], max_stops: 1 } },
  anywhere: { name: "Куда угодно до C$500 ✨", params: { max_price: 500 } },
};

async function pageWatches() {
  app.innerHTML = `<div class="wrap">
    <div class="page-head"><div><h1>${t("Подписки")}</h1><p>${t("Что проверять каждое утро и присылать в отчёте.")}</p></div>
      <a class="btn primary" href="#/watches/new">${icon("plus")} ${t("Новая подписка")}</a></div>
    <div id="list">${skeletons(2)}</div></div>`;
  const list = $("#list");
  const watches = await api("/api/watches");
  await resolveNames(watches.flatMap((w) => (w.kind === "tours" ? w.tour.destinations : w.params.destinations)));
  if (!watches.length) {
    list.innerHTML = empty("🔔", t("Пока ни одной подписки"), t("Начни с шаблона или сохрани любой поиск кнопкой «Следить за ценой»."),
      `<div class="presets" style="justify-content:center;margin-top:18px">${Object.entries(TEMPLATES).map(([k, tp]) => `<a class="btn sm" href="#/watches/new?tpl=${k}">${esc(t(tp.name))}</a>`).join("")}</div>`);
    return;
  }
  list.className = "list";
  list.innerHTML = watches.map((w) => `
    <div class="watch${w.active ? "" : " off"}" data-id="${w.id}">
      <div class="ico">${w.kind === "tours" ? "🏝" : icon("bell")}</div>
      <div><h3><a href="#/watches/${w.id}">${esc(w.name)}</a></h3><div class="tags">${watchTags(w)}</div></div>
      <div class="actions">
        <label class="switch" title="${t("Включена")}"><input type="checkbox" ${w.active ? "checked" : ""}><span></span></label>
        <a class="btn sm" href="#/watches/${w.id}">${icon("play")} ${t("Цены")}</a>
        <a class="btn sm ghost" href="#/watches/${w.id}/edit" title="${t("Изменить")}">${icon("edit")}</a>
        <button class="btn sm ghost danger" data-del title="${t("Удалить")}">${icon("trash")}</button>
      </div>
    </div>`).join("");
  list.addEventListener("change", async (e) => {
    const row = e.target.closest(".watch");
    const w = watches.find((x) => x.id === +row.dataset.id);
    w.active = e.target.checked;
    try {
      await api(`/api/watches/${w.id}`, { method: "PUT", body: w });
      row.classList.toggle("off", !w.active);
    } catch (err) { toast(err.message, true); e.target.checked = !w.active; }
  });
  list.addEventListener("click", async (e) => {
    if (!e.target.closest("[data-del]")) return;
    const row = e.target.closest(".watch");
    if (!confirm(t("Удалить подписку вместе с историей цен?"))) return;
    await api(`/api/watches/${row.dataset.id}`, { method: "DELETE" });
    toast(t("Удалено"));
    pageWatches();
  });
}

function sparkline(points) {
  const w = 220, h = 34, pad = 3;
  if (points.length < 2) return `<svg class="spark" viewBox="0 0 ${w} ${h}"><circle cx="${w - pad}" cy="${h / 2}" r="3"/></svg>`;
  const ps = points.map((p) => p.price);
  const min = Math.min(...ps), max = Math.max(...ps), span = max - min || 1;
  const xy = ps.map((v, i) => [pad + (i / (ps.length - 1)) * (w - 2 * pad), pad + (1 - (v - min) / span) * (h - 2 * pad)]);
  const line = xy.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("");
  const [lx, ly] = xy[xy.length - 1];
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><path class="a" d="${line}L${lx},${h}L${pad},${h}Z"/><path class="l" d="${line}"/><circle cx="${lx}" cy="${ly}" r="3"/></svg>`;
}

async function pageWatch(id) {
  app.innerHTML = `<div class="wrap"><div class="page-head"><div><h1>…</h1></div></div>${skeletons(3)}</div>`;
  let w;
  try { w = await api(`/api/watches/${id}`); } catch (e) { app.innerHTML = `<div class="wrap">${empty("🤷", t("Подписка не найдена"), esc(e.message))}</div>`; return; }
  await resolveNames(w.kind === "tours" ? w.tour.destinations : w.params.destinations);
  app.innerHTML = `<div class="wrap">
    <div class="page-head">
      <div><a class="btn ghost sm" href="#/watches" style="margin:0 0 8px -10px">${icon("back")} ${t("Подписки")}</a><h1>${esc(w.name)}</h1><div class="tags" style="margin-top:10px">${watchTags(w)}</div></div>
      <div style="display:flex;gap:8px"><a class="btn" href="#/watches/${id}/edit">${icon("edit")} ${t("Изменить")}</a><button class="btn primary" id="refresh" data-busy=" ${t("Проверяю…")}">${icon("play")} ${t("Проверить сейчас")}</button></div>
    </div>
    <div class="panel"><h2>${t("Сейчас дешевле всего")}</h2><p class="desc">${t("Лучший вариант по каждому направлению. Так выглядит утренний отчёт; изменения считаются от последнего ежедневного прогона.")}</p><div id="deals">${skeletons(3)}</div></div>
    <div class="panel"><h2>${t("История цен")}</h2><p class="desc">${t("Минимальная цена по направлению за каждый день, последние 90 дней.")}</p><div id="hist"></div></div>
  </div>`;

  async function loadDeals() {
    const box = $("#deals");
    try {
      const data = await api(`/api/watches/${id}/preview`, { method: "POST" });
      box.innerHTML = data.deals.length ? `<div class="cards">${data.deals.map((d, i) => (d.package ? tourCard({ ...d.package, change_pct: d.change_pct, new_low: d.new_low }, { i }) : card(d, { deal: true, i }))).join("")}</div>`
        : empty("🧭", t("Под эти фильтры сейчас ничего нет"), t("Попробуй расширить даты или разрешить пересадки."));
    } catch (e) { box.innerHTML = `<div class="alert">⚠️ ${esc(e.message)}</div>`; }
  }
  $("#refresh").onclick = (e) => busy(e.currentTarget, loadDeals);
  loadDeals();

  const hist = await api(`/api/watches/${id}/history`);
  const cur = (w.kind === "tours" ? w.tour.currency : w.params.currency).toUpperCase();
  $("#hist").innerHTML = hist.length ? `<div class="hist">${hist.slice(0, 25).map((s) => {
    const ps = s.points.map((p) => p.price);
    const last = ps[ps.length - 1], low = Math.min(...ps);
    return `<div class="hist-row">
      <div><div class="c">${flagOf(s.country_code)} ${esc(s.city)}</div><div class="n">${s.destination} · ${npl(ps.length, "day")}</div></div>
      ${sparkline(s.points)}
      <div><div class="n">${t("минимум")}</div><div class="p" style="text-align:left">${Math.round(low)} ${cur}</div></div>
      <div><div class="n" style="text-align:right">${t("сейчас")}</div><div class="p">${Math.round(last)} ${cur}</div></div>
    </div>`;
  }).join("")}</div>` : empty("📈", t("История пока пустая"), t("Она начнёт копиться после первого ежедневного отчёта. Можно запустить его вручную на странице «Отчёты»."));
}

async function pageEditor(id) {
  const isNew = id == null;
  let w;
  if (isNew) {
    const tpl = TEMPLATES[new URLSearchParams(location.hash.split("?")[1]).get("tpl")];
    w = { name: tpl ? t(tpl.name) : "", kind: "flights", active: true, top_n: 10, alert_drop_pct: 10, report_always: true, verify_top: 0, params: { ...defaultParams(), ...(tpl?.params || {}) } };
  } else {
    w = await api(`/api/watches/${id}`);
  }
  app.innerHTML = `<div class="wrap">
    <div class="page-head"><div><a class="btn ghost sm" href="${isNew ? "#/watches" : `#/watches/${id}`}" style="margin:0 0 8px -10px">${icon("back")} ${t("Назад")}</a><h1>${isNew ? t("Новая подписка") : t("Изменить подписку")}</h1></div></div>
    <form id="ed">
      <div class="panel">
        <h2>${t("Название и отчёт")}</h2><p class="desc">${t("Как подписка выглядит в утреннем отчёте и когда тебя будить.")}</p>
        <div class="grid-2">
          <div class="opt wide"><span class="lbl">${t("Название")}</span><input class="input" name="name" required maxlength="80" value="${esc(w.name)}" placeholder="${t("Например: Канкун на Новый год")}"></div>
          <div class="opt"><span class="lbl">${t("Вариантов в отчёте")}</span><input class="input" type="number" name="top_n" min="1" max="50" value="${w.top_n}"></div>
          <div class="opt"><span class="lbl">${t("Подсвечивать падение цены от, %")}</span><input class="input" type="number" name="alert_drop_pct" min="0" max="90" value="${w.alert_drop_pct}"></div>
          ${w.kind === "tours" ? "" : `<div class="opt"><span class="lbl">🎯 ${t("Целевая цена")}</span><input class="input" type="number" name="target_price" min="1" step="1" value="${w.target_price ?? ""}" placeholder="${t("например, 350")}"><p class="hint">${t("Напишу сразу, как лучшая цена опустится до неё, не дожидаясь утра. Проверка каждые 3 часа, без расхода кредитов Google.")}</p></div>`}
          <div class="opt"><span class="lbl">${t("Проверять в Google Flights, топ")}</span><input class="input" type="number" name="verify_top" min="0" max="5" value="${w.verify_top ?? 0}"><p class="hint">${t("0 = выкл. Каждая проверка тратит кредит SerpApi.")}</p></div>
          <div class="opt"><span class="lbl">${t("Когда присылать")}</span>${seg("always", [["1", t("Каждый день")], ["0", t("Только при падении")]], w.report_always ? "1" : "0")}</div>
          <div class="opt"><span class="lbl">${t("Статус")}</span><label class="switch-row"><span class="switch"><input type="checkbox" name="active" ${w.active ? "checked" : ""}><span></span></span>${t("Включена")}</label></div>
        </div>
      </div>
      <div class="panel"><h2>${t("Что ищем")}</h2><p class="desc">${t("Пустое поле «Куда» значит «куда угодно». Сузить можно странами, днями недели, пересадками и ценой.")}</p><div id="pf"></div></div>
      <div class="form-actions">
        ${isNew ? "" : `<button type="button" class="btn danger" id="del">${icon("trash")} ${t("Удалить")}</button>`}
        <button class="btn primary" data-busy=" ${t("Сохраняю…")}">${t("Сохранить")}</button>
      </div>
    </form></div>`;
  const isTour = w.kind === "tours";
  const pf = isTour ? tourForm(w.tour) : paramsForm(w.params, { mode: "watch" });
  $("#pf").append(pf.el);
  const f = $("#ed");
  f.addEventListener("click", (e) => {
    const b = e.target.closest('[data-seg="always"] button');
    if (b) $$('[data-seg="always"] button', f).forEach((x) => x.classList.toggle("on", x === b));
  });
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = {
      name: f.name.value.trim(), active: f.active.checked, top_n: +f.top_n.value, alert_drop_pct: +f.alert_drop_pct.value,
      verify_top: +f.verify_top.value, report_always: readSeg(f, "always") === "1", kind: w.kind || "flights",
      target_price: f.target_price?.value ? +f.target_price.value : null,
      ...(isTour ? { tour: pf.read(), params: w.params } : { params: pf.read() }),
    };
    try {
      const saved = await busy(e.submitter, () => api(isNew ? "/api/watches" : `/api/watches/${id}`, { method: isNew ? "POST" : "PUT", body }));
      toast(t("Сохранено"));
      location.hash = `#/watches/${saved.id}`;
    } catch (err) { toast(err.message, true); }
  });
  $("#del")?.addEventListener("click", async () => {
    if (!confirm(t("Удалить подписку вместе с историей цен?"))) return;
    await api(`/api/watches/${id}`, { method: "DELETE" });
    location.hash = "#/watches";
  });
}

async function pageReports() {
  app.innerHTML = `<div class="wrap">
    <div class="page-head"><div><h1>${t("Отчёты")}</h1><p id="rsub">${t("Ежедневная сводка по всем включённым подпискам.")}</p></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button class="btn" id="test" data-busy=" ${t("Отправляю…")}">${icon("send")} ${t("Тест уведомлений")}</button>
        <button class="btn primary" id="run" data-busy=" ${t("Собираю…")}">${icon("play")} ${t("Сформировать и отправить")}</button>
      </div></div>
    <div id="rep">${skeletons(2)}</div></div>`;
  const st = await api("/api/status").catch(() => null);
  if (st) $("#rsub").textContent = t("Каждый день в {time} ({tz}) по всем включённым подпискам.", { time: st.report_time, tz: st.timezone });
  $("#test").onclick = (e) => busy(e.currentTarget, async () => {
    try {
      const r = await api("/api/notify/test", { method: "POST" });
      r.errors.length ? toast(r.errors.join("; "), true) : toast(t("Отправлено: {to}", { to: r.delivered.join(", ") }));
    } catch (err) { toast(err.message, true); }
  });
  $("#run").onclick = (e) => busy(e.currentTarget, async () => {
    try {
      const r = await api("/api/reports/run", { method: "POST" });
      if (r.errors.length) toast(r.errors.join("; "), true);
      else toast(r.delivered.length ? t("Отчёт отправлен: {to}", { to: r.delivered.join(", ") }) : t("Отчёт собран (каналы доставки не настроены)"));
      draw(r.report_id);
    } catch (err) { toast(err.message, true); }
  });

  async function draw(selected) {
    const reports = await api("/api/reports");
    const box = $("#rep");
    if (!reports.length) {
      box.innerHTML = empty("📬", t("Отчётов ещё не было"), t("Первый придёт по расписанию. Или нажми «Сформировать и отправить», чтобы получить его прямо сейчас."));
      return;
    }
    selected = selected || reports[0].id;
    box.innerHTML = `<div class="reports">
      <div class="rlist">${reports.map((r) => `
        <button class="ritem${r.id === selected ? " on" : ""}" data-id="${r.id}">
          <span class="t">${esc(r.title)}</span>
          <span class="m"><span>${r.created_at.slice(11, 16)}</span>${r.summary.cheapest ? `<span>${r.summary.cheapest.flag} ${esc(r.summary.cheapest.city)} ${esc(r.summary.cheapest.price_text)}</span>` : ""}${r.summary.flagged ? `<span style="color:var(--accent)">🔥 ${r.summary.flagged}</span>` : ""}<span>${r.delivered.length ? "✓ " + r.delivered.join(", ") : t("не отправлен")}</span></span>
        </button>`).join("")}</div>
      <iframe class="frame" title="${t("Отчёт")}" src="/reports/${selected}"></iframe>
    </div>`;
    $(".rlist").onclick = (e) => {
      const b = e.target.closest(".ritem");
      if (!b) return;
      $$(".ritem").forEach((x) => x.classList.toggle("on", x === b));
      $(".frame").src = `/reports/${b.dataset.id}`;
    };
  }
  draw();
}

// ---------- drawer: real itineraries, layovers, hotels ----------
function openDrawer(title, sub = "") {
  $(".drawer")?.remove();
  $(".drawer-bg")?.remove();
  const bg = document.createElement("div");
  bg.className = "drawer-bg";
  const d = document.createElement("aside");
  d.className = "drawer";
  d.innerHTML = `<div class="drawer-head"><div><h3></h3><div class="sub"></div></div><button class="btn ghost sm x" aria-label="${t("Закрыть")}">✕</button></div><div class="drawer-body"></div>`;
  document.body.append(bg, d);
  document.body.style.overflow = "hidden";
  const close = () => { bg.remove(); d.remove(); document.body.style.overflow = ""; document.removeEventListener("keydown", onKey); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  bg.onclick = close;
  $(".x", d).onclick = close;
  $("h3", d).textContent = title;
  $(".sub", d).textContent = sub;
  return { body: $(".drawer-body", d), close };
}

const VISA_ICON = { ok: "🛂 ✓", check: "🛂 ?", visa: "⛔" };

function layoverHtml(l) {
  const bad = l.too_short || l.too_long || l.visa === "visa";
  const warn = !bad && (l.visa === "check" || l.overnight || l.change_to);
  const reason = l.too_short ? t("меньше твоего минимума") : l.too_long ? t("дольше максимума") : "";
  return `<div class="lay ${bad ? "bad" : warn ? "warn" : "okay"}">
    <span>⏱ ${esc(l.text)} · ${l.flag} ${esc(l.city)} (${l.airport})</span>
    ${l.overnight ? `<span>🌙 ${t("ночью")}</span>` : ""}${l.change_to ? `<span>🚕 ${t("смена аэропорта")} → ${esc(l.change_to)}</span>` : ""}${reason ? `<span>· ${reason}</span>` : ""}
    ${l.needs_hotel ? `<button class="btn sm" data-hotel="${l.airport}" data-date="${l.arrive_date}" data-nights="${l.nights}" data-arrive="${esc(l.arrive_at || "")}" data-depart="${esc(l.next_depart_at || "")}">🛏 ${t("Отели рядом")}</button>` : ""}
    <div class="note">${VISA_ICON[l.visa] || ""} ${esc(l.visa_note)}</div>
  </div>`;
}

function itinHtml(v, { pickable = false, buyUrl = "" } = {}) {
  const logo = v.segments.find((s) => s.logo)?.logo;
  let tl = "";
  v.segments.forEach((s, i) => {
    tl += `<div class="seg-row">
      <div class="when">${s.dep_time} ${esc(s.from)} → ${s.arr_time}${s.next_day ? '<span class="nd">+1</span>' : ""} ${esc(s.to)} <span>· ${esc(s.from_city)} → ${esc(s.to_city)}</span></div>
      <div class="fl">${esc(s.dep_date)} · ${esc(s.airline)} ${esc(s.flight_number)}${s.airplane ? " · " + esc(s.airplane) : ""} · ${esc(s.duration_text)}</div>
    </div>`;
    if (v.layovers[i]) tl += layoverHtml(v.layovers[i]);
  });
  return `<div class="itin${v.ok ? "" : " bad"}">
    <div class="itin-top">
      ${logo ? `<img class="logo" src="${esc(logo)}" alt="">` : `<span class="logo" style="display:grid;place-items:center">✈</span>`}
      <div style="min-width:0"><div class="air">${esc(v.airlines.join(" + ") || "—")}</div>
        <div class="meta">${v.stops ? npl(v.stops, "stop") : t("прямой")} · ${esc(v.duration_text)}</div></div>
      <div class="pr"><div class="v">${esc(v.price_text)}</div><div class="meta">${v.ok ? `✓ ${t("под твои правила")}` : t("не подходит")}</div></div>
    </div>
    <div class="tl">${tl}</div>
    ${v.warnings.length ? `<div class="warns">${v.warnings.map((w) => `<div>⚠️ ${esc(w)}</div>`).join("")}</div>` : ""}
    ${pickable && v.departure_token ? `<div class="itin-actions"><button class="btn dark sm" data-token="${esc(v.departure_token)}">${t("Выбрать и показать обратные рейсы →")}</button></div>` : ""}
    ${buyUrl && v.ok ? `<div class="itin-actions"><a class="btn primary sm" href="${esc(buyUrl)}" target="_blank" rel="noopener">${t("Выбрать этот обратный рейс в Google Flights")} ${icon("ext")}</a></div>` : ""}
  </div>`;
}

function insightHtml(ins) {
  if (!ins || !ins.level) return "";
  const range = ins.low && ins.high ? `<small>${t("Обычно {a}–{b} за этот маршрут", { a: Math.round(ins.low), b: Math.round(ins.high) })}</small>` : "";
  const ico = { low: "🟢", typical: "⚪️", high: "🟠" }[ins.level] || "";
  return `<div class="insight ${ins.level}">${ico}<div>${esc(ins.text)}${range}</div></div>`;
}

// `returns`: the second step of a round trip, where each option is bought in Google Flights.
function flightsHtml(view, { pickable = false, returns = false } = {}) {
  const buyUrl = returns ? view.google_url : "";
  const good = view.itineraries.filter((v) => v.ok);
  const bad = view.itineraries.filter((v) => !v.ok);
  const p = view.profile || {};
  const entry = view.itineraries[0]?.entry;
  return `${staleNote(view.stale_since)}${insightHtml(view.insight)}
    <div class="rules">
      ${p.min_layover ? `<span class="tag">⏱ ${t("пересадка от {t}", { t: esc(p.min_layover) })}</span>` : ""}
      ${p.bags != null ? `<span class="tag">🎒 ${p.bags ? t("ручная кладь в цене") : t("только личная вещь")}</span>` : ""}
      ${entry ? `<span class="tag">${VISA_ICON[entry.status]} ${t("въезд")}: ${esc(entry.note)}</span>` : ""}
      ${view.google_url ? `<a class="btn sm primary" style="margin-left:auto" href="${esc(view.google_url)}" target="_blank" rel="noopener">${t("Купить в Google Flights")} ${icon("ext")}</a>` : ""}
    </div>
    ${good.length ? good.map((v) => itinHtml(v, { pickable, buyUrl })).join("")
      : empty("🧭", t("Нет рейсов под твои правила"), t("Пересадки короче минимума или визовые ограничения. Попробуй соседние даты или страницу «Маршрут»."))}
    ${bad.length ? `<button class="btn ghost more-bad" data-showbad>${t("Показать ещё {n}, не подходящих под правила", { n: bad.length })}</button><div class="badlist" hidden>${bad.map((v) => itinHtml(v)).join("")}</div>` : ""}`;
}

const HOTEL_SORTS = {
  price: (a, b) => (a.price ?? 1e9) - (b.price ?? 1e9),
  km: (a, b) => (a.km ?? 1e9) - (b.km ?? 1e9),
  rating: (a, b) => (b.rating ?? 0) - (a.rating ?? 0) || (b.reviews ?? 0) - (a.reviews ?? 0),
};
const ROUTE_FROM_KM = 2;  // closer than this, walk or take the shuttle

function hotelsHtml(r, sort = "price", canRoute = false) {
  if (!r.hotels.length) return empty("🛏", t("Отелей не нашлось"), t("Попробуй другой аэропорт или переночуй в зоне вылета."));
  const list = r.hotels.map((h, i) => ({ ...h, i })).sort(HOTEL_SORTS[sort] || HOTEL_SORTS.price);
  return `<div class="hotels-bar"><p class="hint">${t("Цена за ночь. Отели у {a}.", { a: esc(r.airport_name) })}</p>
      <select class="input" data-hsort>
        <option value="price"${sort === "price" ? " selected" : ""}>${t("Сначала дешёвые")}</option>
        <option value="km"${sort === "km" ? " selected" : ""}>${t("Ближе к аэропорту")}</option>
        <option value="rating"${sort === "rating" ? " selected" : ""}>${t("Лучший рейтинг")}</option>
      </select></div>` + list.map((h) => `
    <div class="hotel-wrap">
    <a class="hotel" href="${esc(h.link)}" target="_blank" rel="noopener">
      ${h.thumbnail ? `<img src="${esc(h.thumbnail)}" alt="" loading="lazy">` : '<span class="ph">🛏</span>'}
      <div><div class="n">${esc(h.name)}</div>
        <div class="m">${h.rating ? `★ ${h.rating} (${h.reviews})` : ""}${h.stars ? ` · ${h.stars}★` : ""}${h.km != null ? ` · ${t("{km} км от аэропорта", { km: h.km })}` : ""}</div>
        <div class="m">${h.amenities.slice(0, 3).map(esc).join(" · ")}</div></div>
      <div class="p">${esc(h.price_text)}<small>${t("за ночь")}</small></div>
    </a>
    ${canRoute && h.km >= ROUTE_FROM_KM && h.lat != null ? `<button class="btn ghost sm hroute-btn" data-hroute="${h.i}">🚌 ${t("Как добраться из аэропорта и обратно")}</button><div class="hroute" hidden></div>` : ""}
    </div>`).join("");
}

function groundHtml(g) {
  if (g.estimated) return `<div class="m">🚕 ${t("≈ {t} на такси или машине: расписания транспорта на это время нет", { t: esc(g.text) })}</div>`;
  return `<div class="m">${esc(g.depart)} → ${esc(g.arrive)} · ${esc(g.text)}${g.transfers ? ` · ${npl(g.transfers, "stop")}` : ""}${g.typical ? ` · ${t("по обычному расписанию")}` : ""}</div>
    ${g.legs.map((l) => `<div class="leg-line">${l.icon} ${esc(l.depart)} ${esc(l.name || "")} · ${esc(l.from)} → ${esc(l.to)} ${esc(l.arrive)}</div>`).join("")}`;
}

function hotelRouteHtml(v) {
  const tips = [];
  if (v.after_checkout_text && v.checkout) tips.push(t("Выселение в {c}, выезжать позже: после него ещё {w}. Вещи можно оставить на ресепшене.", { c: v.checkout, w: esc(v.after_checkout_text) }));
  if (v.short_stay) tips.push(t("В отеле получится всего {h}: проверь, стоит ли оно того.", { h: esc(v.hours_text) }));
  if (!v.back_on_time) tips.push(t("Общественный транспорт не довезёт вовремя: закладывай такси."));
  return `<div class="hr-step"><b>✈️ → 🛏 ${t("После посадки")}</b>${groundHtml(v.there)}
      <a href="${esc(v.maps_there)}" target="_blank" rel="noopener">${t("Маршрут в Google Maps")} ${icon("ext")}</a></div>
    <div class="hr-step"><b>🛏 → ✈️ ${t("Выехать из отеля не позже {t}", { t: esc(v.leave_by) })}</b>
      <div class="m">${t("В аэропорту к {t}: за 3 часа до вылета", { t: esc(v.be_at_airport) })}</div>${groundHtml(v.back)}
      <a href="${esc(v.maps_back)}" target="_blank" rel="noopener">${t("Маршрут в Google Maps")} ${icon("ext")}</a></div>
    ${tips.map((x) => `<p class="hint">💡 ${x}</p>`).join("")}`;
}

// Shared click handling inside a drawer: reveal unsuitable flights, open hotels, step back.
function wireDrawer(dr, { adults = 1, currency = "cad" } = {}) {
  const history = [];
  let hotels = null, stay = {};
  const show = (html) => { dr.body.innerHTML = html; dr.body.scrollTop = 0; };
  dr.body.addEventListener("click", async (e) => {
    const more = e.target.closest("[data-showbad]");
    if (more) { more.remove(); $(".badlist", dr.body).hidden = false; }
    if (e.target.closest("[data-back]")) show(history.pop());
    const h = e.target.closest("[data-hotel]");
    if (h) {
      history.push(dr.body.innerHTML);
      stay = { airport: h.dataset.hotel, arrive: h.dataset.arrive, depart: h.dataset.depart };
      show(`<button class="btn ghost sm" data-back>${icon("back")} ${t("Назад")}</button><div class="section-title">${t("Отели у аэропорта {a}", { a: esc(h.dataset.hotel) })}</div><div class="hotels-list">${skeletons(3)}</div>`);
      try {
        hotels = await api(`/api/hotels?airport=${h.dataset.hotel}&check_in=${h.dataset.date}&nights=${h.dataset.nights}&adults=${adults}&currency=${currency}`);
        $(".hotels-list", dr.body).innerHTML = hotelsHtml(hotels, "price", !!(stay.arrive && stay.depart));
      } catch (err) { $(".hotels-list", dr.body).innerHTML = `<div class="alert">⚠️ ${esc(err.message)}</div>`; }
    }
    const rb = e.target.closest("[data-hroute]");
    if (rb && hotels) {
      const box = rb.nextElementSibling;
      if (!box.hidden) { box.hidden = true; return; }
      box.hidden = false;
      if (box.dataset.loaded) return;
      const ht = hotels.hotels[+rb.dataset.hroute];
      box.innerHTML = `<p class="hint">${t("Считаю маршрут…")}</p>`;
      try {
        const q = new URLSearchParams({ airport: stay.airport, lat: ht.lat, lon: ht.lon, arrive: stay.arrive, depart: stay.depart });
        box.innerHTML = hotelRouteHtml(await api(`/api/hotels/route?${q}`));
        box.dataset.loaded = "1";
      } catch (err) { box.innerHTML = `<div class="alert">⚠️ ${esc(err.message)}</div>`; }
    }
  });
  dr.body.addEventListener("change", (e) => {
    const sel = e.target.closest("[data-hsort]");
    if (sel && hotels) $(".hotels-list", dr.body).innerHTML = hotelsHtml(hotels, sel.value, !!(stay.arrive && stay.depart));
  });
  return { history, show };
}

// Real flights from Google for one route and day, outbound first and then the returns for the chosen one.
// Lives in any container: the drawer behind a card's "Flights" button, or the Search page itself.
async function mountFlights(box, o) {
  const rt = !!o.ret;
  const body = { origin: o.origin, destinations: [o.dest], depart: o.depart, return_date: o.ret || null,
    adults: o.adults || 1, currency: o.currency || "cad", max_stops: o.max_stops ?? null, return_from: o.return_from || "" };
  const { history, show } = wireDrawer({ body: box }, body);

  box.addEventListener("click", async (e) => {
    const tk = e.target.closest("[data-token]");
    if (!tk) return;
    history.push(box.innerHTML);
    const node = tk.closest(".itin").cloneNode(true);
    node.querySelector(".itin-actions")?.remove();
    show(`<button class="btn ghost sm" data-back>${icon("back")} ${t("Назад к рейсам туда")}</button><div class="section-title">${t("Туда")}</div>${node.outerHTML}<div class="section-title">${t("Обратно")}</div>${skeletons(2)}`);
    try {
      const v = await api("/api/flights/check", { method: "POST", body: { ...body, departure_token: tk.dataset.token } });
      box.lastElementChild.remove();
      box.insertAdjacentHTML("beforeend", flightsHtml(v, { returns: true }));
    } catch (err) { box.insertAdjacentHTML("beforeend", `<div class="alert">⚠️ ${esc(err.message)}</div>`); }
  });

  show(skeletons(3));
  try {
    const v = await api("/api/flights/check", { method: "POST", body });
    show(flightsHtml(v, { pickable: rt }));
    return v;
  } catch (err) { show(`<div class="alert">⚠️ ${esc(err.message)}</div>`); return null; }
}

function checkFlights(o) {
  const dr = openDrawer(`${o.title || o.dest}`, `${o.origin} → ${o.dest} · ${fmtDay(o.depart)}${o.ret ? ` → ${fmtDay(o.ret)}` : ` · ${t("в одну сторону")}`}`);
  return mountFlights(dr.body, o);
}

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-ck]");
  if (!b) return;
  const o = cardOffers[+b.dataset.ck];
  checkFlights({
    origin: o.origin, dest: o.destination_airport || o.destination, title: `${o.flag} ${o.city}`,
    depart: o.depart_at.slice(0, 10), ret: o.return_at ? o.return_at.slice(0, 10) : null,
    adults: Math.max(1, Math.round(o.total / o.price)), currency: o.currency,
  });
});

// ---------- price calendar (flexible dates) ----------
const DATES_KEY = "f4c.dates.v2";  // the old Dates page's saved form, read once to carry it over
const NIGHT_CHOICES = [3, 4, 5, 6, 7, 8, 9, 10, 12, 14];

function bars(stats, title) {
  const vals = stats.map((x) => x.median).filter((v) => v != null);
  if (!vals.length) return `<div class="panel"><h2>${title}</h2><p class="desc">${t("Мало данных.")}</p></div>`;
  const max = Math.max(...vals), min = Math.min(...vals);
  const best = stats.find((x) => x.median === min);
  return `<div class="panel"><h2>${title}</h2><p class="desc">${t("Лучше всего: {d}. Медиана самых дешёвых цен по дням.", { d: `<b>${WD()[best.weekday]}</b>` })}</p>
    <div class="bars">${stats.map((x) => `<div class="bar${x.median === min ? " best" : ""}">
      <b>${x.median != null ? Math.round(x.median) : "—"}</b><i style="height:${x.median != null ? 18 + 82 * (x.median / max) : 4}%"></i><span>${WD()[x.weekday]}</span></div>`).join("")}</div></div>`;
}

function calendarHtml(days) {
  // Month grids with a price on every day; colour runs from cheapest (green) to dearest.
  const byDate = new Map(days.map((d) => [d.date, d]));
  const prices = days.map((d) => d.price);
  const lo = Math.min(...prices), hi = Math.max(...prices);
  const first = fromIso(days[0].date), last = fromIso(days[days.length - 1].date);
  let html = "";
  for (let y = first.getFullYear(), mo = first.getMonth(); new Date(y, mo, 1) <= last; mo++) {
    if (mo > 11) { mo = 0; y++; }
    const start = new Date(y, mo, 1);
    const dim = new Date(y, mo + 1, 0).getDate();
    let cells = '<span class="pc-pad"></span>'.repeat(dowMon(start));
    for (let d = 1; d <= dim; d++) {
      const iso = `${y}-${pad2(mo + 1)}-${pad2(d)}`;
      const c = byDate.get(iso);
      if (!c) { cells += `<span class="pc-day none"><i>${d}</i></span>`; continue; }
      const x = hi > lo ? (c.price - lo) / (hi - lo) : 0;
      const tone = x < 0.2 ? "t0" : x < 0.45 ? "t1" : x < 0.75 ? "t2" : "t3";
      cells += `<button type="button" class="pc-day ${tone}${c.price === lo ? " best" : ""}" data-d="${iso}" data-dest="${esc(c.destination)}" title="${esc(c.price_text)}"><i>${d}</i><b>${Math.round(c.price)}</b></button>`;
    }
    html += `<div class="pc-month"><div class="dp-title">${esc(monthTitle(y, mo))}</div><div class="pc-grid">${WD().map((w) => `<span class="dp-wd">${w}</span>`).join("")}${cells}</div></div>`;
  }
  return `<div class="pc-months">${html}</div><div class="legend"><span class="pc-key t0"></span>${t("дешевле")}<span class="pc-key t3"></span>${t("дороже")}</div>`;
}

function renderDates(res, m, body) {
  const keys = Object.keys(m.calendar || {}).sort((a, b) => a - b);
  if (!keys.length) {
    res.innerHTML = empty("🧭", t("Нет цен на эти даты"), m.source === "google"
      ? t("Google не нашёл рейсов по этому маршруту. Попробуй соседний аэропорт или другие даты.")
      : t("По этому направлению мало свежих поисков. Расширь окно дат, разреши пересадки или проверь конкретные даты через «Маршрут»."));
    return;
  }
  let tab = keys[0];
  const sourceNote = m.source === "google" ? t("Цены Google Flights за 1 взрослого, туда-обратно.") : `⚠️ ${t("Без ключа SerpApi данные из кэша Travelpayouts, их мало.")}`;
  res.innerHTML = `
    ${staleNote(m.stale_since)}<div class="toolbar"><h2>${t("Самые дешёвые комбинации")}</h2><span class="hint" style="margin:0">${esc(sourceNote)}</span></div>
    <div class="cards">${m.top.slice(0, 6).map((o, i) => card(o, { i })).join("")}</div>
    <div class="wd-grid" style="margin-top:16px">${bars(m.depart_weekdays, t("День вылета"))}${bars(m.return_weekdays, t("День возвращения"))}</div>
    <div class="panel" style="margin-top:16px"><div class="pc-head"><div><h2>${t("Календарь цен")}</h2><p class="desc">${t("Нажми на день, чтобы увидеть реальные рейсы.")}</p></div>
      ${keys.length > 1 ? seg("pcn", keys.map((k) => [k, npl(+k, "night")]), tab) : `<span class="tag">${npl(+tab, "night")}</span>`}</div>
      <div id="pcal">${calendarHtml(m.calendar[tab])}</div></div>`;
  const pcn = $('[data-seg="pcn"]');
  if (pcn) pcn.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    tab = b.dataset.v;
    $$("button", pcn).forEach((x) => x.classList.toggle("on", x === b));
    $("#pcal").innerHTML = calendarHtml(m.calendar[tab]);
  };
  $("#pcal").parentElement.onclick = (e) => {
    const d = e.target.closest(".pc-day[data-d]");
    if (!d) return;
    const ret = new Date(fromIso(d.dataset.d).getTime() + +tab * 86400000);
    checkFlights({ origin: body.origin, dest: d.dataset.dest, title: names.get(d.dataset.dest)?.name || d.dataset.dest,
      depart: d.dataset.d, ret: toIso(ret), adults: 1, currency: body.currency });
  };
}

// ---------- door-to-door route ----------
function askName(title, value, hint) {
  return new Promise((resolve) => {
    const bg = document.createElement("div");
    bg.className = "modal-bg";
    bg.innerHTML = `<form class="modal"><h3>${title}</h3>
      <div class="row"><input class="input" name="name" value="${esc(value)}" maxlength="80" required></div>
      ${hint ? `<p class="hint" style="margin:0 2px 16px">${hint}</p>` : ""}
      <div style="display:flex;gap:8px;justify-content:flex-end"><button type="button" class="btn ghost" data-x>${t("Отмена")}</button><button class="btn primary">${t("Сохранить")}</button></div></form>`;
    document.body.append(bg);
    $("input", bg).select();
    bg.addEventListener("click", (e) => { if (e.target === bg || e.target.closest("[data-x]")) { bg.remove(); resolve(null); } });
    $("form", bg).addEventListener("submit", (e) => { e.preventDefault(); const v = $("input", bg).value.trim(); bg.remove(); resolve(v || null); });
  });
}

const PLAN_KEY = "f4c.plan.v2";

function destPicker(host, initial, onChange) {
  // One destination: a city from the directory or any address/town from the geocoder.
  let value = initial;
  const box = document.createElement("div");
  box.className = "rel";
  box.innerHTML = `<div class="chips"></div><div class="ac"></div>`;
  host.append(box);
  const chips = $(".chips", box), ac = $(".ac", box);
  const input = document.createElement("input");
  input.placeholder = t("Город, посёлок или адрес");
  input.autocomplete = "off";
  let items = [], hl = 0, timer;
  const draw = () => {
    chips.innerHTML = value ? `<span class="chip"><span class="cl">${value.city ? placeLabel(value.city) : `📍 ${esc(value.name)}`}</span><button type="button" aria-label="${t("Убрать")}">×</button></span>` : "";
    chips.append(input);
    input.placeholder = value ? "" : t("Город, посёлок или адрес");
    input.style.display = value ? "none" : "";
  };
  const close = () => { ac.classList.remove("open"); items = []; };
  const drawAc = () => {
    if (!items.length) return close();
    ac.innerHTML = items.map((it, i) => `<div data-i="${i}" class="${i === hl ? "hl" : ""}">${it.html}</div>`).join("");
    ac.classList.add("open");
  };
  const choose = (it) => { value = it.value; input.value = ""; close(); draw(); onChange(value); };
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) return close();
    timer = setTimeout(async () => {
      const [cities, spots] = await Promise.all([placeSearch(q).catch(() => []), q.length >= 3 ? api(`/api/geocode?q=${encodeURIComponent(q)}`).catch(() => []) : []]);
      items = [
        ...cities.slice(0, 5).map((c) => ({ html: c.html, value: { city: c.code } })),
        ...spots.slice(0, 5).map((p) => ({ html: `<span class="f">📍</span><span><div class="n">${esc(p.name)}</div><div class="c">${esc(p.detail || t("адрес или населённый пункт"))}</div></span>`, value: { name: p.name, lat: p.lat, lon: p.lon } })),
      ];
      hl = 0;
      drawAc();
    }, 220);
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" && items.length) { hl = (hl + 1) % items.length; drawAc(); e.preventDefault(); }
    else if (e.key === "ArrowUp" && items.length) { hl = (hl - 1 + items.length) % items.length; drawAc(); e.preventDefault(); }
    else if (e.key === "Enter") { e.preventDefault(); if (items[hl]) choose(items[hl]); }
    else if (e.key === "Escape") close();
  });
  input.addEventListener("blur", () => setTimeout(close, 150));
  ac.addEventListener("mousedown", (e) => { const d = e.target.closest("[data-i]"); if (d) { e.preventDefault(); choose(items[+d.dataset.i]); } });
  chips.addEventListener("click", (e) => { if (e.target.closest("button")) { value = null; draw(); onChange(null); input.focus(); } else input.focus(); });
  if (value?.city) resolveNames([value.city]).then(draw);
  draw();
  return { get value() { return value; } };
}

function pagePlan() {
  const s = { dest: null, depart: addDays(30), ret: addDays(40), oneway: false, radius: 400, adults: 1, sort: "score", ...store.get(PLAN_KEY, {}) };
  if (s.depart < isoDay(new Date())) Object.assign(s, { depart: addDays(30), ret: addDays(40) });
  app.innerHTML = `<div class="wrap">
    <div class="page-head"><div><h1>${t("Маршрут от двери до двери")}</h1><p>${t("Куда тебе на самом деле надо: город, посёлок или адрес друга. Сравню перелёт в ближайший аэропорт и в крупные соседние с поездом или автобусом, по цене, времени в пути и пересадкам.")}</p></div></div>
    <form class="search-card" style="margin-top:0" autocomplete="off">
      <div class="trip-switch">${seg("ow", [["0", t("Туда-обратно")], ["1", t("В одну сторону")]], s.oneway ? "1" : "0")}
        <select class="input" name="adults">${[1, 2, 3, 4].map((n) => `<option value="${n}" ${n === s.adults ? "selected" : ""}>${npl(n, "passenger")}</option>`).join("")}</select>
        <select class="input" name="radius">${[200, 300, 400, 550, 700].map((r) => `<option value="${r}" ${r === s.radius ? "selected" : ""}>${t("аэропорты в {r} км", { r })}</option>`).join("")}</select></div>
      <div class="fields planf">
        <div class="field" data-slot="dest"><span class="lbl">${t("Куда хочу попасть")}</span></div>
        <div class="field"><span class="lbl">${t("Вылет")}</span><input type="date" name="depart" data-range="plan" value="${s.depart}"></div>
        <div class="field ret"><span class="lbl">${t("Обратно")}</span><input type="date" name="ret" data-range="plan" value="${s.ret}"></div>
        <div class="go"><button class="btn primary big" data-busy=" ${t("Строю…")}">${icon("search")} ${t("Построить")}</button></div>
      </div>
    </form>
    <div id="ppending"></div>
    <div id="psaved"></div>
    <div id="pres"></div></div>`;
  const f = $(".search-card");
  const dest = destPicker($('[data-slot="dest"]', f), s.dest, () => {});
  const sync = () => { $(".ret", f).style.display = readSeg(f, "ow") === "1" ? "none" : ""; };
  f.addEventListener("click", (e) => {
    const b = e.target.closest('[data-seg="ow"] button');
    if (b) { $$("button", b.parentElement).forEach((x) => x.classList.toggle("on", x === b)); sync(); }
  });
  sync();
  const res = $("#pres");
  let last = null;
  let lastBody = null;
  let saved = null;  // the saved route currently shown, if any

  const ago = (h) => (h < 1 ? t("только что") : h < 24 ? t("{n} ч назад", { n: Math.round(h) }) : t("{n} дн. назад", { n: Math.round(h / 24) }));

  async function loadSaved() {
    const list = await api("/api/plans/saved").catch(() => []);
    const box = $("#psaved");
    if (!list.length) { box.innerHTML = ""; return; }
    box.innerHTML = `<div class="saved-head">${t("Сохранённые маршруты")}</div><div class="saved-list">${list.map((x) => `
      <div class="saved-card${saved?.id === x.id ? " on" : ""}" data-sid="${x.id}">
        <div class="t">${x.flag || "📍"} ${esc(x.name)}</div>
        <div class="s">${esc(fmtDay(x.depart))}${x.return_date ? ` – ${esc(fmtDay(x.return_date))}` : ""}${x.chosen ? ` · ${esc(x.chosen.price_text || "")}` : x.best_price_text ? ` · ${esc(x.best_price_text)}` : ""}</div>
        ${x.chosen ? `<div class="s">⭐ ${t("через {a}", { a: esc(x.chosen.airport) })}${x.chosen.price_change ? ` <b class="chg ${x.chosen.price_change < 0 ? "down" : "up"}">${x.chosen.price_change < 0 ? "↓" : "↑"}${Math.abs(x.chosen.price_change)}</b>` : ""}</div>` : ""}
        <div class="s ${x.past ? "bad" : x.stale ? "warn" : ""}">${x.past ? t("дата уже прошла") : `${x.stale ? "⚠ " : ""}${t("обновлено")} ${ago(x.age_hours)}`}</div>
        <button type="button" class="x" data-del="${x.id}" aria-label="${t("Удалить")}">×</button>
      </div>`).join("")}</div>`;
  }
  $("#psaved").onclick = async (e) => {
    const del = e.target.closest("[data-del]");
    if (del) {
      e.stopPropagation();
      if (!confirm(t("Удалить сохранённый маршрут?"))) return;
      await api(`/api/plans/saved/${del.dataset.del}`, { method: "DELETE" });
      if (saved?.id === +del.dataset.del) saved = null;
      loadSaved();
      return;
    }
    const c = e.target.closest("[data-sid]");
    if (!c) return;
    try {
      showSaved(await api(`/api/plans/saved/${c.dataset.sid}`));
    } catch (err) { toast(err.message, true); }
  };
  function showSaved(x) {
    saved = x;
    last = { r: x.result, st: { ...s, ...x.ui, sort: s.sort } };
    lastBody = null;
    renderPlan();
    loadSaved();
    window.scrollTo({ top: $("#pres").offsetTop - 80, behavior: "smooth" });
  }
  loadSaved();
  wirePending($("#ppending"), loadSaved);

  async function run() {
    const target = dest.value;
    if (!target) { res.innerHTML = empty("🗺", t("Куда едем?"), t("Выбери город или начни вводить адрес, например «Zielona Góra» или «Trondheim»."), ""); return; }
    const oneway = readSeg(f, "ow") === "1";
    const st = { ...s, dest: target, depart: f.depart.value, ret: f.ret.value, oneway, radius: +f.radius.value, adults: +f.adults.value };
    store.set(PLAN_KEY, st);
    res.innerHTML = `<div class="toolbar"><h2>${t("Ищу рейсы и поезда…")}</h2></div>${skeletons(3)}`;
    try {
      const body = {
        origin: PROFILE?.home || "YWG", city: target.city || null, place: target.city ? null : { name: target.name, lat: target.lat, lon: target.lon },
        depart: st.depart, return_date: oneway ? null : st.ret, radius_km: st.radius, adults: st.adults, currency: myCurrency() };
      const r = await busy($("button.big", f), () => api("/api/plan", { method: "POST", body }));
      last = { r, st };
      lastBody = body;
      saved = null;
      loadSaved();
      renderPlan();
    } catch (e) { res.innerHTML = `<div class="alert">⚠️ ${esc(e.message)}</div>`; }
  }

  function legChips(g) {
    if (!g.legs.length) return `<span class="hint" style="margin:0">${g.estimated ? t("расписание не найдено, оценка по расстоянию") : ""}</span>`;
    const note = g.typical ? `<span class="hint" style="margin:0 0 0 6px" title="${t("Расписание на эту дату ещё не опубликовано; взят тот же день недели в ближайшие дни.")}">ⓘ ${t("по расписанию похожего дня")}</span>` : "";
    return g.legs.map((l) => `<span class="leg-chip" title="${esc(l.from)} → ${esc(l.to)}">${l.icon} ${esc(l.name || l.mode.toLowerCase())}</span>`).join('<span class="arrow">›</span>') + note;
  }

  function optionHtml(o, i, st) {
    const fl = o.flight, g = o.ground;
    const mine = saved?.chosen?.airport === o.airport;
    const badges = [mine ? `<span class="badge mine">⭐ ${t("Мой вариант")}</span>` : "", o.best ? `<span class="badge best">${t("Лучший выбор")}</span>` : "", o.cheapest ? `<span class="badge">💰 ${t("Дешевле всего")}</span>` : "",
      o.fastest ? `<span class="badge">⚡ ${t("Быстрее всего")}</span>` : "", o.fewest ? `<span class="badge">🔁 ${t("Меньше пересадок")}</span>` : ""].join("");
    const via = fl.layovers.length ? `${t("через")} ${fl.layovers.map((l) => l.airport).join(", ")}` : t("прямой");
    const first = fl.segments[0], lastSeg = fl.segments[fl.segments.length - 1];
    return `<article class="route-card${o.best ? " best" : ""}${mine ? " mine" : ""}" style="animation-delay:${i * 50}ms">
      <div class="rc-head">
        <div class="rc-title">${o.flag} ${o.own ? t("Прямо в {a}", { a: esc(o.airport_name) }) : t("Через {a}", { a: esc(o.airport_name) })} <span class="code">${o.airport}</span>
          ${o.own ? "" : `<span class="hint" style="margin:0">· ${t("{km} км до цели", { km: o.km })}</span>`}</div>
        <div class="rc-badges">${badges}</div>
      </div>
      <div class="rc-totals">
        <div><div class="v">${esc(o.price_text)}</div><div class="k">${st.oneway ? t("итого в одну сторону") : t("итого туда-обратно")}</div></div>
        <div><div class="v">${esc(o.door_text)}</div><div class="k">${t("в пути до двери")}</div></div>
        <div><div class="v">${o.changes}</div><div class="k">${pl(o.changes, "stop")}</div></div>
        <div><div class="v">${esc(o.arrive_local)}</div><div class="k">${t("на месте")}${o.arrive_date ? `, ${esc(fmtDay(o.arrive_date))}` : ""}</div></div>
      </div>
      <div class="rc-line">
        <div class="rc-step"><div class="ic">✈️</div><div><b>${esc(first.from)} ${first.dep_time} → ${esc(lastSeg.to)} ${lastSeg.arr_time}${lastSeg.next_day ? '<sup class="nd">+1</sup>' : ""}</b>
          <div class="s">${esc(fl.airlines.join(" + "))} · ${esc(via)} · ${esc(fl.duration_text)} · ${esc(fl.price_text)}${fl.ok ? "" : ` · ⚠️ ${t("не под правила")}`}</div></div></div>
        <div class="rc-step"><div class="ic">${g.legs[0]?.icon || "🚌"}</div><div><b>${g.legs.length ? `${esc(g.depart)} → ${esc(g.arrive)}` : t("Наземный переезд")}</b> <span class="s">· ${esc(g.text)}${g.transfers ? ` · ${npl(g.transfers, "stop")}` : ""} · ${esc(o.ground_cost_text)}</span>
          <div class="legs-row">${legChips(g)}</div></div></div>
        <div class="rc-step"><div class="ic">📍</div><div><b>${esc(last.r.city)}</b> <span class="s">· ${esc(o.arrive_local)}</span></div></div>
      </div>
      ${o.alternatives.length > 1 ? `<div class="rc-alts"><span class="hint" style="margin:0">${t("Другие пересадки:")}</span>${o.alternatives.slice(1).map((a) => `<span class="alt${a.ok ? "" : " bad"}">${a.via.length ? t("через {h}", { h: a.via.join(", ") }) : t("прямой")} · ${esc(a.price_text)} · ${esc(a.duration_text)}</span>`).join("")}</div>` : ""}
      <div class="itin-actions">
        <button class="btn dark sm" data-opt="${i}">${t("Все рейсы и пересадки")}</button>
        ${mine ? "" : `<button class="btn sm" data-save-opt="${o.airport}">☆ ${t("Сохранить этот вариант")}</button>`}
        <a class="btn sm" href="${esc(o.maps_url)}" target="_blank" rel="noopener">${t("Наземная часть в Google Maps")} ${icon("ext")}</a>
        ${last.r.google_url ? `<a class="btn sm ghost" href="${esc(last.r.google_url)}" target="_blank" rel="noopener">Google Flights ${icon("ext")}</a>` : ""}
      </div>
    </article>`;
  }

  function renderPlan() {
    const { r, st } = last;
    if (!r.options.length) {
      res.innerHTML = empty("🗺", t("Рейсов не нашлось"), t("Попробуй другие даты или увеличь радиус поиска аэропортов."));
      return;
    }
    const sorters = { score: (o) => o.score, price: (o) => o.price, door_minutes: (o) => o.door_minutes, changes: (o) => o.changes * 1e6 + o.score };
    const opts = [...r.options].sort((a, b) => sorters[st.sort](a) - sorters[st.sort](b));
    const ci = saved?.chosen ? opts.findIndex((o) => o.airport === saved.chosen.airport) : -1;
    if (ci > 0) opts.unshift(...opts.splice(ci, 1));
    const banner = saved ? `<div class="saved-banner${saved.stale || saved.past ? " warn" : ""}">
        <div>⭐ <b>${esc(saved.name)}</b> · ${t("данные от {t}", { t: ago(saved.age_hours) })}${saved.past ? ` · ${t("дата уже прошла")}` : saved.stale ? ` · ${t("цены могли измениться")}` : ""}
          ${saved.chosen?.missing ? `<div class="hint" style="margin:4px 0 0;color:var(--bad)">⚠ ${t("Сохранённый вариант больше не найден: рейсы могли распродать или изменить. Ниже то, что есть сейчас.")}</div>` : ""}
          ${saved.chosen?.price_change ? `<div class="hint" style="margin:4px 0 0">${t("Цена твоего варианта с прошлого раза:")} <b class="${saved.chosen.price_change < 0 ? "chg down" : "chg up"}">${saved.chosen.price_change < 0 ? "↓" : "↑"} ${Math.abs(saved.chosen.price_change)}</b></div>` : ""}</div>
        <button class="btn sm ${saved.stale ? "primary" : ""}" id="prefresh" data-busy=" ${t("Обновляю…")}">${icon("play")} ${t("Обновить")}</button></div>` : "";
    res.innerHTML = `${banner}<div class="toolbar"><h2>${r.flag} ${esc(r.city)}<span class="sub">${npl(r.options.length, "option")}</span></h2>
        <div class="right">${seg("psort", [["score", t("Оптимально")], ["price", t("Дешевле")], ["door_minutes", t("Быстрее")], ["changes", t("Меньше пересадок")]], st.sort)}
        ${lastBody ? `<button class="btn dark sm" id="psave">☆ ${t("Сохранить маршрут")}</button>` : ""}</div></div>
      ${insightHtml(r.insight)}
      ${opts.map((o) => optionHtml(o, r.options.indexOf(o), st)).join("")}
      <p class="hint">${t("«Оптимально»: цена плюс {h} за каждый час в пути и {c} за каждую пересадку. Наземные цены примерные, время по реальному расписанию Transitous.", { h: r.weights.hour, c: r.weights.change })}
        ${r.no_flights?.length ? " " + t("Без рейсов на эти даты: {a}.", { a: r.no_flights.map((x) => x.airport).join(", ") }) : ""}</p>`;
    const saveRoute = async (chosenAirport) => {
      const d = last.st.dest;
      const opt = chosenAirport ? r.options.find((o) => o.airport === chosenAirport) : null;
      const base = `${d?.city ? names.get(d.city)?.name || d.city : d?.name || r.city}${opt && !opt.own ? ` ${t("через {a}", { a: opt.airport })}` : ""}`;
      const name = await askName(`⭐ ${opt ? t("Сохранить этот вариант") : t("Сохранить маршрут")}`,
        `${base} · ${fmtDay(last.st.depart)}${last.st.oneway ? "" : ` – ${fmtDay(last.st.ret)}`}`,
        t("Маршрут откроется мгновенно из сохранённого. Кнопка «Обновить» перепроверит цены и расписания."));
      if (!name) return;
      try {
        const x = await api("/api/plans/saved", { method: "POST", body: { name, request: lastBody || saved?.request, ui: last.st, chosen_airport: chosenAirport || null } });
        toast(t("Маршрут сохранён"));
        showSaved(x);
      } catch (err) { toast(err.message, true); }
    };
    $("#psave")?.addEventListener("click", () => saveRoute(null));
    $("#prefresh")?.addEventListener("click", (e) => busy(e.currentTarget, async () => {
      try {
        const x = await api(`/api/plans/saved/${saved.id}/refresh`, { method: "POST" });
        toast(t("Маршрут обновлён"));
        showSaved(x);
      } catch (err) { toast(err.message, true); }
    }));
    $('[data-seg="psort"]').onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      st.sort = b.dataset.v;
      store.set(PLAN_KEY, st);
      renderPlan();
    };
    res.onclick = (e) => {
      const sv = e.target.closest("[data-save-opt]");
      if (sv) { saveRoute(sv.dataset.saveOpt); return; }
      const b = e.target.closest("[data-opt]");
      if (!b) return;
      const o = r.options[+b.dataset.opt];
      const dr = openDrawer(`${o.flag} ${o.airport_name}`, `${PROFILE?.home || "YWG"} → ${o.airport} · ${fmtDay(st.depart)}${st.oneway ? "" : ` → ${fmtDay(st.ret)}`}`);
      dr.body.innerHTML = flightsHtml({ itineraries: o.flights, insight: r.insight, google_url: r.google_url });
      wireDrawer(dr, { adults: st.adults });
    };
  }
  f.addEventListener("submit", (e) => { e.preventDefault(); run(); });
  if (s.dest) run();
  else res.innerHTML = empty("🗺", t("Например: Zielona Góra, Bratislava, Trondheim"), t("Приложение сравнит прилёт прямо туда и в крупные аэропорты рядом с поездом или автобусом, и покажет, что лучше по цене, времени и пересадкам."));
}

// ---------- package tours ----------
const TOURS_KEY = "f4c.tours.v1";
const SUN = ["CUN", "PVR", "SJD", "PUJ", "VRA", "MBJ"];

function defaultTour() {
  return { origin: PROFILE?.home || "YWG", destinations: [...SUN], depart_from: addDays(14), depart_to: addDays(120), nights: 7, nights_flex: 1,
    adults: 2, stars: [3, 4, 5], all_inclusive: true, max_price_pp: null, max_stops: 1, currency: myCurrency() };
}

function tourForm(tp, { submit = false } = {}) {
  if (!tp.stars) tp = { ...tp, stars: tp.min_stars ? [3, 4, 5].filter((n) => n >= tp.min_stars) : [] };
  const el = document.createElement("div");
  el.innerHTML = `
    <div class="trip-switch">
      <select class="input" data-k="adults">${[1, 2, 3, 4, 5, 6].map((n) => `<option value="${n}" ${n === tp.adults ? "selected" : ""}>${npl(n, "adult")}</option>`).join("")}</select>
      <div class="pills stars-pick" title="${t("Ничего не выбрано — любые звёзды")}">${[3, 4, 5].map((n) => `<button type="button" class="tog${(tp.stars || []).includes(n) ? " on" : ""}" data-star="${n}">${n}★</button>`).join("")}</div>
      <label class="switch-row" style="font-size:14px"><span class="switch"><input type="checkbox" data-k="ai" ${tp.all_inclusive ? "checked" : ""}><span></span></span>All-inclusive</label>
      <select class="input" data-k="currency">${CURRENCIES.map((c) => `<option value="${c}" ${c === tp.currency ? "selected" : ""}>${c.toUpperCase()}</option>`).join("")}</select>
    </div>
    <div class="fields ${submit ? "tourf" : "tourf-nosubmit"}">
      <div class="field" data-slot="dests"><span class="lbl">${t("Куда (курорты)")}</span></div>
      <div class="field"><span class="lbl">${t("Вылет между")}</span>
        <div class="duo"><input type="date" data-k="from" data-range="tour" value="${tp.depart_from}"><span>—</span><input type="date" data-k="to" data-range="tour" value="${tp.depart_to}"></div></div>
      <div class="field"><span class="lbl">${t("Ночей")}</span>
        <div class="duo"><input type="number" min="2" max="21" data-k="nights" value="${tp.nights}"><span>±</span><input type="number" min="0" max="3" data-k="flex" value="${tp.nights_flex}"></div></div>
      ${submit ? `<div class="go"><button type="submit" class="btn primary big" data-busy=" ${t("Ищу…")}">${icon("search")} ${t("Найти туры")}</button></div>` : ""}
    </div>
    <div class="grid-2" style="margin-top:14px">
      <div class="opt"><span class="lbl">${t("Бюджет на человека, до")}</span><input class="input" type="number" min="1" data-k="budget" placeholder="${t("без лимита")}" value="${tp.max_price_pp ?? ""}"></div>
      <div class="opt"><span class="lbl">${t("Пересадки")}</span>${seg("tstops", [["", t("Любые")], ["0", t("Прямые")], ["1", "≤ 1"], ["2", "≤ 2"]], tp.max_stops ?? "")}</div>
      <div class="opt"><span class="lbl">${t("Откуда")}</span><input class="input" data-k="origin" maxlength="3" value="${esc(tp.origin)}"></div>
    </div>`;
  const dests = chipInput({ values: tp.destinations, label: placeLabel, search: placeSearch, placeholder: t("Курорт или город") });
  $('[data-slot="dests"]', el).append(dests.el);
  resolveNames(tp.destinations).then(dests.redraw);
  el.addEventListener("click", (e) => {
    const b = e.target.closest("[data-seg] button");
    if (b) $$("button", b.parentElement).forEach((x) => x.classList.toggle("on", x === b));
    const st = e.target.closest("[data-star]");
    if (st) st.classList.toggle("on");
  });
  const v = (k) => $(`[data-k="${k}"]`, el);
  const read = () => {
    const stops = readSeg(el, "tstops");
    return {
      origin: v("origin").value.trim() || "YWG", destinations: dests.values, depart_from: v("from").value, depart_to: v("to").value,
      nights: +v("nights").value, nights_flex: +v("flex").value, adults: +v("adults").value,
      stars: $$(".stars-pick .on", el).map((b) => +b.dataset.star),
      all_inclusive: v("ai").checked, max_price_pp: v("budget").value ? +v("budget").value : null,
      max_stops: stops === null ? null : +stops, currency: v("currency").value,
    };
  };
  return { el, read };
}

function tourCard(p, { i = 0 } = {}) {
  const ck = cardOffers.push(p) - 1;
  const stars = p.hotel_stars ? "★".repeat(p.hotel_stars) : "";
  const chg = p.change_pct != null && Math.abs(p.change_pct) >= 1
    ? `<div class="chg ${p.change_pct < 0 ? "down" : "up"}">${p.change_pct < 0 ? "↓" : "↑"} ${Math.abs(Math.round(p.change_pct))}% ${t("с вчера")}</div>` : "";
  return `
  <article class="card tour${p.new_low ? " hot" : ""}" style="animation-delay:${Math.min(i, 12) * 40}ms">
    <div class="tour-img"${p.hotel_thumb ? ` style="background-image:url('${esc(p.hotel_thumb)}')"` : ""}>
      ${p.hotel_thumb ? "" : `<span class="tour-flag">${p.flag}</span>`}
      <div class="tour-badges">${p.new_low ? `<span class="tag hot">🔥 ${t("новый минимум")}</span>` : ""}${(p.hotel_amenities || []).some((a) => /all.inclusive/i.test(a)) ? '<span class="tag">All-inclusive</span>' : ""}</div>
    </div>
    <div class="card-top">
      <div class="dest"><div class="city">${p.flag} ${esc(p.city)}</div><div class="country">${esc(p.country)} · ${esc(p.destination)}</div></div>
      <div class="price"><div class="v">${esc(p.per_person_text)}</div>${chg || `<div class="s">${t("на человека")}</div>`}</div>
    </div>
    <div class="hotel-line"><a href="${esc(p.hotel_link)}" target="_blank" rel="noopener">🏨 ${esc(p.hotel_name)}</a> <span class="stars">${stars}</span>${p.hotel_rating ? ` <span class="rt">${p.hotel_rating} (${p.hotel_reviews})</span>` : ""}</div>
    <div class="route">
      <div class="leg"><div class="d">${esc(p.depart_text)}</div><div class="t">${esc(p.origin)}</div></div>
      <div class="line">${npl(p.nights, "night")}</div>
      <div class="leg r"><div class="d">${esc(p.return_text)}</div><div class="t">${t("обратно")}</div></div>
    </div>
    <div class="breakdown"><span>✈ ${esc(p.flight_pp_text)}</span><span>+</span><span>🏨 ${esc(p.hotel_pp_text)}</span><span class="sum">${t("на {n}: {total}", { n: p.adults, total: esc(p.total_all_text) })}</span></div>
    <div class="card-actions">
      <button class="btn dark sm" data-ck="${ck}">✓ ${t("Рейсы")}</button>
      <a class="btn primary sm" href="${esc(p.hotel_link)}" target="_blank" rel="noopener">${t("Отель")} ${icon("ext")}</a>
      <a class="btn sm" href="${esc(p.book_url)}" target="_blank" rel="noopener">${t("Перелёт")}</a>
    </div>
    ${(p.operator_links || []).length ? `<details class="ops"><summary>🔎 ${t("Искать этот тур у туроператоров")}</summary>
      <div class="ops-list">${p.operator_links.map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener"><b>${esc(l.name)}</b>
        <span>${l.note ? esc(l.note) : l.precise ? t("даты, ночи и направление") : t("даты и ночи, все направления")}</span>${icon("ext")}</a>`).join("")}</div>
      <p class="hint">${t("Ссылки открывают поиск на сайте с подставленными датами, числом ночей и взрослых. Цены у туроператоров часто ниже, чем перелёт и отель по отдельности.")}</p></details>` : ""}
  </article>`;
}

function pageTours() {
  const tp = { ...defaultTour(), ...store.get(TOURS_KEY, {}) };
  if (tp.depart_from < isoDay(new Date())) Object.assign(tp, { depart_from: addDays(14), depart_to: addDays(120) });
  app.innerHTML = `
    <section class="hero tours-hero"><div class="wrap">
      <h1>${t("Горящие туры")} <em>${t("из {city}", { city: esc(homeName()) })}</em></h1>
      <p>${t("Перелёт и отель на те же даты, цена на человека. Каждое утро в Telegram, если подписаться.")}</p>
    </div></section>
    <div class="wrap"><form class="search-card" autocomplete="off"></form><div id="tres"></div></div>`;
  const form = tourForm(tp, { submit: true });
  $(".search-card").append(form.el);
  const res = $("#tres");

  async function run() {
    const body = form.read();
    store.set(TOURS_KEY, body);
    if (!body.destinations.length) { res.innerHTML = empty("🏝", t("Куда летим?"), t("Добавь хотя бы один курорт.")); return; }
    res.innerHTML = `<div class="toolbar"><h2>${t("Собираю туры…")}</h2></div>${skeletons(6)}`;
    try {
      const r = await busy($('button[type="submit"]'), () => api("/api/tours", { method: "POST", body }));
      render(r, body);
    } catch (e) { res.innerHTML = `<div class="alert">⚠️ ${esc(e.message)}</div>`; }
  }

  function render(r, body) {
    const ops = `<div class="operators"><span>${t("Сравни с готовыми пакетами:")}</span>${r.operators.map((o) => `<a href="${esc(o.url)}" target="_blank" rel="noopener">${esc(o.name)} ${icon("ext")}</a>`).join("")}</div>`;
    res.innerHTML = `
      <div class="toolbar"><h2>${t("Туры")}<span class="sub">${r.packages.length}</span></h2>
        <div class="right"><button class="btn dark sm" id="tsave">${icon("bell")} ${t("Следить за турами")}</button></div></div>
      ${r.packages.length ? `<div class="cards">${r.packages.map((p, i) => tourCard(p, { i })).join("")}</div>`
        : empty("🏝", t("Туров не нашлось"), t("Расширь даты, добавь курорты или подними бюджет."))}
      ${ops}
      <p class="hint" style="margin-top:10px">${t("Цена тура: перелёт из кэша цен плюс самый дешёвый подходящий отель в Google Hotels. Готовые пакеты у туроператоров иногда дешевле, сравни перед покупкой.")}</p>`;
    $("#tsave").onclick = () => saveWatch({ kind: "tours", tour: body },
      `🏝 ${body.destinations.slice(0, 3).map((c) => names.get(c)?.name || c).join(", ")} · ${npl(body.nights, "night")}`);
  }
  $(".search-card").addEventListener("submit", (e) => { e.preventDefault(); run(); });
  run();
}

// ---------- places to stay ----------
const STAYS_KEY = "f4c.stays.v1";

function stayCard(x, i) {
  return `<article class="stay" style="animation-delay:${Math.min(i, 12) * 40}ms">
    <div class="stay-main">
      ${x.thumbnail ? `<img src="${esc(x.thumbnail)}" alt="" loading="lazy">` : '<span class="ph">🛏</span>'}
      <div class="stay-info"><div class="n">${esc(x.name)}</div>
        <div class="m">${x.rating ? `★ ${x.rating} (${x.reviews})` : ""}${x.stars ? ` · ${x.stars}★` : ""}${x.amenities.length ? ` · ${x.amenities.slice(0, 3).map(esc).join(" · ")}` : ""}</div>
        <div class="m"><span class="src">${esc(x.source)}</span> ${t("самая низкая цена в Google")}</div></div>
      <div class="p">${esc(x.total_text)}<small>${t("{p} за ночь", { p: esc(x.nightly_text) })}</small></div>
    </div>
    <div class="stay-actions">
      ${x.token ? `<button class="btn sm" data-prices="${i}" data-busy=" ${t("Узнаю…")}">${t("Цены на сайтах")}</button>` : ""}
      ${x.link ? `<a class="btn sm ghost" href="${esc(x.link)}" target="_blank" rel="noopener">${esc(x.source)} ${icon("ext")}</a>` : ""}
      <a class="btn sm ghost" href="${esc(x.booking_url)}" target="_blank" rel="noopener">Booking.com ${icon("ext")}</a>
      <button class="btn sm" data-fav="${i}">☆ ${t("В избранное")}</button>
    </div>
    <div class="site-prices" hidden></div>
  </article>`;
}

function sitePricesHtml(list, i) {
  if (!list.length) return `<p class="hint">${t("Google не показал цены сайтов для этого жилья.")}</p>`;
  return list.map((p, j) => `<div class="site-price">
      <a href="${esc(p.link)}" target="_blank" rel="noopener"><b>${esc(p.source)}</b>${p.official ? ` <span class="tag good">${t("сайт отеля")}</span>` : ""}</a>
      <span class="m">${t("{p} за ночь", { p: esc(p.nightly_text) })}</span>
      <span class="v">${esc(p.total_text)}</span>
      <button class="btn ghost sm" data-favsite="${i}:${j}" title="${t("В избранное")}">☆</button>
    </div>`).join("");
}

function savedStaysHtml(list) {
  if (!list.length) return `<p class="hint">${t("Пока пусто. Нажми ☆ у жилья или добавь объявление с Airbnb.")}</p>`;
  return `<div class="saved-list">${list.map((x) => `
    <div class="saved-card" data-open="${esc(x.url)}">
      <div class="t">${x.source === "Airbnb" ? "🏠" : "🛏"} ${esc(x.name)}</div>
      <div class="s">${esc(x.city)} · ${esc(fmtDay(x.check_in))} – ${esc(fmtDay(x.check_out))} · ${npl(x.nights, "night")}</div>
      <div class="s"><span class="src">${esc(x.source)}</span>${x.total_text ? ` · <b>${esc(x.total_text)}</b>` : ""}</div>
      <button type="button" class="x" data-del="${x.id}" aria-label="${t("Удалить")}">×</button>
    </div>`).join("")}</div>`;
}

function pageStays() {
  const s = { city: "", check_in: addDays(30), check_out: addDays(33), adults: 2, rentals: false, currency: myCurrency(), ...store.get(STAYS_KEY, {}) };
  if (s.check_in < isoDay(new Date())) Object.assign(s, { check_in: addDays(30), check_out: addDays(33) });
  app.innerHTML = `<div class="wrap">
    <div class="page-head"><div><h1>${t("Жильё")}</h1><p>${t("Отели, квартиры и дома на твои даты: цены из Google с подписью, на каком сайте, и тот же поиск на Airbnb, Booking.com, Expedia и Vrbo.")}</p></div></div>
    <form class="search-card" style="margin-top:0" autocomplete="off">
      <div class="trip-switch">${seg("kind", [["0", t("Отели")], ["1", t("Квартиры и дома")]], s.rentals ? "1" : "0")}
        <select class="input" name="adults">${[1, 2, 3, 4, 5, 6, 7, 8].map((n) => `<option value="${n}" ${n === s.adults ? "selected" : ""}>${npl(n, "adult")}</option>`).join("")}</select>
        <select class="input" name="currency">${CURRENCIES.map((c) => `<option value="${c}"${c === s.currency ? " selected" : ""}>${c.toUpperCase()}</option>`).join("")}</select></div>
      <div class="fields planf">
        <div class="field"><span class="lbl">${t("Город")}</span><input name="city" maxlength="80" placeholder="${t("Например, Лиссабон")}" value="${esc(s.city)}"></div>
        <div class="field"><span class="lbl">${t("Заезд")}</span><input type="date" name="check_in" data-range="stay" value="${s.check_in}"></div>
        <div class="field"><span class="lbl">${t("Выезд")}</span><input type="date" name="check_out" data-range="stay" value="${s.check_out}"></div>
        <div class="go"><button class="btn primary big" data-busy=" ${t("Ищу…")}">${icon("search")} ${t("Найти")}</button></div>
      </div>
    </form>
    <div class="saved-head stays-head"><span>${t("Избранное жильё")}</span><button type="button" class="btn sm" id="addbnb">🏠 ${t("Добавить с Airbnb")}</button></div>
    <div id="bnbform"></div>
    <div id="ssaved"></div>
    <div id="sres"></div></div>`;
  const f = $(".search-card");
  const res = $("#sres");
  let last = null;  // { q, r }
  f.addEventListener("click", (e) => {
    const b = e.target.closest('[data-seg="kind"] button');
    if (b) $$("button", b.parentElement).forEach((x) => x.classList.toggle("on", x === b));
  });
  const read = () => ({ city: f.city.value.trim(), check_in: f.check_in.value, check_out: f.check_out.value, adults: +f.adults.value,
    rentals: readSeg(f, "kind") === "1", currency: f.currency.value });

  async function loadSaved() {
    const list = await api("/api/stays/saved").catch(() => []);
    $("#ssaved").innerHTML = savedStaysHtml(list);
  }
  $("#ssaved").onclick = async (e) => {
    const del = e.target.closest("[data-del]");
    if (del) {
      if (!confirm(t("Удалить из избранного?"))) return;
      try { await api(`/api/stays/saved/${del.dataset.del}`, { method: "DELETE" }); loadSaved(); } catch (err) { toast(err.message, true); }
      return;
    }
    const c = e.target.closest("[data-open]");
    if (c && c.dataset.open) window.open(c.dataset.open, "_blank", "noopener");
  };

  async function save(body) {
    try {
      await api("/api/stays/saved", { method: "POST", body });
      toast(t("Добавлено в избранное"));
      loadSaved();
    } catch (err) { toast(err.message, true); }
  }

  // Airbnb has no API, so its listings are added by hand: the link plus the price the site shows.
  $("#addbnb").onclick = () => {
    const box = $("#bnbform");
    if (box.innerHTML) { box.innerHTML = ""; return; }
    const q = read();
    box.innerHTML = `<form class="bnb-form">
      <p class="hint">${t("Открой объявление на Airbnb, скопируй ссылку и итоговую цену за всё время.")}</p>
      <div class="bnb-grid">
        <input class="input" name="url" type="url" required maxlength="1000" placeholder="https://www.airbnb.com/rooms/…">
        <input class="input" name="name" required maxlength="120" placeholder="${t("Название")}">
        <input class="input" name="total" type="number" min="1" step="any" placeholder="${t("Цена за всё, {c}", { c: q.currency.toUpperCase() })}">
        <input class="input" name="city" maxlength="80" placeholder="${t("Город")}" value="${esc(q.city)}">
        <input class="input" type="date" name="check_in" value="${q.check_in}">
        <input class="input" type="date" name="check_out" value="${q.check_out}">
      </div>
      <div style="display:flex;gap:8px;margin-top:10px"><button class="btn primary sm">☆ ${t("Сохранить")}</button>
        <a class="btn sm ghost" href="${esc(stayLinks(q)[0]?.url || "https://www.airbnb.com/")}" target="_blank" rel="noopener">${t("Открыть Airbnb")} ${icon("ext")}</a></div>
    </form>`;
    $("form", box).onsubmit = async (e) => {
      e.preventDefault();
      const b = e.target;
      await save({ ...q, name: b.name.value.trim(), url: b.url.value.trim(), city: b.city.value.trim() || q.city,
        check_in: b.check_in.value, check_out: b.check_out.value, total: b.total.value ? +b.total.value : null, source: "Airbnb" });
      box.innerHTML = "";
    };
  };

  function stayLinks(q) {
    if (last && last.q.city === q.city && last.q.check_in === q.check_in && last.q.check_out === q.check_out) return last.r.links;
    if (!q.city) return [];
    const p = new URLSearchParams({ checkin: q.check_in, checkout: q.check_out, adults: q.adults });
    return [{ name: "Airbnb", url: `https://www.airbnb.com/s/${encodeURIComponent(q.city)}/homes?${p}` }];
  }

  function render() {
    const { q, r } = last;
    const links = `<div class="operators stay-links"><span>${t("Тот же поиск на:")}</span>${r.links.map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener"${l.name === "Airbnb" ? ' class="bnb"' : ""}>${esc(l.name)} ${icon("ext")}</a>`).join("")}</div>`;
    res.innerHTML = `
      <div class="toolbar"><h2>${t("Жильё в {city}", { city: esc(r.city) })}<span class="sub">${npl(r.nights, "night")} · ${r.stays.length}</span></h2></div>
      ${links}
      ${r.stays.length ? `<div class="stays">${r.stays.map(stayCard).join("")}</div>`
        : empty("🛏", t("Ничего не нашлось"), t("Проверь название города или попробуй другие даты."))}
      <p class="hint" style="margin-top:10px">${t("Цена за всё проживание. «Цены на сайтах» — ещё один запрос к Google, он входит в дневной лимит. У Airbnb нет открытого API, поэтому его цен здесь нет: открой ссылку выше.")}</p>`;
  }

  res.addEventListener("click", async (e) => {
    if (!last) return;
    const { q, r } = last;
    const fav = e.target.closest("[data-fav]");
    if (fav) {
      const x = r.stays[+fav.dataset.fav];
      return save({ ...q, city: r.city, name: x.name, url: x.link || x.booking_url, source: x.link ? x.source : "Booking.com",
        total: x.total, thumbnail: x.thumbnail, rating: x.rating });
    }
    const fs = e.target.closest("[data-favsite]");
    if (fs) {
      const [i, j] = fs.dataset.favsite.split(":").map(Number);
      const x = r.stays[i], p = x.site_prices[j];
      return save({ ...q, city: r.city, name: x.name, url: p.link, source: p.source, total: p.total, thumbnail: x.thumbnail, rating: x.rating });
    }
    const pb = e.target.closest("[data-prices]");
    if (pb) {
      const i = +pb.dataset.prices, x = r.stays[i];
      const box = $(".site-prices", pb.closest(".stay"));
      if (!box.hidden) { box.hidden = true; return; }
      try {
        if (!x.site_prices) x.site_prices = (await busy(pb, () => api("/api/stays/prices", { method: "POST", body: { ...q, token: x.token } }))).prices;
        box.innerHTML = sitePricesHtml(x.site_prices, i);
        box.hidden = false;
      } catch (err) { toast(err.message, true); }
    }
  });

  async function run() {
    const q = read();
    store.set(STAYS_KEY, q);
    if (!q.city) { res.innerHTML = empty("🛏", t("Где ночуем?"), t("Введи город, например «Lisbon» или «Trondheim».")); return; }
    res.innerHTML = `<div class="toolbar"><h2>${t("Ищу жильё…")}</h2></div>${skeletons(4)}`;
    try {
      const r = await busy($("button.big", f), () => api("/api/stays/search", { method: "POST", body: q }));
      last = { q, r };
      render();
    } catch (err) { res.innerHTML = `<div class="alert">⚠️ ${esc(err.message)}</div>`; }
  }
  f.addEventListener("submit", (e) => { e.preventDefault(); run(); });
  loadSaved();
  if (s.city) run();
}

// ---------- trips taken: questions and statistics ----------
let WORLD = null;
async function loadWorld() {
  if (!WORLD) WORLD = await (await fetch(`/static/world.json?v=${window.F4C_V || ""}`)).json();
  return WORLD;
}

function pendingHtml(list) {
  if (!list.length) return "";
  return `<div class="pending"><div class="pending-head">🧳 ${t("Как прошли поездки?")}</div>${list.map((p) => `
    <div class="pending-row" data-pid="${p.id}">
      <div><b>${p.flag || "📍"} ${esc(p.name)}</b><div class="hint" style="margin:0">${esc(fmtDay(p.depart))}${p.return_date ? ` – ${esc(fmtDay(p.return_date))}` : ""}${p.chosen ? ` · ⭐ ${t("через {a}", { a: esc(p.chosen.airport) })}` : ""}</div></div>
      <div class="pending-q">${t("Ездил?")}
        <button class="btn sm primary" data-went="1">${t("Да")}</button><button class="btn sm ghost" data-went="0">${t("Нет")}</button></div>
    </div>`).join("")}</div>`;
}

async function wirePending(box, onDone) {
  const list = await api("/api/trips/pending").catch(() => []);
  box.innerHTML = pendingHtml(list);
  box.onclick = async (e) => {
    const b = e.target.closest("[data-went]");
    if (!b) return;
    const p = list.find((x) => x.id === +b.closest("[data-pid]").dataset.pid);
    let airport = p.chosen?.airport || null;
    const opts = p.result?.options || [];
    if (b.dataset.went === "1" && !airport && opts.length > 1) {
      airport = await pickOption(opts);
      if (airport === undefined) return;
    }
    try {
      await api(`/api/plans/saved/${p.id}/outcome`, { method: "POST", body: { taken: b.dataset.went === "1", airport } });
      toast(b.dataset.went === "1" ? t("Записал в статистику") : t("Понял, не считаю"));
      wirePending(box, onDone);
      onDone?.();
    } catch (err) { toast(err.message, true); }
  };
}

function pickOption(opts) {
  return new Promise((resolve) => {
    const bg = document.createElement("div");
    bg.className = "modal-bg";
    bg.innerHTML = `<form class="modal"><h3>✈️ ${t("Каким вариантом ты поехал?")}</h3>
      <div class="pick-list">${opts.map((o, i) => `<label class="pick"><input type="radio" name="o" value="${o.airport}" ${i === 0 ? "checked" : ""}>
        <span><b>${o.flag} ${o.own ? t("Прямо в {a}", { a: esc(o.airport_name) }) : t("Через {a}", { a: esc(o.airport_name) })}</b>
        <small>${esc(o.price_text)} · ${esc(o.door_text)}</small></span></label>`).join("")}</div>
      <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:14px"><button type="button" class="btn ghost" data-x>${t("Отмена")}</button><button class="btn primary">${t("Сохранить")}</button></div></form>`;
    document.body.append(bg);
    bg.addEventListener("click", (e) => { if (e.target === bg || e.target.closest("[data-x]")) { bg.remove(); resolve(undefined); } });
    $("form", bg).addEventListener("submit", (e) => { e.preventDefault(); const v = $("input:checked", bg)?.value || null; bg.remove(); resolve(v); });
  });
}

const fmtKm = (n) => Math.round(n).toLocaleString(LOCALE[LANG]);

// Zoom and pan for an SVG map by moving its viewBox. view ({x, y, w}) is kept by the caller, so a redraw keeps the zoom.
// Plain wheel still scrolls the page; Ctrl/⌘ + wheel (and trackpad pinch, which sends it) zooms.
function mapZoom(svg, W, H, view, { maxZoom = 14, dotR = 3.2 } = {}) {
  let moved = false;
  const zoom = () => W / view.w;
  const apply = () => {
    view.w = Math.min(W, Math.max(W / maxZoom, view.w));
    const h = view.w * H / W;
    view.x = Math.min(W - view.w, Math.max(0, view.x));
    view.y = Math.min(H - h, Math.max(0, view.y));
    svg.setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${h}`);
    $$("circle", svg).forEach((c) => c.setAttribute("r", dotR / Math.sqrt(zoom())));
    svg.classList.toggle("zoomed", zoom() > 1.01);
  };
  const toMap = (cx, cy) => {
    const r = svg.getBoundingClientRect();
    return [view.x + (cx - r.left) / r.width * view.w, view.y + (cy - r.top) / r.height * (view.w * H / W)];
  };
  const zoomAt = (f, mx, my) => {
    const w = Math.min(W, Math.max(W / maxZoom, view.w / f));
    view.x = mx - (mx - view.x) * (w / view.w);
    view.y = my - (my - view.y) * (w / view.w);
    view.w = w;
    apply();
  };
  const zoomCenter = (f) => zoomAt(f, view.x + view.w / 2, view.y + view.w * H / W / 2);

  svg.addEventListener("wheel", (e) => {
    if (!e.ctrlKey && !e.metaKey) { hint(); return; }
    e.preventDefault();
    // A mouse notch is ~100 units, a trackpad pinch sends many small ones: step the first, follow the second.
    const f = Math.abs(e.deltaY) >= 40 ? (e.deltaY < 0 ? 1.4 : 1 / 1.4) : Math.exp(-e.deltaY * 0.01);
    zoomAt(f, ...toMap(e.clientX, e.clientY));
  }, { passive: false });
  svg.addEventListener("dblclick", (e) => { e.preventDefault(); zoomAt(2, ...toMap(e.clientX, e.clientY)); });

  // One pointer pans (when zoomed in), two pinch.
  const pts = new Map();
  let start = null;
  svg.addEventListener("pointerdown", (e) => {
    pts.set(e.pointerId, [e.clientX, e.clientY]);
    moved = false;
    start = { pts: new Map(pts), view: { ...view } };
  });
  svg.addEventListener("pointermove", (e) => {
    if (!pts.has(e.pointerId) || !start) return;
    pts.set(e.pointerId, [e.clientX, e.clientY]);
    const r = svg.getBoundingClientRect();
    const k = start.view.w / r.width;  // map units per screen pixel at gesture start
    if (pts.size === 1 && zoom() > 1.01) {
      const [sx, sy] = start.pts.get(e.pointerId) || [e.clientX, e.clientY];
      if (Math.hypot(e.clientX - sx, e.clientY - sy) > 4) {
        moved = true;
        svg.setPointerCapture?.(e.pointerId);
      }
      if (moved) { view.x = start.view.x - (e.clientX - sx) * k; view.y = start.view.y - (e.clientY - sy) * k; apply(); }
    } else if (pts.size === 2 && start.pts.size === 2) {
      moved = true;
      const [a0, b0] = [...start.pts.values()], [a1, b1] = [...pts.values()];
      const f = Math.hypot(a1[0] - b1[0], a1[1] - b1[1]) / Math.max(1, Math.hypot(a0[0] - b0[0], a0[1] - b0[1]));
      Object.assign(view, start.view);
      const mx = (a0[0] + b0[0]) / 2, my = (a0[1] + b0[1]) / 2;
      zoomAt(f, view.x + (mx - r.left) * k, view.y + (my - r.top) * k);
      // follow the fingers' midpoint too
      view.x -= ((a1[0] + b1[0]) / 2 - mx) * (view.w / r.width);
      view.y -= ((a1[1] + b1[1]) / 2 - my) * (view.w / r.width);
      apply();
    }
  });
  const end = (e) => {
    pts.delete(e.pointerId);
    start = pts.size ? { pts: new Map(pts), view: { ...view } } : null;
  };
  svg.addEventListener("pointerup", end);
  svg.addEventListener("pointercancel", end);

  let hintTimer;
  function hint() {
    const el = svg.parentElement.querySelector(".map-hint");
    if (!el) return;
    el.hidden = false;
    clearTimeout(hintTimer);
    hintTimer = setTimeout(() => { el.hidden = true; }, 1400);
  }
  apply();
  return { zoomIn: () => zoomCenter(1.6), zoomOut: () => zoomCenter(1 / 1.6),
    reset: () => { Object.assign(view, { x: 0, y: 0, w: W }); apply(); }, dragged: () => moved };
}

async function pageStats() {
  profileShell("stats").innerHTML = `<div><div class="page-head"><div><h1>${t("Мои путешествия")}</h1><p>${t("Поездки из сохранённых маршрутов, километры и страны на карте.")}</p></div></div>
    <div id="spending"></div><div id="sbody">${skeletons(2)}</div></div>`;
  const [world] = await Promise.all([loadWorld(), loadCountries()]);
  // One search for both: "C:IT" picks a country, "T:IEG" a city (codes overlap, e.g. a city and a country both "AT").
  const save = async (url, method, body) => {
    try { draw(await api(url, { method, body })); } catch (err) { toast(err.message, true); draw(); }
  };
  const placeFind = async (q) => {
    const [cs, ts] = await Promise.all([countrySearch(q), api(`/api/cities?q=${encodeURIComponent(q)}`).catch(() => [])]);
    return [...cs.slice(0, 4).map((c) => ({ ...c, code: `C:${c.code}` })),
      ...ts.map((c) => ({ code: `T:${c.code}`, html: `<span class="f">${flagOf(c.country_code)}</span><span><div class="n">${esc(c.name)}</div><div class="c">${t("город")} · ${esc(c.country)}</div></span><span class="code">${c.code}</span>` }))];
  };
  const unmarkCountry = (g) => {
    if (g.trips) { toast(t("Эта страна из твоих поездок")); return; }
    if (g.cities.length && !confirm(t("Убрать страну «{c}» и её города ({n})?", { c: g.name, n: g.cities.length }))) return;
    save(`/api/stats/countries/${g.code}`, "PUT", { visited: false });
  };
  let placesNow = [];
  const view = { x: 0, y: 0, w: world.w };
  const draw = async (st) => {
    st = st || await api("/api/stats");
    const kinds = st.countries;
    const total = Object.keys(world.countries).filter((c) => !c.startsWith("_")).length;
    const tiles = [
      ["🌍", st.visited_count, t("стран из {n}", { n: total })],
      ["🧳", st.trips, t("поездок")],
      ["✈️", fmtKm(st.flight_km), t("км в воздухе")],
      ["🚆", fmtKm(st.ground_km), t("км по земле")],
      ["🛫", st.flights, t("перелётов")],
      ["⏱", st.hours, t("часов в дороге")],
      ["🌐", st.around_earth, t("раз вокруг Земли")],
    ];
    const paths = Object.entries(world.countries).map(([code, c]) =>
      `<path d="${c.d}" data-c="${code}" class="cty ${kinds[code] || ""}${code.startsWith("_") ? " na" : ""}"><title>${esc(countries.get(code) || c.n)}</title></path>`).join("");
    const dots = (st.cities || []).filter((c) => c.xy).map((c) =>
      `<circle cx="${c.xy[0]}" cy="${c.xy[1]}" r="3.2" class="city-dot" data-city="${esc(c.name)}"></circle>`).join("");
    if (!$("#swhere")) {
      $("#sbody").innerHTML = `<div id="stop"></div>
        <div class="panel" id="swhere"><h2>${t("Где я уже был")}</h2>
          <p class="desc">${t("Найди страну или город. Город добавится вместе со своей страной.")}</p>
          <div data-slot="find"></div><div class="vgroups" id="vgroups"></div></div>
        <div id="strips"></div>`;
      const finder = chipInput({ values: [], label: esc, search: placeFind, asList: true, row: esc,
        placeholder: t("Страна или город, например Италия или Зелёна-Гура"),
        onAdd: (v) => {
          finder.values = [];
          const [kind, code] = v.split(":");
          if (kind === "C") save(`/api/stats/countries/${code}`, "PUT", { visited: true });
          else save(`/api/stats/cities/${code}`, "PUT");
        } });
      $('[data-slot="find"]').append(finder.el);
      $("#vgroups").onclick = (e) => {
        const c = e.target.closest("[data-rmcity]");
        if (c) return save(`/api/stats/cities/${c.dataset.rmcity}`, "DELETE");
        const g = e.target.closest("[data-rmcountry]");
        if (g) unmarkCountry(placesNow.find((x) => x.code === g.dataset.rmcountry));
      };
    }
    placesNow = st.places || [];
    $("#vgroups").innerHTML = placesNow.length ? placesNow.map((g) => `<div class="vgroup">
        <div class="vhead"><span class="pflag">${flagOf(g.code)}</span>
          <span class="pname"><b>${esc(g.name)}</b><small>${g.cities.length ? npl(g.cities.length, "city") : g.trips ? t("из поездок") : t("без городов")}</small></span>
          ${g.trips ? `<span class="badge">${t("из поездок")}</span>` : `<button type="button" class="btn sm ghost danger" data-rmcountry="${g.code}" title="${t("Убрать")}" aria-label="${t("Убрать")}">${icon("trash")}</button>`}</div>
        ${g.cities.length ? `<div class="vcities">${g.cities.map((c) => `<span class="chip">📍 ${esc(c.name)}<button type="button" data-rmcity="${c.code}" aria-label="${t("Убрать")}">×</button></span>`).join("")}</div>` : ""}
      </div>`).join("") : `<p class="hint" style="margin:10px 2px 0">${t("Пока пусто. Начни с города, где живёшь или где был в последний раз.")}</p>`;
    $("#stop").innerHTML = `
      <div class="stat-tiles">${tiles.map(([ic, v, k]) => `<div class="stile"><div class="ic">${ic}</div><div class="v">${v}</div><div class="k">${k}</div></div>`).join("")}</div>
      <div class="panel map-panel"><div class="pc-head"><div><h2>${t("Карта")}</h2><p class="desc">${t("Нажми на страну, чтобы отметить её вручную, например старые поездки.")}</p></div>
        <div class="legend"><span class="lg visited"></span>${t("был")}<span class="lg transit"></span>${t("пересадка")}<span class="lg home"></span>${t("дом")}</div></div>
        <div class="map-box"><svg class="world" viewBox="0 0 ${world.w} ${world.h}" role="img" aria-label="${t("Карта")}">${paths}${dots}</svg>
          <div class="map-zoom"><button type="button" data-z="in" title="${t("Приблизить")}" aria-label="${t("Приблизить")}">+</button><button type="button" data-z="out" title="${t("Отдалить")}" aria-label="${t("Отдалить")}">−</button><button type="button" data-z="reset" title="${t("Вся карта")}" aria-label="${t("Вся карта")}">⤢</button></div>
          <div class="map-hint" hidden>${t("Ctrl + колесо или щипок, чтобы приблизить")}</div></div>
        <div class="map-tip" id="maptip" hidden></div></div>`;
    $("#strips").innerHTML = `
      <div class="panel"><h2>${t("Поездки")}</h2>
        ${st.trips_list.length ? `<div class="table">${st.trips_list.map((x) => `<div class="trow">
          <div class="avatar">${(x.countries || []).map(flagOf).join("") || "✈️"}</div>
          <div><b>${esc(x.name)}</b><div class="hint" style="margin:0">${esc(fmtDay(x.depart))}${x.return_date ? ` – ${esc(fmtDay(x.return_date))}` : ""}</div></div>
          <div class="hint" style="margin:0">✈️ ${fmtKm(x.flight_km)} ${t("км")} · 🚆 ${fmtKm(x.ground_km)} ${t("км")} · ${npl(x.flights, "flight")}${x.transit?.length ? ` · ${t("пересадки")}: ${x.transit.map(flagOf).join("")}` : ""}</div>
          <button class="btn sm ghost danger" data-deltrip="${x.id}" title="${t("Удалить")}">${icon("trash")}</button></div>`).join("")}</div>`
          : `<p class="hint">${t("Пока пусто. Сохрани вариант на странице «Маршрут», а после поездки ответь «да», и она появится здесь.")}</p>`}
        ${st.longest ? `<p class="hint">${t("Самая длинная поездка: {n}, {km} км.", { n: esc(st.longest.name), km: fmtKm(st.longest.km) })}</p>` : ""}</div>`;
    const svg = $(".world"), tip = $("#maptip");
    const zoomer = mapZoom(svg, world.w, world.h, view);
    $(".map-zoom").onclick = (e) => {
      const b = e.target.closest("[data-z]");
      if (b) ({ in: zoomer.zoomIn, out: zoomer.zoomOut, reset: zoomer.reset })[b.dataset.z]();
    };
    svg.onmousemove = (e) => {
      const p = e.target.closest("path, circle");
      if (!p || p.classList.contains("na")) { tip.hidden = true; return; }
      const code = p.dataset.c;
      tip.textContent = p.dataset.city ? `📍 ${p.dataset.city}` : `${flagOf(code)} ${countries.get(code) || world.countries[code].n}${kinds[code] ? ` · ${t({ visited: "был", transit: "пересадка", home: "дом" }[kinds[code]])}` : ""}`;
      const r = svg.parentElement.getBoundingClientRect();
      tip.style.left = `${e.clientX - r.left + 12}px`;
      tip.style.top = `${e.clientY - r.top + 12}px`;
      tip.hidden = false;
    };
    svg.onmouseleave = () => { tip.hidden = true; };
    svg.onclick = async (e) => {
      if (zoomer.dragged()) return;  // the end of a drag isn't a click on a country
      const p = e.target.closest("path");
      if (!p || p.classList.contains("na")) return;
      const code = p.dataset.c;
      if (kinds[code] === "home") return;
      const g = placesNow.find((x) => x.code === code);
      if (g) unmarkCountry(g); else save(`/api/stats/countries/${code}`, "PUT", { visited: true });
    };
    $("#sbody").onclick = async (e) => {
      const d = e.target.closest("[data-deltrip]");
      if (!d || !confirm(t("Удалить поездку из статистики?"))) return;
      await api(`/api/trips/${d.dataset.deltrip}`, { method: "DELETE" });
      draw();
    };
  };
  await draw();
  wirePending($("#spending"), () => draw());
}

// ---------- profile shell: photo and menu on the left, the page on the right ----------
const avatarUrl = () => (ME?.avatar ? `/api/account/avatar?v=${encodeURIComponent(ME.avatar)}` : "");
const avatarHtml = (cls) => (avatarUrl() ? `<img class="${cls}" src="${avatarUrl()}" alt="">`
  : `<span class="${cls}">${esc((ME?.name || ME?.email || "?")[0].toUpperCase())}</span>`);

function profileShell(active) {
  const tabs = [["profile", "user", t("Профиль")], ["stats", "globe", t("Статистика")], ["account", "key", t("Аккаунт")],
    ...(ME.is_admin ? [["admin", "shield", t("Админка")]] : [])];
  app.innerHTML = `<div class="wrap"><div class="pshell">
    <aside class="pside">
      <div class="pava">${avatarHtml("pava-img")}
        <label class="pava-edit" title="${t("Загрузить фото")}" aria-label="${t("Загрузить фото")}">${icon("camera")}
          <input type="file" accept="image/png,image/jpeg,image/webp" hidden id="avfile"></label></div>
      <div class="pwho"><b>${esc(ME.name || ME.email || "")}</b>${ME.name ? `<span>${esc(ME.email || "")}</span>` : ""}
        ${ME.avatar ? `<button type="button" class="linkish" id="avdel">${t("Убрать фото")}</button>` : ""}</div>
      <nav class="pmenu">${tabs.map(([k, ic, label]) => `<a href="#/${k}" class="${k === active ? "on" : ""}">${icon(ic)}<span>${label}</span></a>`).join("")}</nav>
    </aside>
    <section class="pmain" id="pmain"></section></div></div>`;
  $("#avfile").onchange = (e) => { const f = e.target.files[0]; if (f) uploadAvatar(f); };
  const del = $("#avdel");
  if (del) del.onclick = async () => {
    try { await api("/api/account/avatar", { method: "DELETE" }); ME.avatar = null; applyStaticText(); route(); } catch (err) { toast(err.message, true); }
  };
  return $("#pmain");
}

async function uploadAvatar(file) {
  // Scale and crop to a 256 px square in the browser: small uploads, and the server only stores what it can check.
  let img;
  try { img = await createImageBitmap(file); } catch { toast(t("Не получилось открыть картинку"), true); return; }
  const size = 256, s = Math.min(img.width, img.height);
  const c = document.createElement("canvas");
  c.width = c.height = size;
  c.getContext("2d").drawImage(img, (img.width - s) / 2, (img.height - s) / 2, s, s, 0, 0, size, size);
  let url = c.toDataURL("image/webp", 0.86);
  if (!url.startsWith("data:image/webp")) url = c.toDataURL("image/jpeg", 0.88);  // Safari can't encode WebP
  try {
    ME.avatar = (await api("/api/account/avatar", { method: "PUT", body: { image: url } })).avatar;
    applyStaticText();
    route();
    toast(t("Фото обновлено"));
  } catch (err) { toast(err.message, true); }
}

// ---------- traveller profile ----------
// ---------- first sign-in: a few questions instead of an empty search ----------
async function pageWelcome() {
  await loadCountries();
  const pr = { ...PROFILE };
  let browserTz = pr.timezone;
  try { browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone || browserTz; } catch { /* keep */ }
  const steps = [t("Откуда летаешь"), t("Паспорт и визы"), t("Цены и отчёт"), t("Куда присылать")];
  let step = 0;
  app.innerHTML = `<div class="wrap welcome-wrap">
    <div class="page-head"><div><h1>${t("Добро пожаловать в F4C")} ✈️</h1><p>${t("Четыре коротких вопроса, чтобы поиск, визы и отчёты сразу работали под тебя. Всё можно поменять потом в профиле.")}</p></div></div>
    <div class="wsteps">${steps.map((x, i) => `<span data-st="${i}"><b>${i + 1}</b>${esc(x)}</span>`).join("")}</div>
    <form class="panel welcome-card" id="wz" autocomplete="off">
      <section data-step="0">
        <div class="opt"><span class="lbl">${t("Город, откуда обычно летаешь")}</span><div data-slot="home"></div>
          <p class="hint">${t("С него начинаются поиск и утренние отчёты; берутся все аэропорты города.")}</p></div>
        <div class="opt"><span class="lbl">${t("Язык")}</span>
          <select class="input" name="lang">${[["ru", "Русский"], ["uk", "Українська"], ["en", "English"]].map(([v, l]) => `<option value="${v}"${v === LANG ? " selected" : ""}>${l}</option>`).join("")}</select></div>
      </section>
      <section data-step="1" hidden>
        <div class="opt"><span class="lbl">${t("Паспорт")}</span>
          <select class="input" name="passport">${[...countries].sort((a, b) => a[1].localeCompare(b[1])).map(([c, n]) => `<option value="${c}"${c === pr.passport ? " selected" : ""}>${flagOf(c)} ${esc(n)}</option>`).join("")}</select></div>
        <div class="opt"><span class="lbl">${t("Действующие визы")}</span><div data-slot="visas"></div>
          <p class="hint">${t("Например, США или Канада: с ними часть пересадок и въездов проще. Нужны, чтобы подсказки о визах были точными.")}</p></div>
      </section>
      <section data-step="2" hidden>
        <div class="opt"><span class="lbl">${t("Валюта")}</span>
          <select class="input" name="currency">${CURRENCIES.map((c) => `<option value="${c}"${c === pr.currency ? " selected" : ""}>${c.toUpperCase()}</option>`).join("")}</select></div>
        <div class="opt"><span class="lbl">${t("Что берёшь с собой")}</span>
          ${seg("bags", [["0", t("Только личная вещь")], ["1", t("Ручная кладь + личная вещь")], ["2", t("Две ручные клади")]], String(pr.carry_on_bags))}</div>
        <div class="opt"><span class="lbl">${t("Во сколько присылать утренний отчёт")}</span>
          <input class="input" type="time" name="report_time" value="${pr.report_time}" style="max-width:160px">
          <p class="hint">${t("По твоему времени: {tz}", { tz: esc(browserTz) })}</p></div>
      </section>
      <section data-step="3" hidden>
        <p class="desc">${t("Отчёты и алерты о целевой цене приходят туда, что включишь. Можно и то, и другое.")}</p>
        <div class="opt" id="wtg"><span class="lbl">Telegram</span>
          <div class="push-row" style="margin-left:0"><button type="button" class="btn sm primary" id="wtglink">${t("Подключить Telegram")}</button><span class="hint" id="wtgstate" style="margin:0"></span></div></div>
        <div class="opt"><span class="lbl">${t("Уведомления на телефоне и в браузере")}</span><div class="push-row" style="margin-left:0" id="wpush"></div></div>
      </section>
      <div class="form-actions">
        <button type="button" class="btn ghost" id="wback">${icon("back")} ${t("Назад")}</button>
        <button type="submit" class="btn primary" id="wnext">${t("Дальше")}</button>
      </div>
    </form></div>`;
  const f = $("#wz");
  const home = chipInput({ values: [], label: placeLabel, search: placeSearch, placeholder: t("Например, Winnipeg или Trondheim"), single: true, boxed: true });
  $('[data-slot="home"]', f).append(home.el);
  const visas = chipInput({ values: pr.visas, label: (c) => `${flagOf(c)} ${esc(countries.get(c) || c)}`, search: countrySearch, placeholder: t("Страна"), boxed: true });
  $('[data-slot="visas"]', f).append(visas.el);
  const channels = new Set(pr.channels.filter((c) => c !== "telegram"));
  f.lang.onchange = () => setLanguage(f.lang.value);
  f.addEventListener("click", (e) => {
    const b = e.target.closest('[data-seg="bags"] button');
    if (b) $$("button", b.parentElement).forEach((x) => x.classList.toggle("on", x === b));
  });

  const show = () => {
    $$("[data-step]", f).forEach((el) => { el.hidden = +el.dataset.step !== step; });
    $$("[data-st]").forEach((el) => { el.classList.toggle("on", +el.dataset.st === step); el.classList.toggle("done", +el.dataset.st < step); });
    $("#wback").style.visibility = step ? "visible" : "hidden";
    $("#wnext").textContent = step === steps.length - 1 ? t("Готово, к поиску") : t("Дальше");
  };
  $("#wback").onclick = () => { step = Math.max(0, step - 1); show(); };

  const status = await api("/api/status").catch(() => ({}));
  if (!status.telegram_bot) $("#wtg").hidden = true;
  $("#wtglink").onclick = async () => {
    try {
      const r = await api("/api/telegram/link", { method: "POST" });
      window.open(r.url, "_blank", "noopener");
      $("#wtgstate").textContent = t("Нажми «Start» в Telegram…");
      for (let i = 0; i < 40; i++) {
        await new Promise((res) => setTimeout(res, 3000));
        const p = await api("/api/profile");
        if (p.telegram_chat_id) { Object.assign(pr, { telegram_chat_id: p.telegram_chat_id, channels: p.channels });
          $("#wtgstate").textContent = "✓ " + t("Подключено"); return; }
      }
    } catch (err) { toast(err.message); }
  };
  setupPush($("#wpush"), { set checked(v) { if (v) channels.add("push"); } });

  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (step === 0 && !home.values.length) { toast(t("Выбери город, откуда летаешь")); return; }
    if (step < steps.length - 1) { step++; show(); return; }
    const chosen = new Set([...channels, ...(pr.telegram_chat_id ? ["telegram"] : [])]);
    const body = { ...pr, home: home.values[0], lang: f.lang.value, passport: f.passport.value, visas: visas.values,
      currency: f.currency.value, carry_on_bags: +readSeg(f, "bags"), report_time: f.report_time.value,
      timezone: browserTz, channels: [...(chosen.size ? chosen : ["telegram"])], onboarded: true };
    try {
      PROFILE = await busy($("#wnext"), () => api("/api/profile", { method: "PUT", body }));
      await resolveNames([PROFILE.home]);
      applyStaticText();
      location.hash = "#/search";
    } catch (err) { toast(err.message); }
  });
  show();
}

// ---------- push notifications on this device ----------
const b64ToBytes = (b64) => {
  const s = atob((b64 + "=".repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(s, (c) => c.charCodeAt(0));
};

async function setupPush(box, toggle) {
  if (!box) return;
  if (!window.isSecureContext) {
    box.innerHTML = `<p class="hint">${t("Уведомления работают только когда сайт открыт по https.")}</p>`;
    return;
  }
  const ok = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  if (!ok) {
    box.innerHTML = `<p class="hint">${t("Этот браузер не умеет уведомления. На iPhone: «Поделиться» → «На экран Домой», потом открой F4C с экрана.")}</p>`;
    return;
  }
  const reg = await navigator.serviceWorker.ready;
  const render = async () => {
    const sub = await reg.pushManager.getSubscription();
    if (Notification.permission === "denied") {
      box.innerHTML = `<p class="hint">${t("Уведомления запрещены в настройках браузера для этого сайта.")}</p>`;
    } else if (sub) {
      box.innerHTML = `<span class="tag good">✓ ${t("На этом устройстве включено")}</span>
        <button type="button" class="btn sm" data-ptest>${t("Проверить")}</button>
        <button type="button" class="btn sm ghost" data-poff>${t("Отключить здесь")}</button>`;
    } else {
      box.innerHTML = `<button type="button" class="btn sm dark" data-pon>🔔 ${t("Включить на этом устройстве")}</button>`;
    }
  };
  box.addEventListener("click", async (e) => {
    try {
      if (e.target.closest("[data-pon]")) {
        if (await Notification.requestPermission() !== "granted") return render();
        const { key } = await api("/api/push/key");
        const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(key) });
        await api("/api/push/subscribe", { method: "POST", body: sub.toJSON() });
        if (toggle) toggle.checked = true;
        toast(t("Уведомления включены. Не забудь сохранить профиль."));
      } else if (e.target.closest("[data-ptest]")) {
        await api("/api/push/test", { method: "POST" });
        toast(t("Отправил тестовое уведомление"));
      } else if (e.target.closest("[data-poff]")) {
        const sub = await reg.pushManager.getSubscription();
        if (sub) {
          await api("/api/push/unsubscribe", { method: "POST", body: { endpoint: sub.endpoint } });
          await sub.unsubscribe();
        }
      }
    } catch (err) { toast(err.message || String(err)); }
    render();
  });
  render();
}

async function pageProfile() {
  const pr = await api("/api/profile");
  const st = await api("/api/status").catch(() => ({}));
  await loadCountries();
  const hrs = (m) => Math.round(m / 6) / 10;
  let zones = [];
  try { zones = Intl.supportedValuesOf("timeZone"); } catch { zones = [pr.timezone]; }
  if (!zones.includes(pr.timezone)) zones.unshift(pr.timezone);
  const welcome = new URLSearchParams(location.hash.split("?")[1]).get("welcome");
  profileShell("profile").innerHTML = `<div>
    <div class="page-head"><div><h1>${t("Профиль путешественника")}</h1><p>${t("По этим правилам проверяются рейсы, пересадки и визы.")}</p></div></div>
    ${welcome ? `<div class="welcome">👋 ${t("Добро пожаловать! Выбери свой город вылета и подключи Telegram, чтобы получать отчёты.")}</div>` : ""}
    <form id="pf">
      <div class="panel"><h2>${t("Откуда и когда")}</h2><p class="desc">${t("Город вылета по умолчанию для поиска, туров и отчётов. Если в городе несколько аэропортов, ищем по всем.")}</p>
        <div class="grid-2">
          <div class="opt"><span class="lbl">${t("Мой город")}</span><div data-slot="home"></div></div>
          <div class="opt"><span class="lbl">${t("Валюта по умолчанию")}</span><select class="input" name="currency" style="width:100%">${CURRENCIES.map((c) => `<option value="${c}" ${c === (pr.currency || "cad") ? "selected" : ""}>${c.toUpperCase()}</option>`).join("")}</select></div>
          <div class="opt"><span class="lbl">${t("Отчёт приходит в")}</span><input class="input" type="time" name="report_time" value="${esc(pr.report_time)}"></div>
          <div class="opt"><span class="lbl">${t("Часовой пояс")}</span><select class="input" name="tz" style="width:100%">${zones.map((z) => `<option ${z === pr.timezone ? "selected" : ""}>${esc(z)}</option>`).join("")}</select>
            <label class="switch-row" style="margin-top:8px;font-size:13px"><span class="switch"><input type="checkbox" name="tz_auto" ${pr.timezone_auto ? "checked" : ""}><span></span></span>${t("Определять автоматически")}</label></div>
        </div>
      </div>
      <div class="panel"><h2>${t("Уведомления")}</h2><p class="desc">${t("Куда присылать утренний отчёт.")}</p>
        <div class="notify-row">
          <div class="tg-card${pr.telegram_chat_id ? " on" : ""}" id="tgcard">
            <div class="tg-ico">✈️</div>
            <div><div class="t">Telegram</div><div class="s" id="tgstate">${pr.telegram_chat_id ? t("Подключён") : t("Не подключён")}</div></div>
            <button type="button" class="btn sm ${pr.telegram_chat_id ? "" : "primary"}" id="tglink">${pr.telegram_chat_id ? t("Переподключить") : t("Подключить Telegram")}</button>
          </div>
          <div class="channels">
            <label class="switch-row"><span class="switch"><input type="checkbox" name="ch_tg" ${pr.channels.includes("telegram") ? "checked" : ""}><span></span></span>${t("Присылать в Telegram")}</label>
            <label class="switch-row"><span class="switch"><input type="checkbox" name="ch_email" ${pr.channels.includes("email") ? "checked" : ""} ${st.email ? "" : "disabled"}><span></span></span>${t("Присылать на email")}${st.email ? "" : ` <span class="hint" style="margin:0">(${t("почта не настроена на сервере")})</span>`}</label>
            <label class="switch-row"><span class="switch"><input type="checkbox" name="ch_push" ${pr.channels.includes("push") ? "checked" : ""}><span></span></span>${t("Уведомления на телефоне и в браузере")}</label>
            <div class="push-row" id="pushrow"></div>
            <button type="button" class="btn sm ghost" id="tgtest">${icon("send")} ${t("Тест уведомлений")}</button>
          </div>
        </div>
        <details class="manual"><summary>${t("Ввести chat ID вручную")}</summary>
          <input class="input" name="chat" inputmode="numeric" value="${esc(pr.telegram_chat_id)}" placeholder="123456789"><p class="hint">${t("Узнать свой chat ID можно у бота @userinfobot.")}</p></details>
      </div>
      <div class="panel"><h2>${t("Паспорт и визы")}</h2><p class="desc">${t("Подсказки по визам ориентировочные. Перед покупкой сверяйся с авиакомпанией или Timatic.")}</p>
        <div class="grid-2">
          <div class="opt"><span class="lbl">${t("Паспорт")}</span><input class="input" name="passport" maxlength="2" value="${esc(pr.passport)}"><p class="hint">${t("Код страны: UA, CA, US…")}</p></div>
          <div class="opt wide"><span class="lbl">${t("Есть визы или ПМЖ")}</span><div data-slot="visas"></div></div>
        </div>
        <div class="section-title">${t("Что это значит на пересадках")}</div><div id="hints">${skeletons(1)}</div>
        <div class="section-title">${t("Куда можно въехать с этим паспортом")}</div><div id="entry"></div>
      </div>
      <div class="panel"><h2>${t("Пересадки")}</h2><p class="desc">${t("Короткие пересадки отсекаются, длинные ночные получают подсказку с отелями.")}</p>
        <div class="grid-2">
          <div class="opt"><span class="lbl">${t("Минимум на пересадку, часов")}</span><input class="input" type="number" step="0.5" min="0.5" max="12" name="min_l" value="${hrs(pr.min_layover_minutes)}"><p class="hint">${t("С паспортным контролем ставь от 2 ч.")}</p></div>
          <div class="opt"><span class="lbl">${t("Максимум на пересадку, часов")}</span><input class="input" type="number" step="1" min="1" max="48" name="max_l" value="${hrs(pr.max_layover_minutes)}"></div>
          <div class="opt"><span class="lbl">${t("Отдельные билеты: минимум, часов")}</span><input class="input" type="number" step="0.5" min="1" max="24" name="self_t" value="${hrs(pr.self_transfer_minutes)}"></div>
          <div class="opt"><span class="lbl">${t("Предлагать отель от, часов")}</span><input class="input" type="number" step="1" min="2" max="24" name="hotel" value="${pr.hotel_after_hours}"></div>
          <div class="opt wide"><label class="switch-row"><span class="switch"><input type="checkbox" name="avoid" ${pr.avoid_visa_transits ? "checked" : ""}><span></span></span>${t("Не предлагать пересадки там, где нужна виза, которой нет")}</label></div>
        </div>
      </div>
      <div class="panel"><h2>${t("Багаж")}</h2><p class="desc">${t("Цены в Google Flights пересчитываются с учётом платной ручной клади у лоукостеров и тарифов Basic.")}</p>
        ${seg("bags", [["0", t("Только личная вещь")], ["1", t("Ручная кладь + личная вещь")], ["2", t("Две ручные клади")]], String(pr.carry_on_bags))}
      </div>
      <div class="form-actions"><button class="btn primary" data-busy=" ${t("Сохраняю…")}">${t("Сохранить профиль")}</button></div>
    </form></div>`;
  const f = $("#pf");
  setupPush($("#pushrow"), f.ch_push);
  const visas = chipInput({ values: pr.visas, label: countryLabel, search: countrySearch, placeholder: t("Страна"), boxed: true });
  $('[data-slot="visas"]', f).append(visas.el);
  const home = chipInput({ values: [pr.home], label: placeLabel, search: placeSearch, placeholder: t("Город"), boxed: true, single: true });
  $('[data-slot="home"]', f).append(home.el);
  resolveNames([pr.home]).then(home.redraw);
  const drawHints = async () => {
    const h = await api("/api/profile/hints");
    const label = { ok: t("можно"), check: t("проверь"), visa: t("нужна виза") };
    const row = (x) => `<div class="visa-row">${flagOf(x.code)} ${esc(x.name)}<span class="hint" style="margin:0">${esc(x.note)}</span><span class="st ${x.status}">${label[x.status]}</span></div>`;
    $("#hints").innerHTML = h.hubs.map(row).join("");
    const groups = [
      ["free", "✅", t("Без визы")], ["arrival", "🛬", t("Виза по прилёту")], ["eta", "📱", t("Электронное разрешение")],
      ["evisa", "💻", t("Электронная виза")], ["required", "🛂", t("Нужна виза")], ["visa_held", "🎫", t("Есть своя виза")],
    ].filter(([k]) => h.summary[k]);
    if (!h.countries.length) {
      $("#entry").innerHTML = `<p class="hint">${t("Нет данных по этому паспорту.")}</p>`;
      return;
    }
    let filter = "free";
    $("#entry").innerHTML = `<div class="entry-pills">${groups.map(([k, ic, name]) => `<button type="button" class="entry-pill${k === filter ? " on" : ""}" data-kind="${k}">${ic} ${name} <b>${h.summary[k]}</b></button>`).join("")}</div>
      <input class="input" id="esearch" placeholder="${t("Найти страну…")}" style="margin:10px 0">
      <div class="entry-list" id="elist"></div>
      <p class="hint">${t("Источник: {s}, загружено {d}. Правила меняются, перед поездкой проверяй.", { s: esc(h.source), d: esc(h.updated) })}</p>`;
    const drawList = () => {
      const q = $("#esearch").value.trim().toLowerCase();
      const list = h.countries.filter((x) => (q ? x.name.toLowerCase().includes(q) || x.code.toLowerCase() === q : x.kind === filter));
      $("#elist").innerHTML = list.map((x) => `<div class="entry-item ${x.status}"><span>${flagOf(x.code)} ${esc(x.name)}</span><small>${esc(x.note)}</small></div>`).join("") || `<p class="hint">${t("Ничего не нашлось")}</p>`;
    };
    $("#entry").onclick = (e) => {
      const b = e.target.closest("[data-kind]");
      if (!b) return;
      filter = b.dataset.kind;
      $("#esearch").value = "";
      $$(".entry-pill", $("#entry")).forEach((x) => x.classList.toggle("on", x === b));
      drawList();
    };
    $("#esearch").oninput = drawList;
    drawList();
  };
  drawHints();
  f.tz.onchange = () => { f.tz_auto.checked = false; };
  f.addEventListener("click", (e) => {
    const b = e.target.closest('[data-seg="bags"] button');
    if (b) $$("button", b.parentElement).forEach((x) => x.classList.toggle("on", x === b));
  });
  $("#tglink").onclick = async () => {
    try {
      const r = await api("/api/telegram/link", { method: "POST" });
      window.open(r.url, "_blank", "noopener");
      $("#tgstate").textContent = t("Нажми «Start» в Telegram…");
      // Wait for the bot to receive /start and save the chat.
      for (let i = 0; i < 40; i++) {
        await new Promise((res) => setTimeout(res, 3000));
        const p = await api("/api/profile");
        if (p.telegram_chat_id && p.telegram_chat_id !== pr.telegram_chat_id) {
          pr.telegram_chat_id = p.telegram_chat_id;
          pr.channels = p.channels;
          f.chat.value = p.telegram_chat_id;
          f.ch_tg.checked = true;
          $("#tgcard").classList.add("on");
          $("#tgstate").textContent = t("Подключён");
          toast(t("Telegram подключён"));
          return;
        }
      }
    } catch (err) { toast(err.message, true); }
  };
  $("#tgtest").onclick = (e) => busy(e.currentTarget, async () => {
    try {
      const r = await api("/api/notify/test", { method: "POST" });
      r.errors.length ? toast(r.errors.join("; "), true) : toast(t("Отправлено: {to}", { to: r.delivered.join(", ") }));
    } catch (err) { toast(err.message, true); }
  });
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = {
      lang: LANG, passport: f.passport.value.trim(), home: home.values[home.values.length - 1] || pr.home, visas: visas.values, currency: f.currency.value,
      timezone: f.tz.value, timezone_auto: f.tz_auto.checked, report_time: f.report_time.value || "08:00",
      channels: [f.ch_tg.checked && "telegram", f.ch_email.checked && "email", f.ch_push.checked && "push"].filter(Boolean),
      telegram_chat_id: f.chat.value.trim(),
      min_layover_minutes: Math.round(+f.min_l.value * 60), max_layover_minutes: Math.round(+f.max_l.value * 60),
      self_transfer_minutes: Math.round(+f.self_t.value * 60), hotel_after_hours: +f.hotel.value,
      avoid_visa_transits: f.avoid.checked, carry_on_bags: +readSeg(f, "bags"),
    };
    try {
      PROFILE = await busy(e.submitter, () => api("/api/profile", { method: "PUT", body }));
      toast(t("Профиль сохранён"));
      applyStaticText();
      drawHints();
    } catch (err) { toast(err.message, true); }
  });
}

// ---------- account: password, 2FA, linked sign-ins ----------
const PROVIDER_ICON = {
  google: '<svg viewBox="0 0 48 48" class="pi"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3A12 12 0 1 1 24 12c3 0 5.8 1.1 7.9 3l5.7-5.7A20 20 0 1 0 44 24c0-1.2-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="m6.3 14.7 6.6 4.8A12 12 0 0 1 24 12c3 0 5.8 1.1 7.9 3l5.7-5.7A20 20 0 0 0 6.3 14.7z"/><path fill="#4CAF50" d="M24 44a20 20 0 0 0 13.5-5.2l-6.2-5.3A12 12 0 0 1 12.7 28l-6.5 5A20 20 0 0 0 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3a12 12 0 0 1-4 5.5l6.2 5.3C37 39.2 44 34 44 24c0-1.2-.1-2.4-.4-3.5z"/></svg>',
  github: '<svg viewBox="0 0 24 24" class="pi"><path fill="currentColor" d="M12 .5a12 12 0 0 0-3.8 23.4c.6.1.8-.3.8-.6v-2.1c-3.3.7-4-1.6-4-1.6-.6-1.4-1.4-1.8-1.4-1.8-1-.7.1-.7.1-.7 1.2.1 1.8 1.2 1.8 1.2 1 1.8 2.8 1.3 3.5 1 .1-.8.4-1.3.7-1.6-2.7-.3-5.5-1.3-5.5-5.9 0-1.3.5-2.4 1.2-3.2-.1-.3-.5-1.5.1-3.2 0 0 1-.3 3.3 1.2a11.5 11.5 0 0 1 6 0C17.3 4.6 18.3 5 18.3 5c.7 1.7.2 2.9.1 3.2.8.8 1.2 1.9 1.2 3.2 0 4.6-2.8 5.6-5.5 5.9.4.4.8 1.1.8 2.2v3.3c0 .3.2.7.8.6A12 12 0 0 0 12 .5z"/></svg>',
  discord: '<svg viewBox="0 0 24 24" class="pi"><path fill="#5865F2" d="M20.3 4.4A19.8 19.8 0 0 0 15.4 3l-.6 1.3a18.3 18.3 0 0 0-5.6 0L8.6 3a19.7 19.7 0 0 0-4.9 1.5C.6 9.1-.3 13.6.1 18a19.9 19.9 0 0 0 6 3l1.3-2a12.9 12.9 0 0 1-2-1l.5-.4a14.2 14.2 0 0 0 12.2 0l.5.4c-.6.4-1.3.7-2 1l1.3 2a19.8 19.8 0 0 0 6-3c.5-5.2-.8-9.6-3.6-13.6zM8 15.3c-1.2 0-2.2-1.1-2.2-2.4S6.8 10.5 8 10.5s2.2 1.1 2.2 2.4-1 2.4-2.2 2.4zm8 0c-1.2 0-2.2-1.1-2.2-2.4s1-2.4 2.2-2.4 2.2 1.1 2.2 2.4-1 2.4-2.2 2.4z"/></svg>',
};

async function pageAccount() {
  const a = await api("/api/account");
  const u = a.user;
  const linked = new Set(a.identities.map((i) => i.provider));
  profileShell("account").innerHTML = `<div>
    <div class="page-head"><div><h1>${t("Аккаунт")}</h1><p>${esc(u.email || u.name)}</p></div></div>
    <div class="panel"><h2>${t("Имя")}</h2>
      <form id="nm" class="inline-form"><input class="input" name="name" value="${esc(u.name)}" maxlength="80"><button class="btn">${t("Сохранить")}</button></form></div>
    <div class="panel"><h2>${t("Пароль")}</h2><p class="desc">${u.has_password ? t("После смены пароля другие устройства выйдут из аккаунта.") : t("Задай пароль, чтобы входить по email.")}</p>
      <form id="pw" class="inline-form">
        ${u.has_password ? `<input class="input" type="password" name="current" placeholder="${t("Текущий пароль")}" autocomplete="current-password">` : ""}
        <input class="input" type="password" name="new" placeholder="${t("Новый пароль, от 10 символов")}" minlength="10" autocomplete="new-password" required>
        <button class="btn">${t("Сменить пароль")}</button></form></div>
    <div class="panel"><h2>${t("Двухфакторная защита")}</h2>
      <p class="desc">${u.totp_enabled ? `✅ ${t("Включена. При входе нужен код из приложения-аутентификатора.")}` : t("Код из приложения (Google Authenticator, Authy, 1Password) при каждом входе. Защищает, даже если пароль утёк.")}</p>
      <div id="tfa">${u.totp_enabled
        ? `<form id="tfaoff" class="inline-form"><input class="input code" name="code" placeholder="${t("Код из приложения")}" autocomplete="one-time-code"><button class="btn danger">${t("Выключить")}</button></form>`
        : `<button class="btn primary" id="tfaon">${t("Включить")}</button>`}</div></div>
    <div class="panel"><h2>${t("Способы входа")}</h2><p class="desc">${t("Привяжи аккаунты, чтобы входить в один клик.")}</p>
      ${a.providers.length ? a.providers.map((p) => `<div class="idrow">${PROVIDER_ICON[p.name] || ""}<b>${p.title}</b>
        ${linked.has(p.name) ? `<span class="hint" style="margin:0">${esc(a.identities.find((i) => i.provider === p.name).email || "")}</span><button class="btn sm ghost danger" data-unlink="${p.name}">${t("Отвязать")}</button>`
          : `<a class="btn sm" href="/auth/${p.name}/start?link=1">${t("Привязать")}</a>`}</div>`).join("")
        : `<p class="hint">${t("Вход через Google, GitHub и Discord не настроен на сервере.")}</p>`}</div>
    <div class="panel"><h2>${t("Проверки Google сегодня")}</h2><p class="desc">${a.serpapi_limit ? t("{n} из {limit}. Лимит защищает общий бесплатный тариф.", { n: a.serpapi_used, limit: a.serpapi_limit }) : t("{n}, без лимита (админ).", { n: a.serpapi_used })}</p></div>
  </div>`;
  if (new URLSearchParams(location.hash.split("?")[1]).get("linked")) toast(t("Аккаунт привязан"));
  $("#nm").onsubmit = async (e) => { e.preventDefault(); try {
    await api("/api/account/name", { method: "POST", body: { name: e.target.name.value } });
    ME.name = e.target.name.value.trim();
    toast(t("Сохранено"));
    applyStaticText();
    pageAccount();
  } catch (err) { toast(err.message, true); } };
  $("#pw").onsubmit = async (e) => {
    e.preventDefault();
    try { await api("/api/account/password", { method: "POST", body: { current: e.target.current?.value || "", new: e.target.new.value } }); toast(t("Пароль изменён")); pageAccount(); } catch (err) { toast(err.message, true); }
  };
  $("#tfaoff")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await api("/api/account/2fa/disable", { method: "POST", body: { code: e.target.code.value } }); toast(t("Двухфакторная защита выключена")); pageAccount(); } catch (err) { toast(err.message, true); }
  });
  $("#tfaon")?.addEventListener("click", async () => {
    const b = await api("/api/account/2fa/begin", { method: "POST" });
    $("#tfa").innerHTML = `<div class="tfa-setup"><div class="qr">${b.qr_svg}</div>
      <div><ol class="steps"><li>${t("Открой приложение-аутентификатор и отсканируй QR-код.")}</li><li>${t("Или введи ключ вручную:")} <code>${esc(b.secret)}</code></li><li>${t("Введи 6-значный код из приложения:")}</li></ol>
      <form id="tfaok" class="inline-form"><input class="input code" name="code" inputmode="numeric" autocomplete="one-time-code" placeholder="123456" required><button class="btn primary">${t("Подтвердить")}</button></form></div></div>`;
    $("#tfaok").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/account/2fa/confirm", { method: "POST", body: { code: e.target.code.value } });
        $("#tfa").innerHTML = `<div class="recovery"><b>${t("Сохрани коды восстановления.")}</b> ${t("Каждый работает один раз, если телефон потерялся.")}<div class="codes">${r.recovery_codes.map((c) => `<code>${c}</code>`).join("")}</div>
          <button class="btn primary" id="tfadone">${t("Я сохранил коды")}</button></div>`;
        $("#tfadone").onclick = () => pageAccount();
      } catch (err) { toast(err.message, true); }
    };
  });
  app.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-unlink]");
    if (!b) return;
    try { await api(`/api/account/identities/${b.dataset.unlink}`, { method: "DELETE" }); pageAccount(); } catch (err) { toast(err.message, true); }
  }, { once: true });
}

// ---------- admin: invites and users ----------
async function pageAdmin() {
  if (!ME?.is_admin) { location.hash = "#/search"; return; }
  const [users, invites, stats, bk] = await Promise.all([api("/api/admin/users"), api("/api/admin/invites"),
    api("/api/admin/stats").catch(() => null), api("/api/admin/backup").catch(() => null)]);
  profileShell("admin").innerHTML = `<div>
    <div class="page-head"><div><h1>${t("Админка")}</h1><p>${t("Регистрация только по приглашениям. Ссылка действует 14 дней и один раз.")}</p></div></div>
    <div class="panel"><h2>${t("Сервисы")}</h2><div class="svc-status">${await servicePills()}</div></div>
    <div class="panel"><h2>${t("Пригласить")}</h2>
      <form id="inv" class="inline-form"><input class="input" name="note" maxlength="80" placeholder="${t("Для кого, например «Мама»")}">
        <label class="switch-row" style="font-size:13px"><span class="switch"><input type="checkbox" name="adm"><span></span></span>${t("Админ")}</label>
        <button class="btn primary">${icon("plus")} ${t("Создать ссылку")}</button></form>
      <div id="newinv"></div></div>
    <div class="panel"><h2>${t("Пользователи")}</h2>
      <div class="table">${users.map((u) => `<div class="trow${u.disabled ? " off" : ""}">
        <div class="avatar">${esc((u.name || u.email || "?")[0].toUpperCase())}</div>
        <div><b>${esc(u.name || "—")}</b>${u.is_admin ? ' <span class="tag">admin</span>' : ""}<div class="hint" style="margin:0">${esc(u.email || "")}</div></div>
        <div class="hint" style="margin:0">${esc(u.home)} · ${esc(u.timezone)}<br>${u.telegram ? "✈️ Telegram" : "—"} · ${t("подписок")}: ${u.watches} · Google: ${u.serpapi_today}</div>
        ${u.id === ME.id ? "<span></span>" : `<button class="btn sm ${u.disabled ? "" : "ghost danger"}" data-dis="${u.id}" data-v="${u.disabled ? 0 : 1}">${u.disabled ? t("Включить") : t("Отключить")}</button>`}
      </div>`).join("")}</div></div>
    ${stats ? cachePanel(stats) : ""}
    ${bk ? backupPanel(bk) : ""}
    <div class="panel"><h2>${t("Приглашения")}</h2>
      <div class="table">${invites.length ? invites.map((i) => `<div class="trow">
        <div class="avatar">✉️</div><div><b>${esc(i.note || "—")}</b>${i.is_admin ? ' <span class="tag">admin</span>' : ""}<div class="hint" style="margin:0">${esc(i.created_at.slice(0, 10))}</div></div>
        <div class="hint" style="margin:0">${i.used_at ? `✓ ${esc(i.used_by_name || i.used_by_email || "")}, ${esc(i.used_at.slice(0, 10))}` : `${t("действует до")} ${esc(i.expires_at.slice(0, 10))}`}</div>
        ${i.used_at ? "<span></span>" : `<button class="btn sm ghost danger" data-rev="${i.id}">${t("Отозвать")}</button>`}</div>`).join("") : `<p class="hint">${t("Пока пусто.")}</p>`}</div></div>
  </div>`;
  $("#inv").onsubmit = async (e) => {
    e.preventDefault();
    const r = await api("/api/admin/invites", { method: "POST", body: { note: e.target.note.value, is_admin: e.target.adm.checked } });
    $("#newinv").innerHTML = `<div class="invite-link"><input class="input" readonly value="${esc(r.url)}"><button class="btn primary" id="cp">${t("Копировать")}</button></div>
      <p class="hint">${t("Отправь ссылку в мессенджер. Человек откроет её и зарегистрируется по паролю или через Google.")}</p>`;
    $("#cp").onclick = async () => { try { await navigator.clipboard.writeText(r.url); toast(t("Скопировано")); } catch { $(".invite-link input").select(); } };
  };
  app.onclick = async (e) => {
    const bn = e.target.closest("[data-backup]");
    if (bn) {
      try { await busy(bn, () => api("/api/admin/backup", { method: "POST" })); toast(t("Копия базы сделана")); pageAdmin(); }
      catch (err) { toast(err.message); }
      return;
    }
    const d = e.target.closest("[data-dis]");
    const r = e.target.closest("[data-rev]");
    if (d) { await api(`/api/admin/users/${d.dataset.dis}/disable`, { method: "POST", body: { disabled: d.dataset.v === "1" } }); pageAdmin(); }
    if (r) { await api(`/api/admin/invites/${r.dataset.rev}`, { method: "DELETE" }); pageAdmin(); }
  };
}

function backupPanel(b) {
  const last = b.last ? t("Последняя: {d}, {kb} КБ. Хранятся последние {k}, сейчас {n}.", { d: esc(b.last_at.replace("T", " ")), kb: Math.round(b.last_bytes / 1024), k: b.keep, n: b.count })
    : t("Копий ещё нет: первая появится в течение часа после запуска.");
  return `<div class="panel"><h2>${t("Резервные копии базы")}</h2>
    <p class="desc">${t("Раз в сутки сжатая копия базы (пользователи, подписки, история цен) в папке {dir}.", { dir: `<code>${esc(b.dir)}</code>` })}</p>
    <p class="hint">${last}</p>
    <button type="button" class="btn sm" data-backup>${t("Сделать копию сейчас")}</button></div>`;
}

function cachePanel(st) {
  const names = { serpapi: "Google (SerpApi)", travelpayouts: "Travelpayouts" };
  const rows = Object.entries(st.cache).map(([ns, c]) => {
    const total = c.hit + c.shared + c.miss;
    const saved = total ? Math.round(((c.hit + c.shared) / total) * 100) : 0;
    return `<div class="trow"><div class="avatar">⚡</div><div><b>${esc(names[ns] || ns)}</b><div class="hint" style="margin:0">${t("из кэша {p}%", { p: saved })}</div></div>
      <div class="hint" style="margin:0">${t("кэш: {h} · общие: {s} · запросы в API: {m}", { h: c.hit, s: c.shared, m: c.miss })}${c.stale ? ` · ${t("сохранённые ответы при сбое API: {n}", { n: c.stale })}` : ""}</div><span></span></div>`;
  }).join("");
  const kb = Math.round(st.stored.bytes / 1024);
  return `<div class="panel"><h2>${t("Кэш API")}</h2>
    <p class="desc">${t("Ответы хранятся: перелёты Google {f} ч, отели {h} ч, Travelpayouts {tp} ч. Одинаковые запросы в одно время идут в API один раз.", { f: st.ttl_hours.google_flights, h: st.ttl_hours.google_hotels, tp: st.ttl_hours.travelpayouts })}</p>
    <div class="table">${rows || `<p class="hint">${t("С запуска ещё не было запросов.")}</p>`}</div>
    <p class="hint">${t("В базе {n} ответов, {kb} КБ.", { n: st.stored.entries, kb })}${st.serpapi_credits_left != null ? " " + t("Осталось поисков SerpApi: {n}.", { n: st.serpapi_credits_left }) : ""}</p></div>`;
}

// ---------- sign in / sign up / second factor ----------
function authShell(inner) {
  document.body.classList.add("auth-mode");
  app.innerHTML = `<div class="auth">
    <div class="auth-side">
      <div class="brand big"><span class="brand-mark"><svg class="i" viewBox="0 0 24 24">${ICONS.plane}</svg></span>F4C</div>
      <h1>Flights 4 Cheap</h1>
      <p>${t("Самые дешёвые билеты и туры, проверка пересадок и утренний отчёт в Telegram.")}</p>
      <div class="auth-lang" id="alang"></div>
    </div>
    <div class="auth-main"><div class="auth-card">${inner}</div></div></div>`;
  langPicker($("#alang"), (l) => { LANG = l; store.set("f4c.lang", LANG); applyStaticText(); route(); }, { full: true });
}

async function providerButtons(invite = "") {
  const providers = await api("/api/auth/providers").catch(() => []);
  if (!providers.length) return "";
  const q = invite ? `?invite=${encodeURIComponent(invite)}` : "";
  return `<div class="providers">${providers.map((p) => `<a class="btn provider" href="/auth/${p.name}/start${q}">${PROVIDER_ICON[p.name] || ""}${t("Через {p}", { p: p.title })}</a>`).join("")}</div>
    <div class="or"><span>${t("или")}</span></div>`;
}

async function pageLogin() {
  const qs = new URLSearchParams(location.hash.split("?")[1]);
  if (qs.get("mfa")) return pageMfa();
  authShell(`<h2>${t("Вход")}</h2>${qs.get("error") ? `<div class="alert">⚠️ ${esc(qs.get("error"))}</div>` : ""}
    ${await providerButtons()}
    <form id="lf" class="auth-form">
      <label>Email<input class="input" type="email" name="email" autocomplete="username" required></label>
      <label>${t("Пароль")}<input class="input" type="password" name="password" autocomplete="current-password" required></label>
      <button class="btn primary big" data-busy=" ${t("Вхожу…")}">${t("Войти")}</button>
    </form>
    <p class="hint center">${t("Регистрация только по приглашению.")}</p>`);
  $("#lf").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const r = await busy(e.submitter, () => api("/api/auth/login", { method: "POST", body: { email: e.target.email.value, password: e.target.password.value } }));
      if (r.mfa_required) { location.hash = "#/login?mfa=1"; return; }
      boot();
    } catch (err) { toast(err.message, true); }
  };
}

function pageMfa() {
  authShell(`<h2>${t("Код подтверждения")}</h2><p class="hint">${t("Введи 6-значный код из приложения-аутентификатора или код восстановления.")}</p>
    <form id="mf" class="auth-form"><input class="input code big-code" name="code" inputmode="numeric" autocomplete="one-time-code" autofocus required>
      <button class="btn primary big" data-busy=" …">${t("Подтвердить")}</button></form>
    <p class="hint center"><a href="#/login" id="relog">${t("Войти заново")}</a></p>`);
  $("#mf").onsubmit = async (e) => {
    e.preventDefault();
    try { await busy(e.submitter, () => api("/api/auth/2fa", { method: "POST", body: { code: e.target.code.value } })); boot(); }
    catch (err) { toast(err.message, true); }
  };
  $("#relog").onclick = () => api("/api/auth/logout", { method: "POST" }).catch(() => {});
}

async function pageRegister() {
  const invite = new URLSearchParams(location.hash.split("?")[1]).get("invite") || "";
  const inv = invite ? await api(`/api/auth/invite?code=${encodeURIComponent(invite)}`).catch(() => ({ valid: false })) : { valid: false };
  if (!inv.valid) {
    authShell(`<h2>${t("Регистрация")}</h2><div class="alert">⚠️ ${t("Приглашение недействительно или уже использовано")}</div><p class="hint">${t("Попроси новую ссылку у того, кто тебя пригласил.")}</p><a class="btn" href="#/login">${t("Войти")}</a>`);
    return;
  }
  authShell(`<h2>${t("Регистрация")}</h2>${inv.note ? `<div class="welcome">🎟 ${t("Приглашение: {n}", { n: esc(inv.note) })}</div>` : ""}
    ${await providerButtons(invite)}
    <form id="rf" class="auth-form">
      <label>${t("Имя")}<input class="input" name="name" autocomplete="name" maxlength="80" value="${esc(inv.note && inv.note !== "admin" ? inv.note : "")}"></label>
      <label>Email<input class="input" type="email" name="email" autocomplete="username" required></label>
      <label>${t("Пароль")}<input class="input" type="password" name="password" minlength="10" autocomplete="new-password" required><span class="hint">${t("Не короче 10 символов")}</span></label>
      <button class="btn primary big" data-busy=" …">${t("Создать аккаунт")}</button>
    </form>`);
  $("#rf").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target;
    try {
      await busy(e.submitter, () => api("/api/auth/register", { method: "POST", body: { invite, name: f.name.value, email: f.email.value, password: f.password.value } }));
      location.hash = "#/profile?welcome=1";
      boot();
    } catch (err) { toast(err.message, true); }
  };
}


// ---------- language menu ----------
const LANG_NAMES = { ru: ["RU", "Русский"], uk: ["UA", "Українська"], en: ["EN", "English"] };

function langPicker(host, onPick, { full = false } = {}) {
  if (!host) return;
  host.classList.add("langpick");
  const [code, name] = LANG_NAMES[LANG];
  host.innerHTML = `<button type="button" class="lp-btn" aria-haspopup="menu" aria-label="Language">
      <svg class="i" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg>
      <span>${full ? name : code}</span><svg class="i chev" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg></button>
    <div class="lp-menu" role="menu" hidden>${LANGS.map((l) => `<button type="button" role="menuitemradio" aria-checked="${l === LANG}" data-l="${l}" class="${l === LANG ? "on" : ""}">
      <b>${LANG_NAMES[l][0]}</b><span>${LANG_NAMES[l][1]}</span>${l === LANG ? '<svg class="i ok" viewBox="0 0 24 24"><path d="m5 12 5 5 9-10"/></svg>' : ""}</button>`).join("")}</div>`;
  const menu = $(".lp-menu", host);
  $(".lp-btn", host).onclick = (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; host.classList.toggle("open", !menu.hidden); };
  menu.onclick = (e) => {
    const b = e.target.closest("[data-l]");
    if (!b) return;
    menu.hidden = true;
    host.classList.remove("open");
    if (b.dataset.l !== LANG) onPick(b.dataset.l);
  };
}
document.addEventListener("click", () => $$(".langpick.open").forEach((h) => { h.classList.remove("open"); $(".lp-menu", h).hidden = true; }));

// ---------- date picker ----------
// Native date inputs look different in every browser; these become buttons that open our own calendar.
const pad2 = (n) => String(n).padStart(2, "0");
const toIso = (d) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
const fromIso = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const todayIso = () => toIso(new Date());
const dowMon = (d) => (d.getDay() + 6) % 7;
const fmtLong = (iso) => `${fmtDay(iso)}, ${WD()[dowMon(fromIso(iso))].toLowerCase()}`;

function monthTitle(y, m) {
  let s = new Intl.DateTimeFormat(LOCALE[LANG], { month: "long", year: "numeric" }).format(new Date(y, m, 1));
  s = s.replace(/\s?(г\.|р\.)$/, "");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function enhanceDates(root = document) {
  $$('input[type="date"]', root).forEach((input) => {
    input.type = "hidden"; // keeps the ISO value for the code that reads .value
    input.dataset.dp = "1";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "dp-btn";
    input.after(btn);
    input._dpSync = () => {
      btn.innerHTML = input.value ? `<svg class="i" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>${esc(fmtLong(input.value))}`
        : `<span class="ph">${t("Выбери дату")}</span>`;
    };
    input._dpSync();
    btn.onclick = (e) => { e.preventDefault(); e.stopPropagation(); openDatePicker(input, btn); };
  });
}

function closeDatePicker() {
  const dp = $(".dp");
  if (dp) { dp._cleanup?.(); dp.remove(); }
  $$(".dp-btn.active").forEach((b) => b.classList.remove("active"));
}

function openDatePicker(input, anchor) {
  closeDatePicker();
  const group = input.dataset.range ? $$(`input[data-range="${input.dataset.range}"]`) : [input];
  const idx = group.indexOf(input);
  const start = group[0], end = group[1];
  const min = idx === 1 && start.value && start.value > todayIso() ? start.value : todayIso();
  let view = fromIso(input.value || min);
  view = new Date(view.getFullYear(), view.getMonth(), 1);
  let hover = null;
  anchor.classList.add("active");

  const dp = document.createElement("div");
  dp.className = "dp";
  document.body.append(dp);
  const months = () => (window.innerWidth >= 760 ? 2 : 1);

  function monthHtml(y, m) {
    const first = new Date(y, m, 1);
    const days = new Date(y, m + 1, 0).getDate();
    const lo = start?.value && end ? start.value : null;
    const hi = end?.value && start ? end.value : null;
    const rangeEnd = idx === 1 && hover ? hover : hi;
    let cells = '<span class="dp-pad"></span>'.repeat(dowMon(first));
    for (let d = 1; d <= days; d++) {
      const iso = `${y}-${pad2(m + 1)}-${pad2(d)}`;
      const cls = [
        iso < min ? "off" : "",
        iso === todayIso() ? "today" : "",
        iso === input.value ? "sel" : "",
        lo && iso === lo ? "lo" : "",
        rangeEnd && iso === rangeEnd ? "hi" : "",
        lo && rangeEnd && iso > lo && iso < rangeEnd ? "in" : "",
      ].filter(Boolean).join(" ");
      cells += `<button type="button" class="dp-day ${cls}" data-d="${iso}" ${iso < min ? "disabled" : ""}>${d}</button>`;
    }
    return `<div class="dp-month"><div class="dp-title">${esc(monthTitle(y, m))}</div>
      <div class="dp-grid">${WD().map((w) => `<span class="dp-wd">${w}</span>`).join("")}${cells}</div></div>`;
  }

  function render() {
    const parts = [];
    for (let i = 0; i < months(); i++) {
      const d = new Date(view.getFullYear(), view.getMonth() + i, 1);
      parts.push(monthHtml(d.getFullYear(), d.getMonth()));
    }
    const prevOk = toIso(new Date(view.getFullYear(), view.getMonth(), 0)) >= min;
    const label = group.length > 1 ? (idx === 0 ? t("Начало периода") : t("Конец периода")) : "";
    dp.innerHTML = `<div class="dp-head">${label ? `<span class="dp-label">${label}</span>` : "<span></span>"}
        <div class="dp-nav"><button type="button" class="dp-arrow" data-nav="-1" ${prevOk ? "" : "disabled"} aria-label="‹"><svg class="i" viewBox="0 0 24 24"><path d="m15 18-6-6 6-6"/></svg></button>
        <button type="button" class="dp-arrow" data-nav="1" aria-label="›"><svg class="i" viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"/></svg></button></div></div>
      <div class="dp-months">${parts.join("")}</div>`;
    place();
  }

  function place() {
    if (window.innerWidth < 640) { dp.classList.add("sheet"); dp.style.left = dp.style.top = ""; return; }
    dp.classList.remove("sheet");
    const r = anchor.getBoundingClientRect();
    const w = dp.offsetWidth, h = dp.offsetHeight;
    let left = Math.min(Math.max(12, r.left), window.innerWidth - w - 12);
    let top = r.bottom + 10;
    if (top + h > window.innerHeight - 12 && r.top - h - 10 > 12) top = r.top - h - 10;
    dp.style.left = `${left}px`;
    dp.style.top = `${top}px`;
  }

  function pick(iso) {
    input.value = iso;
    input._dpSync();
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    if (idx === 0 && end) {
      // Keep the range valid, then carry on to choosing the end date.
      if (!end.value || end.value < iso) {
        end.value = toIso(new Date(fromIso(iso).getTime() + 7 * 86400000));
        end._dpSync?.();
        end.dispatchEvent(new Event("input", { bubbles: true }));
      }
      const endBtn = end.nextElementSibling;
      closeDatePicker();
      if (endBtn && endBtn.offsetParent !== null) openDatePicker(end, endBtn);
      return;
    }
    closeDatePicker();
  }

  dp.addEventListener("click", (e) => {
    e.stopPropagation();
    const nav = e.target.closest("[data-nav]");
    if (nav && !nav.disabled) { view = new Date(view.getFullYear(), view.getMonth() + +nav.dataset.nav, 1); render(); return; }
    const day = e.target.closest(".dp-day:not(.off)");
    if (day) pick(day.dataset.d);
  });
  dp.addEventListener("mouseover", (e) => {
    if (idx !== 1) return;
    const day = e.target.closest(".dp-day:not(.off)");
    const next = day ? day.dataset.d : null;
    if (next === hover) return;
    hover = next;
    // Repaint the range band in place; re-rendering would swap the button under the cursor.
    const lo = start.value;
    const hi = hover || end.value;
    $$(".dp-day", dp).forEach((b) => {
      const d = b.dataset.d;
      b.classList.toggle("in", !!lo && !!hi && d > lo && d < hi);
      b.classList.toggle("hi", d === hi);
    });
  });
  const onKey = (e) => { if (e.key === "Escape") closeDatePicker(); };
  const onOutside = (e) => { if (!dp.contains(e.target) && e.target !== anchor) closeDatePicker(); };
  const onResize = () => place();
  document.addEventListener("keydown", onKey);
  document.addEventListener("click", onOutside);
  window.addEventListener("resize", onResize);
  window.addEventListener("scroll", onResize, true);
  dp._cleanup = () => {
    document.removeEventListener("keydown", onKey);
    document.removeEventListener("click", onOutside);
    window.removeEventListener("resize", onResize);
    window.removeEventListener("scroll", onResize, true);
  };
  render();
}

new MutationObserver(() => { if ($('#app input[type="date"]')) enhanceDates(app); }).observe(app, { childList: true, subtree: true });

// ---------- shell ----------
let ME = null;
let PROFILE = null;

// The header keeps only the report time; which sources and channels are live is for admins.
async function loadStatus() {
  try {
    const s = await api("/api/status");
    $("#status").innerHTML = `<span class="pill" title="${t("Время ежедневного отчёта")}">⏰ ${esc(s.report_time)}</span>`;
  } catch { /* status is cosmetic */ }
}

async function servicePills() {
  try {
    const s = await api("/api/status");
    const src = s.source === "demo" ? `<span class="pill demo"><span class="dot"></span>${t("демо-данные")}</span>`
      : s.source === "travelpayouts" ? `<span class="pill on"><span class="dot"></span>Travelpayouts</span>`
        : `<span class="pill"><span class="dot"></span>${t("нет токена API")}</span>`;
    const lc = { ryanair: "Ryanair", wizzair: "Wizz Air" };
    const extras = (s.extra_sources || []).filter((n) => n !== "selftransfer").map((n) => lc[n] || n);
    return `${src}
      <span class="pill${s.google === "serpapi" ? " on" : s.google === "demo" ? " demo" : ""}" title="${t("Проверка рейсов и отелей через Google (SerpApi)")}"><span class="dot"></span>Google${s.google_credits != null ? ` · ${s.google_credits}` : ""}</span>
      ${extras.length ? `<span class="pill on" title="${t("Цены лоукостеров напрямую от авиакомпаний")}"><span class="dot"></span>${extras.join(" · ")}</span>` : ""}
      <span class="pill${s.telegram ? " on" : ""}"><span class="dot"></span>Telegram</span>`;
  } catch { return ""; }
}

const homeName = () => names.get(PROFILE?.home)?.name || PROFILE?.home || "YWG";

function applyStaticText() {
  document.documentElement.lang = LANG;
  document.title = t("F4C · Flights 4 Cheap");
  $$("[data-t]").forEach((el) => { el.textContent = t(el.dataset.t); });
  $$("[data-t-title]").forEach((el) => { el.title = t(el.dataset.tTitle); });
  langPicker($("#lang"), setLanguage);
  const small = $(".brand small");
  if (small) small.textContent = t("из {home}", { home: PROFILE?.home || "YWG" });
  const um = $("#usermenu");
  if (um && ME) {
    um.innerHTML = `<button class="avatar-btn${avatarUrl() ? " has-photo" : ""}" id="umb" title="${esc(ME.email || ME.name)}">${avatarUrl() ? `<img src="${avatarUrl()}" alt="">` : esc((ME.name || ME.email || "?")[0].toUpperCase())}</button>
      <div class="menu" id="umm" hidden>
        <div class="menu-head"><b>${esc(ME.name || "")}</b><span>${esc(ME.email || "")}</span></div>
        <a href="#/profile">${t("Профиль")}</a><a href="#/stats">${t("Статистика")}</a><a href="#/account">${t("Аккаунт")}</a>${ME.is_admin ? `<a href="#/admin">${t("Админка")}</a>` : ""}
        <button id="logout">${t("Выйти")}</button></div>`;
    $("#umb").onclick = (e) => { e.stopPropagation(); $("#umm").hidden = !$("#umm").hidden; };
    $("#logout").onclick = async () => { await api("/api/auth/logout", { method: "POST" }).catch(() => {}); ME = null; location.hash = "#/login"; boot(); };
  }
}
document.addEventListener("click", () => { const m = $("#umm"); if (m) m.hidden = true; });

async function setLanguage(lang) {
  LANG = LANGS.includes(lang) ? lang : "ru";
  store.set("f4c.lang", LANG);
  countries = new Map();  // place names come back in the new language
  names.clear();
  applyStaticText();
  loadStatus();
  route();
  // Reports and Telegram messages follow the language saved in the profile.
  try {
    const pr = await api("/api/profile");
    if (pr.lang !== LANG) PROFILE = await api("/api/profile", { method: "PUT", body: { ...pr, lang: LANG } });
  } catch { /* the UI still switches */ }
}

async function syncTimezone() {
  // Reports go out at the user's local time; follow the browser unless they picked a zone by hand.
  let tz = "";
  try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone; } catch { return; }
  if (!PROFILE || !PROFILE.timezone_auto || !tz || tz === PROFILE.timezone) return;
  try { PROFILE = await api("/api/profile", { method: "PUT", body: { ...PROFILE, timezone: tz } }); } catch { /* keep the old zone */ }
}

function route() {
  const h = location.hash.replace(/^#\/?/, "").split("?")[0];
  const [page, id, sub] = h.split("/");
  $(".drawer")?.remove();
  $(".drawer-bg")?.remove();
  closeDatePicker();
  document.body.style.overflow = "";
  window.scrollTo(0, 0);
  if (!ME) return page === "register" ? pageRegister() : pageLogin();
  if (page === "login" || page === "register") { location.hash = "#/search"; return; }
  if (PROFILE && PROFILE.onboarded === false && page !== "welcome") { location.hash = "#/welcome"; return; }
  document.body.classList.remove("auth-mode");
  $$(".nav a").forEach((a) => a.classList.toggle("active", a.dataset.nav === (page || "search")));
  const fail = (e) => { app.innerHTML = `<div class="wrap"><div class="alert">⚠️ ${esc(e.message)}</div></div>`; };
  if (page === "welcome") return PROFILE?.onboarded === false ? pageWelcome().catch(fail) : (location.hash = "#/search");
  if (page === "watches" && id === "new") return pageEditor(null).catch(fail);
  if (page === "watches" && id && sub === "edit") return pageEditor(+id).catch(fail);
  if (page === "watches" && id) return pageWatch(+id).catch(fail);
  if (page === "watches") return pageWatches().catch(fail);
  if (page === "reports") return pageReports().catch(fail);
  if (page === "dates") { location.hash = "#/search"; return; }  // merged into Search (flexible dates)
  if (page === "explore") return pageExplore();
  if (page === "plan") return pagePlan();
  if (page === "tours") return pageTours();
  if (page === "stays") return pageStays();
  if (page === "stats") return pageStats().catch(fail);
  if (page === "profile") return pageProfile().catch(fail);
  if (page === "account") return pageAccount().catch(fail);
  if (page === "admin") return pageAdmin().catch(fail);
  return pageSearch();
}

async function boot() {
  let me = null;
  try { me = await api("/api/auth/me"); } catch { me = null; }
  ME = me && !me.mfa_pending ? me.user : null;
  PROFILE = ME ? me.profile : null;
  if (me?.mfa_pending && !location.hash.includes("mfa")) location.hash = "#/login?mfa=1";
  const stored = store.get("f4c.lang", null);
  LANG = LANGS.includes(stored) ? stored : (PROFILE?.lang || (navigator.language || "ru").slice(0, 2).replace("ua", "uk"));
  if (!LANGS.includes(LANG)) LANG = "en";
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});  // install + push
  if (ME) {
    document.body.classList.remove("auth-mode");
    await syncTimezone();
    await resolveNames([PROFILE.home]);
    loadStatus();
  }
  applyStaticText();
  route();
}

async function init() {
  try { DICT = await (await fetch(`/static/i18n.json?v=${window.F4C_V || ""}`)).json(); } catch { /* falls back to Russian */ }
  window.addEventListener("hashchange", route);
  boot();
}

init();
