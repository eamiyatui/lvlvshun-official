const usageAuthView = document.querySelector("#usage-auth-view");
const usageAuthForm = document.querySelector("#usage-auth-form");
const usagePassword = document.querySelector("#usage-password");
const usageSubmit = document.querySelector("#usage-submit");
const usageAuthStatus = document.querySelector("#usage-auth-status");
const usageResults = document.querySelector("#usage-results");
const usageRefresh = document.querySelector("#usage-refresh");
const usageGenerated = document.querySelector("#usage-generated");
const usageMetrics = document.querySelector("#usage-metrics");
const usageDeviceBody = document.querySelector("#usage-device-body");
const usageDailyBody = document.querySelector("#usage-daily-body");
const usageVersionBody = document.querySelector("#usage-version-body");
const usageWeb3DMetrics = document.querySelector("#usage-web3d-metrics");
const usageWeb3DRule = document.querySelector("#usage-web3d-rule");
const usageWeb3DStatus = document.querySelector("#usage-web3d-status");
const usageWeb3DLast = document.querySelector("#usage-web3d-last");
const usageWeb3DDailyBody = document.querySelector("#usage-web3d-daily-body");
const usageWeb3DVisitorsBody = document.querySelector("#usage-web3d-visitors-body");
const usageWeb3DVisitorSummary = document.querySelector("#usage-web3d-visitor-summary");
let usageSessionPassword = "";

function formatCount(value) {
  const number = Number(value);
  return Number.isFinite(number) ? number.toLocaleString("zh-CN") : "—";
}

function addMetric(label, value, target = usageMetrics) {
  const item = document.createElement("div");
  const caption = document.createElement("span");
  const number = document.createElement("strong");
  item.className = "usage-metric";
  caption.textContent = label;
  number.textContent = value === null || value === undefined
    ? "—" : formatCount(value);
  item.append(caption, number);
  target.appendChild(item);
}

function renderWeb3DVisits(visits) {
  usageWeb3DMetrics.replaceChildren();
  usageWeb3DDailyBody.replaceChildren();
  usageWeb3DVisitorsBody.replaceChildren();
  const available = visits?.available === true;
  usageWeb3DRule.textContent = visits?.counting_rule
    || "统计网页访问与匿名浏览器访客，不代表人数或物理电脑；与客户端启动次数分开。";
  usageWeb3DStatus.textContent = available
    ? (visits.status_message || "最近 30 天的网页访问记录。")
    : "暂时无法读取 3D 网页访问记录，请稍后刷新。";
  usageWeb3DStatus.classList.toggle("is-warning", !available);
  [["今日访问", "today"], ["近 7 天访问", "last_7_days"], ["近 30 天访问", "last_30_days"],
    ["今日匿名访客", "today_visitors"], ["近 7 天匿名访客", "last_7_days_visitors"], ["近 30 天匿名访客", "last_30_days_visitors"]]
    .forEach(([label, key]) => addMetric(label, available ? visits[key] : null, usageWeb3DMetrics));
  usageWeb3DLast.textContent = available && visits.last_visit_at
    ? `最近一次访问：${new Date(visits.last_visit_at).toLocaleString("zh-CN", {hour12: false, timeZone: "Asia/Shanghai"})}（北京时间）`
    : (available ? "暂无已记录的访问。" : "");
  const daily = available && Array.isArray(visits.daily_30d) ? visits.daily_30d : [];
  if (daily.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    row.className = "usage-empty-row";
    cell.colSpan = 3;
    cell.textContent = available ? "暂无记录" : "记录暂不可用";
    row.appendChild(cell);
    usageWeb3DDailyBody.appendChild(row);
  }
  daily.slice(0, 30).forEach((entry) => {
    const row = document.createElement("tr");
    const day = document.createElement("td");
    const count = document.createElement("td");
    const visitors = document.createElement("td");
    day.textContent = String(entry.date || "—");
    count.textContent = formatCount(entry.visits);
    visitors.textContent = formatCount(entry.visitors);
    row.append(day, count, visitors);
    usageWeb3DDailyBody.appendChild(row);
  });
  const visitors = available && Array.isArray(visits.visitors) ? visits.visitors.slice(0, 100) : [];
  usageWeb3DVisitorSummary.textContent = available
    ? `近 90 天共 ${formatCount(visits.visitor_count_90d)} 个匿名浏览器访客，显示最近 ${visitors.length} 个。编号不代表真实电脑名称。`
    : "";
  if (visitors.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 6;
    cell.textContent = available ? "暂无匿名访客记录" : "记录暂不可用";
    row.className = "usage-empty-row";
    row.appendChild(cell);
    usageWeb3DVisitorsBody.appendChild(row);
  }
  const types = {desktop: "电脑浏览器", mobile: "手机浏览器", tablet: "平板浏览器", unknown: "未识别"};
  const familyLabel = (family) => family === "Unknown" ? "未识别" : family === "Other" ? "其他" : (family || "未识别");
  const visitTime = (value) => {
    const date = new Date(value);
    return value && Number.isFinite(date.getTime())
      ? date.toLocaleString("zh-CN", {hour12: false, timeZone: "Asia/Shanghai"}) : "未提供";
  };
  visitors.forEach((visitor) => {
    const row = document.createElement("tr");
    const values = [visitor.device_code || "—", types[visitor.device_type] || "未识别",
      `${familyLabel(visitor.os_family)} / ${familyLabel(visitor.browser_family)}`,
      visitTime(visitor.first_seen_at), visitTime(visitor.last_seen_at), formatCount(visitor.visits_90d)];
    values.forEach((value) => {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.appendChild(cell);
    });
    usageWeb3DVisitorsBody.appendChild(row);
  });
}

