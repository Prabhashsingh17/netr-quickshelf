const $ = (id) => document.getElementById(id);
const SVG_NS = "http://www.w3.org/2000/svg";
const dashboardState = { controller: null, requestId: 0, data: null, sort: { key: "current", direction: -1 } };
const numberFormat = new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 });
const dateFormat = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short" });

function percent(value) {
  return value == null || !Number.isFinite(Number(value)) ? "—" : `${Number(value).toFixed(2)}%`;
}

function coverageRate(period) {
  return period && period.expected > 0 ? (period.measured / period.expected) * 100 : null;
}

function percentagePoints(current, prior) {
  return current == null || prior == null ? null : Number((current - prior).toFixed(2));
}

function displayChange(change, directionMatters = true) {
  if (change == null) return { text: "Change unavailable", tone: "neutral" };
  const magnitude = `${Math.abs(change).toFixed(2)} pp`;
  if (change === 0) return { text: `No change · ${magnitude}`, tone: "neutral" };
  const positive = change > 0;
  return {
    text: `${positive ? "▲" : "▼"} ${magnitude}`,
    tone: directionMatters ? (positive ? "positive" : "negative") : "neutral"
  };
}

function formatDate(value) {
  if (!value) return "—";
  const [year, month, day] = value.split("-").map(Number);
  return dateFormat.format(new Date(year, month - 1, day));
}

function formatRange(period) {
  if (!period || !period.span || !period.span.length) return "Dates unavailable";
  return period.span.length > 1
    ? `${formatDate(period.span[0])} – ${formatDate(period.span[1])}`
    : formatDate(period.span[0]);
}

function setOptions(select, options, placeholder, valueOf, labelOf) {
  const previous = select.value;
  const placeholderOption = new Option(placeholder, "");
  const next = [placeholderOption, ...options.map((item) => new Option(labelOf(item), valueOf(item)))];
  select.replaceChildren(...next);
  select.value = options.some((item) => valueOf(item) === previous) ? previous : "";
}

function createSvg(tag, attributes = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  return node;
}

function setCoverageStatus(current) {
  const status = $("coverage-status");
  status.classList.remove("is-warning", "is-error");
  const measured = current.measured;
  const expected = current.expected;
  const complete = current.complete;
  const partial = measured < expected || complete < expected || current.conflicts > 0;
  if (expected === 0) {
    status.classList.add("is-warning");
    status.lastElementChild.textContent = "No searches in this scope";
    return;
  }
  status.classList.toggle("is-warning", partial);
  status.lastElementChild.textContent = `${numberFormat.format(measured)} / ${numberFormat.format(expected)} first screens measured${partial ? " · Incomplete" : ""}`;
}

function renderMetrics(current, prior) {
  const metrics = [
    { key: "organic", current: current.organic, previous: prior && prior.organic, note: "Share of observed organic first-screen slots", improves: true },
    { key: "ads", current: current.ads, previous: prior && prior.ads, note: "Share of observed sponsored first-screen slots", improves: true },
    { key: "stock", current: current.stock, previous: prior && prior.stock, note: `${numberFormat.format(current.stock_samples)} consistent product/store/day samples`, improves: true },
    { key: "coverage", current: coverageRate(current), previous: prior ? coverageRate(prior) : null, note: `${numberFormat.format(current.measured)} measured / ${numberFormat.format(current.expected)} expected first screens`, improves: true }
  ];

  for (const metric of metrics) {
    const card = document.querySelector(`[data-metric="${metric.key}"]`);
    const change = percentagePoints(metric.current, metric.previous);
    const changeText = displayChange(change, metric.improves);
    card.querySelector(".metric-value").textContent = percent(metric.current);
    card.querySelector(".metric-prior").textContent = `Prior ${percent(metric.previous)}`;
    const changeNode = card.querySelector(".metric-change");
    changeNode.textContent = changeText.text;
    changeNode.classList.remove("positive", "negative", "neutral");
    changeNode.classList.add(changeText.tone);
    card.querySelector(".metric-note").textContent = metric.note;
  }
}

function addInsight(list, text, tone = "") {
  const item = document.createElement("li");
  item.className = `insight-item${tone ? ` ${tone}` : ""}`;
  const mark = document.createElement("span");
  mark.className = "insight-mark";
  mark.setAttribute("aria-hidden", "true");
  const message = document.createElement("span");
  message.textContent = text;
  item.append(mark, message);
  list.append(item);
}

