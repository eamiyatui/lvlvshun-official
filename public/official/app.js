const copyButton = document.querySelector("#copy-qq");
const qqNumber = document.querySelector("#qq-number");
const toast = document.querySelector("#toast");
let toastTimer;

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("visible"), 1800);
}

async function copyText(value) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(value);
    return;
  }

  const input = document.createElement("textarea");
  input.value = value;
  input.setAttribute("readonly", "");
  input.style.position = "fixed";
  input.style.opacity = "0";
  document.body.appendChild(input);
  input.select();
  const copied = document.execCommand("copy");
  input.remove();
  if (!copied) {
    throw new Error("copy failed");
  }
}

copyButton.addEventListener("click", async () => {
  try {
    await copyText(qqNumber.textContent.trim());
    showToast("QQ 已复制");
  } catch (error) {
    showToast("请长按 QQ 号码复制");
  }
});

const usageDialog = document.querySelector("#usage-dialog");
const usageDialogClose = document.querySelector("#usage-dialog-close");
const usageAuthView = document.querySelector("#usage-auth-view");
const usageAuthForm = document.querySelector("#usage-auth-form");
const usagePassword = document.querySelector("#usage-password");
const usageSubmit = document.querySelector("#usage-submit");
const usageAuthStatus = document.querySelector("#usage-auth-status");
const usageResults = document.querySelector("#usage-results");
const usageRefresh = document.querySelector("#usage-refresh");
const usageGenerated = document.querySelector("#usage-generated");
const usageMetrics = document.querySelector("#usage-metrics");
const usageDailyBody = document.querySelector("#usage-daily-body");
const usageVersionBody = document.querySelector("#usage-version-body");
let usageSessionPassword = "";

function formatCount(value) {
  const number = Number(value);
  return Number.isFinite(number) ? number.toLocaleString("zh-CN") : "—";
}

function resetUsageDialog() {
  usageSessionPassword = "";
  usagePassword.value = "";
  usageAuthStatus.textContent = "";
  usageAuthView.hidden = false;
  usageResults.hidden = true;
  usageMetrics.replaceChildren();
  usageDailyBody.replaceChildren();
  usageVersionBody.replaceChildren();
}

function addMetric(label, value) {
  const item = document.createElement("div");
  const caption = document.createElement("span");
  const number = document.createElement("strong");
  item.className = "usage-metric";
  caption.textContent = label;
  number.textContent = formatCount(value);
  item.append(caption, number);
  usageMetrics.appendChild(item);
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

function renderUsageStats(stats) {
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

function openUsageDialog() {
  resetUsageDialog();
  usageDialog.showModal();
  window.setTimeout(() => usagePassword.focus(), 0);
}

const usageUrl = new URL(window.location.href);
if (usageUrl.searchParams.get("usage") === "1") {
  window.location.replace("/official/usage/");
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

usageDialogClose.addEventListener("click", () => usageDialog.close());
usageDialog.addEventListener("click", (event) => {
  if (event.target === usageDialog) {
    usageDialog.close();
  }
});
usageDialog.addEventListener("close", resetUsageDialog);