function renderTableRows(target, rows, firstKey) {
  target.replaceChildren();
  if (!Array.isArray(rows) || rows.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    row.className = "usage-empty-row";
    cell.colSpan = 3;
    cell.textContent = "暂无记录";
    row.appendChild(cell);
    target.appendChild(row);
    return;
  }
  rows.forEach((entry) => {
    const row = document.createElement("tr");
    const name = document.createElement("td");
    const installations = document.createElement("td");
    const launches = document.createElement("td");
    name.textContent = String(entry[firstKey] || "—");
    installations.textContent = formatCount(entry.active_installations);
    launches.textContent = formatCount(entry.launches);
    row.append(name, installations, launches);
    target.appendChild(row);
  });
}

function formatTimestamp(value) {
  const timestamp = new Date(value);
  return Number.isNaN(timestamp.getTime())
    ? "未提供"
    : timestamp.toLocaleString("zh-CN", {hour12: false});
}

function renderDevices(devices) {
  usageDeviceBody.replaceChildren();
  if (!Array.isArray(devices) || devices.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    row.className = "usage-empty-row";
    cell.colSpan = 7;
    cell.textContent = "暂无设备记录";
    row.appendChild(cell);
    usageDeviceBody.appendChild(row);
    return;
  }
  devices.forEach((device) => {
    const row = document.createElement("tr");
    const name = document.createElement("td");
    const nameText = document.createElement("strong");
    const code = document.createElement("small");
    const windows = document.createElement("td");
    const architecture = document.createElement("td");
    const version = document.createElement("td");
    const firstSeen = document.createElement("td");
    const lastSeen = document.createElement("td");
    const launches = document.createElement("td");
    name.className = "usage-device-name";
    nameText.textContent = device.device_name || "旧版本设备";
    code.textContent = device.device_code || "设备代码未提供";
    name.append(nameText, code);
    windows.textContent = [device.os_name, device.os_release, device.os_version]
      .filter(Boolean)
      .join(" · ") || "未提供";
    architecture.textContent = device.architecture || "未提供";
    version.textContent = device.latest_app_version || "未提供";
    firstSeen.textContent = formatTimestamp(device.first_seen_at);
    lastSeen.textContent = formatTimestamp(device.last_seen_at);
    launches.textContent = formatCount(device.launches);
    row.append(name, windows, architecture, version, firstSeen, lastSeen, launches);
    usageDeviceBody.appendChild(row);
  });
}

function renderUsageStats(stats) {
  renderWeb3DVisits(stats.web_3d_visits);
  usageMetrics.replaceChildren();
  addMetric("累计匿名安装", stats.all_time_installations);
  addMetric("累计启动次数", stats.all_time_launches);
  addMetric("今日使用安装", stats.today_installations);
  addMetric("今日启动次数", stats.today_launches);
  addMetric("近 7 天使用安装", stats.active_installations_7d);
  addMetric("近 30 天使用安装", stats.active_installations_30d);
  const generatedAt = new Date(stats.generated_at);
  usageGenerated.textContent = Number.isNaN(generatedAt.getTime())
    ? ""
    : `更新于 ${generatedAt.toLocaleString("zh-CN", {hour12: false})}`;
  renderTableRows(usageDailyBody, stats.daily_30d, "date");
  renderTableRows(usageVersionBody, stats.versions_30d, "version");
  renderDevices(stats.devices);
}

async function requestUsageStats(password) {
  usageSubmit.disabled = true;
  usageRefresh.disabled = true;
  usageAuthStatus.textContent = "正在读取…";
  try {
    const response = await fetch("/official/api/v1/trial-usage/stats", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({password}),
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
    });
    const contentType = response.headers.get("content-type") || "";
    const payload = contentType.includes("application/json") ? await response.json() : null;
    if (response.status === 403) {
      throw new Error("密码不正确");
    }
    if (!response.ok || !payload || payload.authenticated !== true || !payload.stats) {
      throw new Error("暂时无法读取统计，请稍后重试");
    }
    usageSessionPassword = password;
    usagePassword.value = "";
    usageAuthStatus.textContent = "";
    renderUsageStats(payload.stats);
    usageAuthView.hidden = true;
    usageResults.hidden = false;
  } catch (error) {
    usageAuthStatus.textContent = error instanceof Error
      ? error.message
      : "暂时无法读取统计，请稍后重试";
    usageAuthView.hidden = false;
    usageResults.hidden = true;
    usagePassword.select();
  } finally {
    usageSubmit.disabled = false;
    usageRefresh.disabled = false;
  }
}

usageAuthForm.addEventListener("submit", (event) => {
  event.preventDefault();
  requestUsageStats(usagePassword.value);
});

usageRefresh.addEventListener("click", () => {
  if (usageSessionPassword) {
    requestUsageStats(usageSessionPassword);
  }
});