function keywordChanges(breakdown) {
  return Object.entries(breakdown).map(([keyword, result]) => ({
    keyword,
    current: result.current.organic,
    prior: result.prior && result.prior.organic,
    change: percentagePoints(result.current.organic, result.prior && result.prior.organic)
  })).filter((row) => row.change != null);
}

function competitorChanges(current, prior) {
  if (!prior || !current.rivals || !prior.rivals) return [];
  return Object.keys(current.rivals).filter((brand) => brand !== "Peakfuel")
    .map((brand) => ({
      brand,
      change: percentagePoints(current.rivals[brand], prior.rivals[brand])
    })).filter((row) => row.change != null);
}

function renderInsights(data) {
  const list = $("insights");
  list.replaceChildren();
  const { current, prior } = data;
  const overallChange = percentagePoints(current.organic, prior && prior.organic);
  if (overallChange == null) {
    addInsight(list, current.measured ? "Organic visibility comparison is unavailable for this period." : "No organic visibility observations are available in this scope.", "warning");
  } else if (overallChange === 0) {
    addInsight(list, "Organic visibility was unchanged from the previous period.");
  } else {
    addInsight(list, `Peakfuel organic visibility ${overallChange > 0 ? "increased" : "decreased"} by ${Math.abs(overallChange).toFixed(2)} percentage points versus the previous period.`, overallChange > 0 ? "positive" : "negative");
  }

  const changes = keywordChanges(data.breakdown);
  const decline = changes.filter((item) => item.change < 0).sort((a, b) => a.change - b.change)[0];
  const gain = changes.filter((item) => item.change > 0).sort((a, b) => b.change - a.change)[0];
  if (decline) addInsight(list, `Largest keyword decline: ${decline.keyword}, down ${Math.abs(decline.change).toFixed(2)} pp.`, "negative");
  if (gain && (!decline || gain.keyword !== decline.keyword)) addInsight(list, `Largest keyword increase: ${gain.keyword}, up ${gain.change.toFixed(2)} pp.`, "positive");

  const rivals = competitorChanges(current, prior).sort((a, b) => b.change - a.change);
  const topRivalGain = rivals.find((item) => item.change > 0);
  const topRivalLoss = [...rivals].reverse().find((item) => item.change < 0);
  if (topRivalGain) addInsight(list, `Largest competitor organic-share gain: ${topRivalGain.brand}, up ${topRivalGain.change.toFixed(2)} pp.`);
  if (topRivalLoss) addInsight(list, `Largest competitor organic-share decline: ${topRivalLoss.brand}, down ${Math.abs(topRivalLoss.change).toFixed(2)} pp.`);

  if (current.alerts && current.alerts.length) {
    const alert = current.alerts[0];
    addInsight(list, `Stock issue observed: ${alert.item} at ${alert.store}, ${alert.days} out-of-stock observation${alert.days === 1 ? "" : "s"}.`, "warning");
  } else if (!current.stock_samples) {
    addInsight(list, "Stockout status is unavailable because no consistent stock observations were measured.", "warning");
  } else {
    addInsight(list, "No out-of-stock observations were recorded among consistent Peakfuel stock samples.");
  }

  if (current.measured < current.expected || current.complete < current.expected) {
    addInsight(list, `${numberFormat.format(current.expected - current.measured)} expected first screen${current.expected - current.measured === 1 ? " is" : "s are"} missing; ${numberFormat.format(current.expected - current.complete)} search${current.expected - current.complete === 1 ? " is" : "es are"} not complete.`, "warning");
  }
  if (current.conflicts > 0) addInsight(list, `${numberFormat.format(current.conflicts)} conflicting stock observation${current.conflicts === 1 ? " was" : "s were"} excluded from stock availability.`, "warning");
  if (data.aliases && Object.keys(data.aliases).length) {
    addInsight(list, `${numberFormat.format(Object.keys(data.aliases).length)} duplicate store ID${Object.keys(data.aliases).length === 1 ? " was" : "s were"} merged after matching observed listings.`);
  }
  if (!list.childElementCount) addInsight(list, "No additional changes are available in this scope.");
}

function addLegend(label, kind) {
  const item = document.createElement("span");
  item.className = "legend-item";
  const swatch = document.createElement("span");
  swatch.className = `legend-swatch${kind === "ads" ? " ads" : ""}`;
  swatch.setAttribute("aria-hidden", "true");
  const text = document.createElement("span");
  text.textContent = label;
  item.append(swatch, text);
  $("trend-legend").append(item);
}

function renderTrend(dates, organic, ads) {
  const wrapper = $("trend-chart");
  wrapper.replaceChildren();
  $("trend-legend").replaceChildren();
  const hasOrganic = Array.isArray(organic) && organic.some((value) => value != null);
  const hasAds = Array.isArray(ads) && ads.some((value) => value != null);
  if (!hasOrganic && !hasAds) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No visibility observations are available for this scope.";
    wrapper.append(empty);
    return;
  }

  if (hasOrganic) addLegend("Organic visibility", "organic");
  if (hasAds) addLegend("Sponsored visibility", "ads");

  const width = 1060;
  const height = 270;
  const left = 54;
  const right = 1037;
  const top = 14;
  const bottom = 216;
  const x = (index) => left + (dates.length <= 1 ? 0 : (index * (right - left)) / (dates.length - 1));
  const y = (value) => bottom - (Number(value) / 100) * (bottom - top);
  const seriesNames = [hasOrganic ? "organic" : "", hasAds ? "sponsored" : ""].filter(Boolean).join(" and ");
  const chart = createSvg("svg", { viewBox: `0 0 ${width} ${height}`, class: "trend-svg", role: "img", "aria-label": `Daily ${seriesNames} visibility percentages. Missing observations are shown as gaps.` });

  for (const tick of [0, 25, 50, 75, 100]) {
    const tickY = y(tick);
    chart.append(createSvg("line", { x1: left, y1: tickY, x2: right, y2: tickY, class: "chart-gridline" }));
    const label = createSvg("text", { x: left - 10, y: tickY + 3, "text-anchor": "end", class: "chart-axis-label" });
    label.textContent = `${tick}%`;
    chart.append(label);
  }

  function drawSeries(values, kind, label) {
    if (!Array.isArray(values)) return;
    let segment = [];
    const flush = () => {
      if (segment.length > 1) {
        const path = createSvg("path", {
          d: segment.map((point, index) => `${index ? "L" : "M"} ${point.x} ${point.y}`).join(" "),
          class: kind === "ads" ? "chart-line-ads" : "chart-line-organic",
          "aria-hidden": "true"
        });
        chart.append(path);
      }
      segment = [];
    };

    values.forEach((value, index) => {
      if (value == null || !Number.isFinite(Number(value))) {
        flush();
        return;
      }
      const point = { x: x(index), y: y(value) };
      segment.push(point);
      const circle = createSvg("circle", {
        cx: point.x, cy: point.y, r: 3.5,
        class: kind === "ads" ? "chart-point-ads" : "chart-point-organic",
        tabindex: 0,
        "aria-label": `${formatDate(dates[index])}: ${label} ${percent(value)}`
      });
      const title = createSvg("title");
      title.textContent = `${formatDate(dates[index])} · ${label}: ${percent(value)}`;
      circle.append(title);
      chart.append(circle);
    });
    flush();
  }

  drawSeries(organic, "organic", "Organic");
  if (hasAds) drawSeries(ads, "ads", "Sponsored");
  dates.forEach((date, index) => {
    const label = createSvg("text", {
      x: x(index), y: 242, "text-anchor": "middle", class: "chart-date-label"
    });
    label.textContent = formatDate(date);
    chart.append(label);
  });
  wrapper.append(chart);
}

function renderCompetitors(rivals) {
  const container = $("competitor-chart");
  container.replaceChildren();
  const ranked = Object.entries(rivals || {}).filter(([, value]) => value != null)
    .sort((a, b) => b[1] - a[1]);
  if (!ranked.length) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No measured organic competitor shares in this scope.";
    container.append(empty);
    return;
  }
  const maximum = Math.max(...ranked.map(([, value]) => value));
  for (const [brand, value] of ranked) {
    const row = document.createElement("div");
    row.className = `competitor-row${brand === "Peakfuel" ? " is-peakfuel" : ""}`;
    row.setAttribute("aria-label", `${brand}: ${percent(value)} organic visibility`);
    const name = document.createElement("span");
    name.className = "competitor-name";
    name.textContent = brand;
    const track = document.createElement("span");
    track.className = "bar-track";
    track.setAttribute("aria-hidden", "true");
    const fill = document.createElement("span");
    fill.className = "bar-fill";
    fill.style.width = `${maximum > 0 ? (value / maximum) * 100 : 0}%`;
    track.append(fill);
    const share = document.createElement("span");
    share.className = "competitor-value";
    share.textContent = percent(value);
    row.append(name, track, share);
    container.append(row);
  }
}

function tableRows(data) {
  return Object.entries(data.breakdown || {}).map(([keyword, result]) => {
    const current = result.current;
    const previous = result.prior;
    const change = percentagePoints(current.organic, previous && previous.organic);
    return {
      keyword,
      current: current.organic,
      previous: previous && previous.organic,
      change,
      coverage: current.expected ? current.measured / current.expected : null,
      measured: current.measured,
      expected: current.expected
    };
  });
}

function renderKeywordTable(data) {
  const body = $("keyword-rows");
  body.replaceChildren();
  const rows = tableRows(data);
  if (!rows.length) {
    const row = body.insertRow();
    const cell = row.insertCell();
    cell.colSpan = 6;
    cell.className = "empty-state";
    cell.textContent = "No keyword observations are available in this scope.";
    return;
  }
  const { key, direction } = dashboardState.sort;
  rows.sort((a, b) => {
    const first = a[key];
    const second = b[key];
    if (first == null && second != null) return 1;
    if (second == null && first != null) return -1;
    if (first == null && second == null) return a.keyword.localeCompare(b.keyword);
    const comparison = typeof first === "string" ? first.localeCompare(second) : first - second;
    return comparison * direction;
  });
  const majorDecline = rows.filter((row) => row.change != null && row.change < 0)
    .sort((a, b) => a.change - b.change)[0];

  for (const item of rows) {
    const row = body.insertRow();
    if (majorDecline && majorDecline.keyword === item.keyword) row.className = "major-decline";
    const keyword = row.insertCell();
    keyword.className = "keyword-cell";
    keyword.textContent = item.keyword;
    row.insertCell().textContent = percent(item.previous);
    row.insertCell().textContent = percent(item.current);
    const changeCell = row.insertCell();
    const change = displayChange(item.change);
    changeCell.textContent = item.change == null ? "—" : `${item.change > 0 ? "+" : item.change < 0 ? "−" : ""}${Math.abs(item.change).toFixed(2)} pp`;
    if (item.change != null) changeCell.className = item.change > 0 ? "delta-positive" : item.change < 0 ? "delta-negative" : "";
    const coverageCell = row.insertCell();
    coverageCell.textContent = `${numberFormat.format(item.measured)} / ${numberFormat.format(item.expected)}`;
    coverageCell.title = item.coverage == null ? "No expected searches in this scope" : `${percent(item.coverage * 100)} measured`;
    const trendCell = row.insertCell();
    const chip = document.createElement("span");
    chip.className = `trend-chip ${item.change == null ? "unknown" : item.change > 0 ? "up" : item.change < 0 ? "down" : "flat"}`;
    chip.textContent = item.change == null ? "Unmeasured" : item.change > 0 ? "Improving" : item.change < 0 ? "Declining" : "No change";
    trendCell.append(chip);
    row.setAttribute("aria-label", `${item.keyword}, previous ${percent(item.previous)}, current ${percent(item.current)}, ${change.text}, coverage ${coverageCell.textContent}`);
  }

  for (const button of document.querySelectorAll(".sort-button")) {
    const active = button.dataset.sort === key;
    button.querySelector("span").textContent = active ? (direction === 1 ? "↑" : "↓") : "";
    button.setAttribute("aria-pressed", String(active));
    button.closest("th").setAttribute("aria-sort", active ? (direction === 1 ? "ascending" : "descending") : "none");
  }
}

function renderInventory(alerts, stockSamples) {
  const list = $("inventory-alerts");
  list.replaceChildren();
  if (!alerts || !alerts.length) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = stockSamples
      ? "No out-of-stock observations among consistent Peakfuel stock samples."
      : "No consistent stock observations are available in this scope.";
    list.append(empty);
    return;
  }
  for (const alert of alerts) {
    const row = document.createElement("div");
    row.className = "inventory-row";
    const info = document.createElement("div");
    const item = document.createElement("div");
    item.className = "inventory-item-name";
    item.textContent = alert.item;
    const store = document.createElement("div");
    store.className = "inventory-store-name";
    store.textContent = alert.store;
    info.append(item, store);
    const severity = document.createElement("span");
    const level = alert.days >= 4 ? "high" : alert.days >= 2 ? "medium" : "low";
    severity.className = `severity ${level}`;
    severity.textContent = `${numberFormat.format(alert.days)} observed day${alert.days === 1 ? "" : "s"} out`;
    row.append(info, severity);
    list.append(row);
  }
}

function renderQuality(current, aliases) {
  const values = [
    current.expected,
    current.measured,
    current.complete,
    Math.max(0, current.expected - current.measured),
    current.conflicts,
    Object.keys(aliases || {}).length
  ];
  for (const [index, node] of [...$("quality-stats").querySelectorAll("dd")].entries()) {
    node.textContent = numberFormat.format(values[index]);
  }
}

function renderDashboard(data) {
  dashboardState.data = data;
  $("report-range").textContent = formatRange(data.current);
  setCoverageStatus(data.current);
  renderMetrics(data.current, data.prior);
  renderInsights(data);
  renderTrend(data.trendDates || [], data.trend || [], data.adsTrend || []);
  renderCompetitors(data.current.rivals);
  renderKeywordTable(data);
  renderInventory(data.current.alerts, data.current.stock_samples);
  renderQuality(data.current, data.aliases);
}

async function loadDashboard() {
  if (dashboardState.controller) dashboardState.controller.abort();
  const controller = new AbortController();
  dashboardState.controller = controller;
  const requestId = ++dashboardState.requestId;
  const params = new URLSearchParams({
    area: $("city-filter").value,
    store_id: $("store-filter").value,
    keyword: $("keyword-filter").value
  });
  const refresh = $("refresh");
  refresh.disabled = true;
  refresh.setAttribute("aria-busy", "true");
  try {
    const response = await fetch(`/api?${params}`, { signal: controller.signal, headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`Dashboard request failed (${response.status}).`);
    const data = await response.json();
    if (requestId !== dashboardState.requestId) return;
    setOptions($("city-filter"), data.cities || data.areas || [], "All cities", (value) => value, (value) => value);
    setOptions($("store-filter"), data.stores || [], "All stores", (store) => store.id, (store) => `${store.name} · ${store.city}`);
    setOptions($("keyword-filter"), data.keywords || [], "All keywords", (value) => value, (value) => value);
    renderDashboard(data);
  } catch (error) {
    if (error.name === "AbortError" || requestId !== dashboardState.requestId) return;
    const status = $("coverage-status");
    status.classList.remove("is-warning");
    status.classList.add("is-error");
    status.lastElementChild.textContent = "Dashboard data unavailable";
    $("insights").replaceChildren();
    addInsight($("insights"), "The report could not be loaded. Check the server connection and refresh the report.", "warning");
  } finally {
    if (requestId === dashboardState.requestId) {
      refresh.disabled = false;
      refresh.removeAttribute("aria-busy");
    }
  }
}

function renderQuestionScope(filters, evidence) {
  if (!filters) return "Question scope could not be determined.";
  const stores = dashboardState.data && dashboardState.data.stores ? dashboardState.data.stores : [];
  const areaStore = stores.find((store) => store.id === filters.area);
  const selectedStore = stores.find((store) => store.id === filters.store_id);
  let location = areaStore ? `${areaStore.name} (${areaStore.city})` : filters.area || "All stores";
  if (selectedStore && filters.store_id !== filters.area) {
    location = location === "All stores" ? `${selectedStore.name} (${selectedStore.city})` : `${location} · ${selectedStore.name}`;
  }
  const selections = [
    filters.brand || "Peakfuel",
    filters.keyword || "All keywords",
    location,
    filters.period || "Period unavailable"
  ];
  const current = evidence && evidence.current;
  return `Question scope: ${selections.join(" · ")}${current && current.span ? ` · ${formatRange(current)}` : ""}`;
}

function addChatMessage({ role, text, filters, evidence, loading = false, error = false }) {
  const message = document.createElement("div");
  message.className = `chat-message ${role === "user" ? "user-message" : "assistant-message"}`;
  const avatar = document.createElement("span");
  avatar.className = "message-avatar";
  avatar.setAttribute("aria-hidden", "true");
  avatar.textContent = role === "user" ? "Y" : "P";
  const content = document.createElement("div");
  content.className = "message-content";
  const label = document.createElement("span");
  label.className = "message-label";
  label.textContent = role === "user" ? "You" : error ? "Unable to answer" : "Peakfuel assistant";
  const paragraph = document.createElement("p");
  paragraph.textContent = text;
  if (error) paragraph.style.color = "#a3443e";
  content.append(label, paragraph);

  if (loading) {
    const dots = document.createElement("span");
    dots.className = "loading-dots";
    dots.setAttribute("aria-label", "Loading response");
    for (let index = 0; index < 3; index += 1) dots.append(document.createElement("span"));
    content.append(dots);
  }
  if (role === "assistant" && filters && filters.metric !== "unsupported") {
    const scope = document.createElement("p");
    scope.className = "message-scope";
    scope.textContent = renderQuestionScope(filters, evidence);
    content.append(scope);
  }
  if (role === "assistant" && evidence && Object.keys(evidence).length) {
    const details = document.createElement("details");
    details.className = "evidence-details";
    const summary = document.createElement("summary");
    summary.textContent = "View supporting evidence";
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(evidence, null, 2);
    details.append(summary, pre);
    content.append(details);
  }
  message.append(avatar, content);
  $("conversation").append(message);
  message.scrollIntoView({ block: "nearest", behavior: "smooth" });
  return message;
}

function setAssistantMode(mode) {
  const badge = $("assistant-mode");
  badge.classList.remove("mode-ai", "mode-offline");
  if (mode === "Gemini AI") {
    badge.textContent = "Gemini AI mode · filters interpreted";
    badge.classList.add("mode-ai");
  } else if (mode === "AI") {
    badge.textContent = "OpenAI mode · filters interpreted";
    badge.classList.add("mode-ai");
  } else if (mode === "Offline keywords") {
    badge.textContent = "Offline keyword mode";
    badge.classList.add("mode-offline");
  } else {
    badge.textContent = mode;
  }
}

async function askQuestion(question) {
  const submit = $("ask-button");
  const suggestions = document.querySelectorAll(".suggestion");
  submit.disabled = true;
  suggestions.forEach((button) => { button.disabled = true; });
  addChatMessage({ role: "user", text: question });
  const pending = addChatMessage({ role: "assistant", text: "Checking the available observations…", loading: true });
  try {
    const response = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ question })
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || `The question could not be answered (${response.status}).`);
    pending.remove();
    setAssistantMode(result.mode);
    addChatMessage({
      role: "assistant",
      text: result.answer || "No answer was returned.",
      filters: result.filters,
      evidence: result.evidence
    });
  } catch (error) {
    pending.remove();
    setAssistantMode("Response unavailable");
    addChatMessage({ role: "assistant", text: error.message || "The assistant is unavailable. Please try again.", error: true });
  } finally {
    submit.disabled = false;
    suggestions.forEach((button) => { button.disabled = false; });
    $("question").focus();
  }
}

for (const selectId of ["city-filter", "store-filter", "keyword-filter"]) {
  $(selectId).addEventListener("change", loadDashboard);
}
$("refresh").addEventListener("click", loadDashboard);
$("reset-filters").addEventListener("click", () => {
  $("city-filter").value = "";
  $("store-filter").value = "";
  $("keyword-filter").value = "";
  loadDashboard();
});

document.querySelectorAll(".sort-button").forEach((button) => {
  button.addEventListener("click", () => {
    const key = button.dataset.sort;
    if (dashboardState.sort.key === key) dashboardState.sort.direction *= -1;
    else dashboardState.sort = { key, direction: key === "keyword" ? 1 : -1 };
    if (dashboardState.data) renderKeywordTable(dashboardState.data);
  });
});

$("question-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("question");
  const question = input.value.trim();
  if (!question || question.length > 500) return;
  input.value = "";
  askQuestion(question);
});

document.querySelectorAll(".suggestion").forEach((button) => {
  button.addEventListener("click", () => {
    $("question").value = button.dataset.question;
    $("question-form").requestSubmit();
  });
});

loadDashboard();
