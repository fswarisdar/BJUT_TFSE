"use strict";

const app = document.getElementById("app");
const dialog = document.getElementById("action-dialog");
const statusLabels = {
  requested: "待审批",
  approved: "已批准",
  rejected: "已拒绝",
  in_transit: "运输中",
  available_here: "已到馆",
  on_loan: "已借出",
  return_pending: "待返还合作馆",
  returned_to_partner: "已归还合作馆",
  cancelled: "已取消",
};

const workbenchQueues = [
  ["requested", "待审批"],
  ["approved", "待发运"],
  ["in_transit", "待签收"],
  ["available_here", "待取书"],
  ["on_loan", "借阅中"],
  ["return_pending", "待返还"],
  ["overdue", "逾期未还"],
  ["unclaimed", "超期未取"],
];

const circulationActions = {
  ship: "登记发运",
  receive: "确认到馆",
  lend: "办理借出",
  return: "办理归还",
  "confirm-return": "确认返还合作馆",
  cancel: "取消申请",
  incident: "登记异常",
  "resolve-incident": "处理异常",
  "settle-fine": "登记费用结清",
  "return-unclaimed": "办理未取返还",
};

const notificationKinds = {
  approved: "申请已批准",
  rejected: "申请已拒绝",
  arrived: "图书已到馆",
  waitlist: "候补复本可借",
  cancelled: "申请已取消",
  fine: "逾期费用",
  "due-soon": "即将到期",
  overdue: "借阅已逾期",
  unclaimed: "取书已超期",
  "unclaimed-return": "未取复本已安排返还",
};

const titles = {
  catalog: "馆藏检索",
  requests: "我的申请",
  waitlist: "我的候补",
  notifications: "站内通知",
  maintenance: "馆藏与用户登记",
  audit: "操作记录",
};
const navItems = [
  ["catalog", "search"],
  ["requests", "requests"],
  ["waitlist", "waitlist"],
  ["notifications", "notice"],
  ["maintenance", "maintenance"],
  ["audit", "requests"],
];

let user = null;
let view = "catalog";
let viewVersion = 0;
let catalogQuery = "";
let requestFilter = "";
let waitlistFilter = null;
let reference = { titles: [], libraries: [] };
let dialogVersion = 0;

class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (letter) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[letter]);
}

async function api(path, payload) {
  const options = payload === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-ILL-Request": "1" },
    body: JSON.stringify(payload),
  };
  const response = await fetch("/api" + path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiError(response.status, data.error || "操作失败，请稍后重试。");
  }
  return data;
}

function isLibrarian() {
  return user?.role === "librarian";
}

function labelFor(key) {
  if (isLibrarian() && key === "requests") return "流转工作台";
  if (isLibrarian() && key === "waitlist") return "候补队列";
  return titles[key];
}

function canReviewRequest(request) {
  return isLibrarian() && request.status === "requested" &&
    (!user.library_id || user.library_id === request.lender_library_id);
}

function roleLabel() {
  if (!isLibrarian()) return "读者";
  return user.library_id ? "馆员" : "管理员";
}

function statusLabel(status) {
  return Object.hasOwn(statusLabels, status) ? statusLabels[status] : "状态未知";
}

function statusBadge(status) {
  const known = Object.hasOwn(statusLabels, status) ? status : "";
  return `<span class="badge ${known}">${statusLabel(status)}</span>`;
}

function icon(name) {
  return `<span class="icon icon-${name}" aria-hidden="true"></span>`;
}

function brand() {
  return `<div class="brand">
    <span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span>
    <span class="brand-name">馆际互借</span>
  </div>`;
}

function libraryArt() {
  return `<div class="library-art" aria-hidden="true">
    <div class="art-arch"></div>
    <div class="art-shelf"><i class="art-spine"></i><i class="art-spine"></i><i class="art-spine"></i><i class="art-spine"></i></div>
  </div>`;
}

function showFeedback(message, kind = "", region = document.getElementById("feedback")) {
  if (!region) return;
  region.textContent = message;
  region.classList.toggle("error", kind === "error");
}

function errorMessage(error) {
  return error instanceof ApiError ? error.message : "无法连接系统，请刷新页面后重试。";
}

function sessionExpired(error) {
  if (error instanceof ApiError && error.status === 401 && user) {
    user = null;
    if (dialog.open) dialog.close();
    renderLogin("登录已过期，请重新登录。");
    return true;
  }
  return false;
}

function renderLogin(message = "") {
  document.title = "登录 · 馆际互借";
  app.innerHTML = `<main id="main-content" class="login-layout">
    <section class="login-art" aria-label="馆际互借">
      ${brand()}
      ${libraryArt()}
      <div class="login-title">
        <h1>跨馆借阅</h1>
        <p>检索合作馆藏，申请借阅并跟踪进度</p>
      </div>
    </section>
    <section class="login-panel" aria-labelledby="login-title">
      <div class="login-box">
        <h2 id="login-title">登录馆际互借</h2>
        <p class="login-intro">首次使用请联系馆员开通账号。</p>
        <form id="login-form" class="fields">
          <div class="field">
            <label for="username">用户名</label>
            <input name="username" id="username" maxlength="64" autocomplete="username" placeholder="输入用户名" required>
          </div>
          <div class="field">
            <label for="password">密码</label>
            <input type="password" name="password" id="password" maxlength="128" autocomplete="current-password" placeholder="输入密码" required>
          </div>
          <button class="button" type="submit">登录 <span aria-hidden="true">→</span></button>
        </form>
        <p class="feedback" id="feedback" aria-live="polite"></p>
      </div>
    </section>
  </main>`;
  showFeedback(message, "error");
  document.getElementById("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    showFeedback("");
    await submitForm(form, async () => {
      const data = await api("/login", {
        username: values.get("username"),
        password: values.get("password"),
      });
      user = data.user;
      catalogQuery = "";
      waitlistFilter = null;
      renderWorkspace();
    });
  });
}

function renderWorkspace() {
  requestFilter = isLibrarian() ? "requested" : "";
  const visibleNavKeys = isLibrarian()
    ? ["catalog", "requests", "waitlist", "maintenance", "audit"]
    : ["catalog", "requests", "waitlist", "notifications"];
  const nav = navItems
    .filter(([key]) => visibleNavKeys.includes(key))
    .map(([key, image]) => `<button type="button" class="nav-button" data-nav="${key}">
      ${icon(image)}${labelFor(key)}
    </button>`).join("");
  const initial = (Array.from(user.username)[0] ?? "馆").toUpperCase();
  app.innerHTML = `<div class="layout${isLibrarian() ? "" : " reader-layout"}">
    <aside class="sidebar">
      ${brand()}
      <nav class="sidebar-nav" aria-label="主要导航">${nav}</nav>
      <div class="sidebar-footer">
        <button type="button" class="sign-out" id="logout">${icon("exit")}退出登录</button>
      </div>
    </aside>
    <div class="workspace">
      <header class="topbar">
        <span class="top-label">${roleLabel()}工作台</span>
        <div class="identity">
          <span class="avatar" aria-hidden="true">${escapeHtml(initial)}</span>
          <div class="identity-text">
            <strong>${escapeHtml(user.username)}</strong><span id="identity-scope">${roleLabel()}账号</span>
          </div>
        </div>
      </header>
      <main class="main" id="main-content" tabindex="-1">
        <p class="feedback" id="feedback" aria-live="polite"></p>
        <div class="content" id="content"></div>
      </main>
    </div>
  </div>`;
  document.querySelectorAll("[data-nav]").forEach((button) => {
    button.addEventListener("click", () => {
      showFeedback("");
      navigate(button.dataset.nav);
    });
  });
  document.getElementById("logout").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await api("/logout", {});
      user = null;
      viewVersion += 1;
      renderLogin();
      document.getElementById("username").focus();
    } catch (error) {
      if (!sessionExpired(error)) showFeedback(errorMessage(error), "error");
      button.disabled = false;
    }
  });
  navigate(isLibrarian() ? "requests" : "catalog");
}

async function navigate(nextView, options = {}) {
  view = nextView;
  const currentVersion = ++viewVersion;
  document.title = labelFor(view) + " · 馆际互借";
  document.querySelectorAll("[data-nav]").forEach((button) => {
    if (button.dataset.nav === view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  const content = document.getElementById("content");
  content.setAttribute("aria-busy", "true");
  content.innerHTML = `<p class="empty skeleton" role="status">正在加载${labelFor(view)}…</p>`;
  if (options.focus !== false) document.getElementById("main-content").focus();
  try {
    const data = await loadView(nextView);
    if (currentVersion !== viewVersion || !user) return;
    reference = data.reference;
    if (user.library_id) document.getElementById("identity-scope").textContent = libraryName(user.library_id) + "馆员";
    if (nextView === "catalog") {
      renderCatalog(content, data.hits, data.waitlistEntries, options.expandedTitleId);
    }
    else if (nextView === "requests") renderRequests(content, data.requests, data.queues);
    else if (nextView === "waitlist") renderWaitlist(content, data.entries);
    else if (nextView === "notifications") renderNotifications(content, data.notifications);
    else if (nextView === "maintenance") renderMaintenance(content);
    else if (nextView === "audit") renderAudit(content, data.entries);
  } catch (error) {
    if (currentVersion !== viewVersion || sessionExpired(error)) return;
    content.innerHTML = `<p class="empty">${escapeHtml(errorMessage(error))}</p>
      <button type="button" id="retry-view" class="button secondary">重新加载</button>`;
    document.getElementById("retry-view").addEventListener("click", () => navigate(nextView));
  } finally {
    if (currentVersion === viewVersion) content.removeAttribute("aria-busy");
  }
}

async function loadView(nextView) {
  const getReference = api("/reference");
  if (nextView === "catalog") {
    const suffix = catalogQuery ? "?q=" + encodeURIComponent(catalogQuery) : "";
    const [ref, data, waitlist] = await Promise.all([
      getReference,
      api("/catalog" + suffix),
      isLibrarian() ? { entries: [] } : api("/waitlist"),
    ]);
    return { reference: ref, hits: data.hits, waitlistEntries: waitlist.entries };
  }
  if (nextView === "requests") {
    const staff = isLibrarian();
    const suffix = !staff && requestFilter ? "?status=" + encodeURIComponent(requestFilter) : "";
    const [ref, data, queues] = await Promise.all([
      getReference, api("/requests" + suffix), staff ? api("/workbench") : null,
    ]);
    return { reference: ref, requests: data.requests, queues };
  }
  if (nextView === "waitlist") {
    if (isLibrarian() && !waitlistFilter) return { reference: await getReference, entries: null };
    const suffix = waitlistFilter ? "?" + new URLSearchParams(waitlistFilter).toString() : "";
    const [ref, data] = await Promise.all([getReference, api("/waitlist" + suffix)]);
    return { reference: ref, entries: data.entries };
  }
  if (nextView === "notifications") {
    const [ref, data] = await Promise.all([getReference, api("/notifications")]);
    return { reference: ref, notifications: data.notifications };
  }
  if (nextView === "audit") {
    const [ref, data] = await Promise.all([getReference, api("/audit")]);
    return { reference: ref, entries: data.entries };
  }
  return { reference: await getReference };
}

function titleName(id) {
  return reference.titles.find((title) => title.id === id)?.title ?? "书目 " + id;
}

function libraryName(id) {
  return reference.libraries.find((library) => library.id === id)?.name ?? "馆 " + id;
}

function titleEdition(title) {
  return [
    title.edition,
    title.publication_year && `${title.publication_year} 年`,
    title.isbn && `ISBN ${title.isbn}`,
  ].filter(Boolean).join(" · ");
}

function renderCatalog(content, hits, waitlistEntries = [], expandedTitleId = null) {
  const groupKey = (hit) => `${hit.title.id}:${hit.owner_library.id}`;
  const lendable = (hit) => hit.copy.available && hit.copy.current_library_id === hit.copy.owner_library_id;
  const availableGroups = new Set(hits.filter(lendable).map(groupKey));
  const pendingGroups = new Set((waitlistEntries ?? [])
    .filter((entry) => !entry.notified_at)
    .map((entry) => `${entry.title_id}:${entry.lender_library_id}`));
  const shown = new Set();
  const books = new Map();
  for (const [index, hit] of hits.entries()) {
    if (!books.has(hit.title.id)) books.set(hit.title.id, []);
    books.get(hit.title.id).push({ hit, index });
  }

  function copyRow({ hit, index }) {
    const bookGroup = groupKey(hit);
    let action = "";
    if (!isLibrarian() && !shown.has(bookGroup)) {
      if (lendable(hit)) {
        action = `<button type="button" class="button secondary small" data-request="${index}">申请互借</button>`;
      } else if (!availableGroups.has(bookGroup)) {
        action = pendingGroups.has(bookGroup)
          ? '<span class="badge waiting">已候补</span>'
          : `<button type="button" class="button ghost small" data-queue="${index}">加入候补</button>`;
      }
      if (action) shown.add(bookGroup);
    }
    return `<tr>
      <td data-label="复本"><div><span class="copy-number">#${escapeHtml(hit.copy.id)}</span>
        ${hit.copy.barcode ? `<span class="subline">${escapeHtml(hit.copy.barcode)}</span>` : ""}</div></td>
      <td data-label="所属馆">${escapeHtml(hit.owner_library.name)}</td>
      <td data-label="所在馆">${escapeHtml(hit.current_library?.name ?? "在途")}</td>
      <td data-label="状态">${lendable(hit) ? '<span class="badge available">可借</span>' : '<span class="badge unavailable">暂不可借</span>'}</td>
      ${isLibrarian() ? "" : `<td class="actions">${action}</td>`}
    </tr>`;
  }

  const cards = Array.from(books.values(), (copies) => {
    const title = copies[0].hit.title;
    const bookTitle = escapeHtml(title.title);
    const edition = titleEdition(title);
    const variant = ["", " alt", " alt2"][title.id % 3];
    return `<details class="panel catalog-book" data-title-id="${escapeHtml(title.id)}"${title.id === expandedTitleId ? " open" : ""}>
      <summary class="catalog-book-summary">
        <span class="book-mark${variant}">${icon("book")}</span>
        <span class="catalog-book-heading">
          <strong>${bookTitle}</strong>
          <span class="catalog-book-meta">${escapeHtml(title.author)} · ${escapeHtml(title.publisher || "出版社未登记")}</span>
          ${edition ? `<span class="catalog-book-edition">${escapeHtml(edition)}</span>` : ""}
        </span>
        <span class="catalog-book-count">${copies.length} 册</span>
        <span class="catalog-book-chevron" aria-hidden="true"></span>
      </summary>
      <div class="table-wrap card-table">
        <table aria-label="《${bookTitle}》的复本">
          <thead><tr>
            <th scope="col">复本编号</th><th scope="col">所属馆</th>
            <th scope="col">当前所在馆</th><th scope="col">互借状态</th>
            ${isLibrarian() ? "" : '<th scope="col">操作</th>'}
          </tr></thead>
          <tbody>${copies.map(copyRow).join("")}</tbody>
        </table>
      </div>
    </details>`;
  }).join("");
  const results = cards ? `<div class="catalog-books">${cards}</div>`
    : `<p class="empty">${catalogQuery ? "没有匹配的馆藏，请尝试其他关键词。" : "暂无已登记的馆藏。"}</p>`;
  content.innerHTML = `<section class="hero" aria-labelledby="page-title">
    ${libraryArt()}
    <div class="hero-content">
      <h1 id="page-title">馆藏检索</h1>
      <p>查找合作图书馆的书目和可借复本。</p>
      <form id="catalog-search" class="search-form" role="search">
        ${icon("search")}
        <label class="sr-only" for="catalog-query">题名或作者</label>
        <input id="catalog-query" name="q" type="search" placeholder="输入题名或作者" maxlength="250" value="${escapeHtml(catalogQuery)}">
        <button type="submit" class="button">搜索</button>
      </form>
    </div>
  </section>
  <div class="section-row">
    <div class="list-title"><h2>${catalogQuery ? "检索结果" : "馆藏书目"}</h2><span class="count">${books.size} 种书目</span></div>
    ${catalogQuery ? '<button type="button" id="reset-catalog" class="button ghost small">清除检索</button>' : ""}
  </div>
  ${results}`;
  document.getElementById("catalog-search").addEventListener("submit", (event) => {
    event.preventDefault();
    catalogQuery = document.getElementById("catalog-query").value.trim();
    showFeedback("");
    navigate("catalog", { focus: false }).then(() => document.getElementById("catalog-query")?.focus());
  });
  document.getElementById("reset-catalog")?.addEventListener("click", () => {
    catalogQuery = "";
    showFeedback("");
    navigate("catalog");
  });
  content.querySelectorAll("[data-request]").forEach((button) => {
    button.addEventListener("click", () => promptRequest(hits[Number(button.dataset.request)]));
  });
  content.querySelectorAll("[data-queue]").forEach((button) => {
    button.addEventListener("click", () => promptWaitlist(hits[Number(button.dataset.queue)]));
  });
}

function titleOptions(selected) {
  return reference.titles.map((title) => {
    const description = [title.title, title.author, title.publisher, titleEdition(title)].filter(Boolean).join(" · ");
    return `<option value="${escapeHtml(title.id)}"${title.id === selected ? " selected" : ""}>${escapeHtml(description)}</option>`;
  }).join("");
}

function libraryOptions(selected, except, only) {
  return reference.libraries.filter((library) => library.id !== except && (!only || library.id === only)).map((library) =>
    `<option value="${escapeHtml(library.id)}"${library.id === selected ? " selected" : ""}>${escapeHtml(library.name)}</option>`
  ).join("");
}

function setDialog(title, body) {
  dialog.innerHTML = `<div class="dialog-heading">
    <h2 id="dialog-title" class="dialog-title">${escapeHtml(title)}</h2>
    <button type="button" class="dialog-close" aria-label="关闭窗口">×</button>
  </div>
  ${body}
  <p class="feedback" id="dialog-feedback" aria-live="polite"></p>`;
  if (!dialog.open) dialog.showModal();
  dialog.querySelector(".dialog-close").addEventListener("click", () => dialog.close());
  dialog.querySelector("[data-cancel]")?.addEventListener("click", () => dialog.close());
  (dialog.querySelector("[autofocus]") ?? dialog.querySelector(".dialog-close")).focus();
}

function promptRequest(hit) {
  const choices = libraryOptions(null, hit.owner_library.id);
  setDialog("申请互借", `<dl class="dialog-details">
    <dt>申请书目</dt><dd>${escapeHtml(hit.title.title)}</dd>
    <dt>借阅路线</dt><dd id="request-route" aria-live="polite">${escapeHtml(hit.owner_library.name)} → 请选择取书馆</dd>
  </dl>
  ${choices ? `<form id="dialog-form" class="fields">
    <div class="field">
      <label for="pickup_library_id">取书馆</label>
      <select id="pickup_library_id" name="pickup_library_id" required autofocus>
        <option value="">选择取书馆</option>${choices}
      </select>
    </div>
    <div class="form-buttons">
      <button type="button" class="button ghost" data-cancel>取消</button>
      <button type="submit" class="button">提交申请</button>
    </div>
  </form>` : '<p class="notice">还没有可选取书馆，请联系馆员登记合作馆。</p>'}`);
  const form = document.getElementById("dialog-form");
  const pickup = document.getElementById("pickup_library_id");
  pickup?.addEventListener("change", () => {
    const destination = pickup.value ? libraryName(Number(pickup.value)) : "请选择取书馆";
    document.getElementById("request-route").textContent = `${hit.owner_library.name} → ${destination}`;
  });
  form?.addEventListener("submit", (event) => {
    event.preventDefault();
    finishDialog(form, async () => {
      const { request } = await api("/requests", {
        title_id: hit.title.id,
        lender_library_id: hit.owner_library.id,
        pickup_library_id: Number(pickup.value),
      });
      requestFilter = "";
      await navigate("requests", { focus: false });
      if (form.isConnected && dialog.open) {
        await showProgress(request.id, "申请已提交，等待馆员审批。");
      }
      return "已提交申请 #" + request.id + "，等待馆员审批。";
    });
  });
}

function promptWaitlist(hit) {
  setDialog("加入候补", `<p class="dialog-lead">《${escapeHtml(hit.title.title)}》在${escapeHtml(hit.owner_library.name)}暂不可借。候补按加入时间排序。</p>
    <form id="dialog-form" class="form-buttons">
      <button type="button" class="button ghost" data-cancel>取消</button>
      <button type="submit" class="button" autofocus>确认候补</button>
    </form>`);
  const form = document.getElementById("dialog-form");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    finishDialog(form, async () => {
      const data = await api("/waitlist", { title_id: hit.title.id, lender_library_id: hit.owner_library.id });
      await navigate("catalog", { focus: false, expandedTitleId: hit.title.id });
      return "已加入候补，候补编号 #" + data.entry.id + "。";
    });
  });
}

function renderRequests(content, requests, queues) {
  const staff = isLibrarian();
  const overdueIds = new Set(queues?.overdue ?? []);
  const unclaimedIds = new Set(queues?.unclaimed ?? []);
  const queueButtons = staff ? `<div class="workflow-queues" role="group" aria-label="业务待办">
    ${workbenchQueues.map(([key, label]) => `<button class="queue-button${key === "overdue" || key === "unclaimed" ? " queue-overdue" : ""}" type="button"
      data-queue-filter="${key}" aria-pressed="${requestFilter === key}">${label}<strong>${escapeHtml(queues?.counts[key] ?? 0)}</strong></button>`).join("")}
  </div>` : "";
  const filtered = !staff || !requestFilter ? requests : requests.filter((request) => {
    if (requestFilter === "overdue") return overdueIds.has(request.id);
    if (requestFilter === "unclaimed") return unclaimedIds.has(request.id);
    return request.status === requestFilter;
  });
  const emptyMessage = staff && requestFilter === "requested"
    ? "当前没有待审批的申请。切换状态可查看已处理的申请。"
    : "暂无符合条件的申请。";
  const filterLabels = staff ? { ...statusLabels, overdue: "逾期未还", unclaimed: "超期未取" } : statusLabels;
  const options = Object.entries(filterLabels).map(([key, description]) =>
    `<option value="${key}"${requestFilter === key ? " selected" : ""}>${description}</option>`
  ).join("");
  const rows = [...filtered].reverse().map((request) => `<tr>
    <td><strong>${escapeHtml(titleName(request.title_id))}</strong>
      <span class="subline">申请 #${escapeHtml(request.id)}${staff ? " · 读者 #" + escapeHtml(request.reader_id) : ""}</span>
    </td>
    <td data-label="路线">${escapeHtml(libraryName(request.lender_library_id))} → ${escapeHtml(libraryName(request.pickup_library_id))}</td>
    <td data-label="状态"><div>${statusBadge(request.status)}
      ${overdueIds.has(request.id) ? '<span class="subline overdue-text">逾期未还</span>' : ""}
      ${unclaimedIds.has(request.id) ? '<span class="subline overdue-text">超期未取</span>' : ""}
      ${queues?.due_dates?.[request.id] ? `<span class="subline">${request.status === "on_loan" ? "应还" : "取书截止"} ${escapeHtml(queues.due_dates[request.id])}</span>` : ""}</div></td>
    <td class="actions">
      <div class="table-actions">
        <button class="button ghost small" type="button" data-progress="${escapeHtml(request.id)}">查看进度</button>
        ${canReviewRequest(request) ?
          `<button class="button secondary small" type="button" data-review="${escapeHtml(request.id)}">处理申请</button>` : ""}
      </div>
    </td>
  </tr>`).join("");
  content.innerHTML = `<div class="page-head">
    <div><h1>${labelFor("requests")}</h1>
      <p>${staff ? "按待办阶段查看申请，打开进度办理发运、签收、借还和异常处理。" : "查看已提交的申请及其跨馆流转记录。"}</p>
    </div>
    <div class="filter"><label for="request-status">申请状态</label>
      <select id="request-status" name="status"><option value="">全部状态</option>${options}</select>
    </div>
  </div>
  ${queueButtons}
  ${staff ? '<div class="workbench-tools"><button class="button ghost small" type="button" id="generate-reminders">生成到期提醒</button></div>' : ""}
  ${filtered.length ? `<div class="panel table-wrap card-table">
    <table aria-label="${labelFor("requests")}">
      <thead><tr><th scope="col">申请书目</th><th scope="col">出借馆 → 取书馆</th><th scope="col">当前状态</th><th scope="col">操作</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
  </div>` : `<p class="empty">${emptyMessage}</p>`}`;
  document.getElementById("generate-reminders")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      const { created } = await api("/reminders", {});
      if (button.isConnected) showFeedback("已生成 " + created + " 条到期提醒。");
    } catch (error) {
      if (!sessionExpired(error)) showFeedback(errorMessage(error), "error");
    } finally {
      button.disabled = false;
    }
  });
  content.querySelectorAll("[data-queue-filter]").forEach((button) => {
    button.addEventListener("click", () => {
      requestFilter = button.dataset.queueFilter;
      showFeedback("");
      renderRequests(content, requests, queues);
      content.querySelector(`[data-queue-filter="${requestFilter}"]`)?.focus();
    });
  });
  document.getElementById("request-status").addEventListener("change", (event) => {
    requestFilter = event.currentTarget.value;
    showFeedback("");
    if (staff) {
      renderRequests(content, requests, queues);
      document.getElementById("request-status").focus();
    } else {
      navigate("requests", { focus: false }).then(() => document.getElementById("request-status")?.focus());
    }
  });
  content.querySelectorAll("[data-progress]").forEach((button) => {
    button.addEventListener("click", () => showProgress(Number(button.dataset.progress)));
  });
  content.querySelectorAll("[data-review]").forEach((button) => {
    button.addEventListener("click", () => {
      const request = requests.find((item) => item.id === Number(button.dataset.review));
      promptReview(request);
    });
  });
}

function humanTime(value) {
  const time = new Date(value);
  return Number.isNaN(time.getTime()) ? value : new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(time);
}

async function showProgress(requestId, message = "") {
  const currentVersion = ++dialogVersion;
  setDialog("申请进度", '<p class="dialog-lead" role="status">正在加载流转记录…</p>');
  try {
    const [summary, circulation] = await Promise.all([
      api("/requests/" + requestId), api("/requests/" + requestId + "/circulation"),
    ]);
    if (currentVersion !== dialogVersion || !dialog.open) return;
    const progress = { ...summary, ...circulation };
    const { request, events, shipment, loan, incidents = [] } = progress;
    const steps = events.map((step) => `<li>
      <div class="event-meta">${statusBadge(step.status)}<time datetime="${escapeHtml(step.recorded_at)}">${escapeHtml(humanTime(step.recorded_at))}</time></div>
      <p>${escapeHtml(step.detail)}</p>
    </li>`).join("");
    const receipt = message ? `<p class="notice" role="status">${escapeHtml(message)}</p>` : "";
    const actions = circulationButtons(progress);
    const incidentList = isLibrarian() && incidents.length ? `<hr class="divider">
      <h3 class="panel-title">异常记录</h3><ul class="incident-list">${incidents.map((item) => {
    const closed = item.closed_at;
    return `<li><div><strong>${closed ? "已处理" : "待处理"}</strong>
        <p>${escapeHtml(item.description)}</p>${item.resolution ? `<p class="helper">${escapeHtml(item.resolution)}</p>` : ""}</div>
        ${!closed && progress.actions.includes("resolve-incident") ? `<button type="button" class="button secondary small"
          data-incident-id="${escapeHtml(item.id)}">处理异常</button>` : ""}</li>`;
  }).join("")}</ul>` : "";
    setDialog("申请 #" + request.id, `${receipt}<dl class="dialog-details">
      <dt>书目</dt><dd>${escapeHtml(titleName(request.title_id))}</dd>
      <dt>出借馆</dt><dd>${escapeHtml(libraryName(request.lender_library_id))}</dd>
      <dt>取书馆</dt><dd>${escapeHtml(libraryName(request.pickup_library_id))}</dd>
      <dt>当前状态</dt><dd>${statusBadge(request.status)}</dd>
      ${shipment?.copy_id ? `<dt>发运复本</dt><dd>#${escapeHtml(shipment.copy_id)}</dd>` : ""}
      ${shipment?.tracking ? `<dt>物流单号</dt><dd>${escapeHtml(shipment.tracking)}</dd>` : ""}
      ${shipment?.pickup_due_on ? `<dt>取书截止</dt><dd>${escapeHtml(shipment.pickup_due_on)}</dd>` : ""}
      ${loan?.due_on ? `<dt>应还日期</dt><dd>${escapeHtml(loan.due_on)}</dd>` : ""}
      ${loan?.returned_on ? `<dt>实际归还</dt><dd>${escapeHtml(loan.returned_on)}</dd>` : ""}
      ${loan?.fine_cents ? `<dt>逾期费用</dt><dd>¥${(loan.fine_cents / 100).toFixed(2)}${loan.paid_at ? "（已结清）" : "（待结清）"}</dd>` : ""}
    </dl>
    ${actions}
    <h3 class="panel-title">流转记录</h3>
    <ol class="timeline">${steps}</ol>${incidentList}`);
    dialog.querySelectorAll("[data-circulation]").forEach((button) => {
      button.addEventListener("click", () => {
        if (button.dataset.circulation === "review") promptReview(request);
        else promptCirculation(progress, button.dataset.circulation);
      });
    });
    dialog.querySelectorAll("[data-incident-id]").forEach((button) => {
      button.addEventListener("click", () => promptCirculation(progress, "resolve-incident", Number(button.dataset.incidentId)));
    });
  } catch (error) {
    if (currentVersion !== dialogVersion || sessionExpired(error)) return;
    showFeedback(errorMessage(error), "error", document.getElementById("dialog-feedback"));
  }
}

function circulationButtons(progress) {
  const actions = progress.actions.filter((action) => action !== "resolve-incident");
  if (canReviewRequest(progress.request) && !actions.includes("review")) actions.unshift("review");
  const buttons = actions.map((action) => {
    const label = action === "review" ? "处理审批" : circulationActions[action];
    return label ? `<button class="button secondary small" type="button" data-circulation="${escapeHtml(action)}">${label}</button>` : "";
  }).join("");
  return buttons ? `<div class="circulation-actions" role="group" aria-label="办理流转">${buttons}</div>` : "";
}

function localDate() {
  const parts = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(new Date());
  return ["year", "month", "day"].map((part) => parts.find(({ type }) => type === part).value).join("-");
}

function promptCirculation(progress, action, incidentId) {
  const { request } = progress;
  const title = circulationActions[action];
  const today = localDate();
  const explanations = {
    receive: `请确认复本已经到达${libraryName(request.pickup_library_id)}。`,
    "confirm-return": `请确认复本已经回到${libraryName(request.lender_library_id)}。`,
    cancel: "这会关闭申请。",
    "settle-fine": "请核实读者已结清这笔逾期费用。",
  };
  const dateField = (label) => `<div class="field"><label for="flow-date">${label}</label>
    <input type="date" id="flow-date" name="date" value="${today}" required></div>`;
  const reasonField = (label, limit = 500) => `<div class="field"><label for="flow-reason">${label}</label>
    <textarea id="flow-reason" name="reason" maxlength="${limit}" rows="3" required></textarea></div>`;
  const formFields = {
    lend: dateField("借出日期"),
    return: dateField("归还日期"),
    cancel: reasonField("取消原因", 250),
    incident: reasonField("异常说明"),
    "resolve-incident": reasonField("处理说明"),
    "return-unclaimed": reasonField("未取返还原因", 250),
  };
  let fields = formFields[action] ?? "";
  if (action === "ship") {
    if (!progress.copies.length) {
      setDialog(title, '<p class="notice">出借馆暂无可发运复本。</p><div class="form-buttons"><button class="button ghost" type="button" data-back>返回申请</button></div>');
      dialog.querySelector("[data-back]").addEventListener("click", () => showProgress(request.id));
      return;
    }
    const options = progress.copies.map((copy) => `<option value="${escapeHtml(copy.id)}">#${escapeHtml(copy.id)}${copy.barcode ? " · " + escapeHtml(copy.barcode) : ""}</option>`).join("");
    fields = `<div class="field"><label for="flow-copy">发运复本</label>
        <select id="flow-copy" name="copy_id"><option value="">选择复本或输入条码</option>${options}</select></div>
        <div class="field"><label for="flow-barcode">复本条码</label>
          <input id="flow-barcode" name="barcode" maxlength="80" placeholder="可扫描或输入条码"></div>
        <div class="field"><label for="flow-tracking">物流单号（选填）</label>
          <input id="flow-tracking" name="tracking" maxlength="120" placeholder="输入运输单号"></div>`;
  }
  setDialog(title, `<p class="dialog-lead">申请 #${escapeHtml(request.id)} · 《${escapeHtml(titleName(request.title_id))}》
    ${explanations[action] ? " · " + escapeHtml(explanations[action]) : ""}</p>
    <form id="dialog-form" class="fields">${fields}<div class="form-buttons">
      <button class="button ghost" type="button" data-back>返回申请</button>
      <button class="button${action === "cancel" ? " danger" : ""}" type="submit">${title}</button>
    </div></form>`);
  const form = document.getElementById("dialog-form");
  form.querySelector("[data-back]").addEventListener("click", () => showProgress(request.id));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    finishDialog(form, async () => {
      const payload = { action, ...Object.fromEntries(new FormData(form)) };
      if (payload.copy_id) payload.copy_id = Number(payload.copy_id);
      else delete payload.copy_id;
      if (action === "receive") payload.library_id = request.pickup_library_id;
      if (action === "confirm-return") payload.library_id = request.lender_library_id;
      if (incidentId !== undefined) payload.incident_id = incidentId;
      await api(`/requests/${request.id}/operations`, payload);
      const message = title + "完成。";
      await navigate("requests", { focus: false });
      if (form.isConnected && dialog.open) await showProgress(request.id, message);
      return message;
    });
  });
}

function promptReview(request) {
  setDialog("处理申请 #" + request.id, `<dl class="dialog-details">
    <dt>申请书目</dt><dd>${escapeHtml(titleName(request.title_id))}</dd>
    <dt>出借馆</dt><dd>${escapeHtml(libraryName(request.lender_library_id))}</dd>
    <dt>取书馆</dt><dd>${escapeHtml(libraryName(request.pickup_library_id))}</dd>
  </dl>
  <form id="dialog-form" class="fields">
    <div class="field">
      <label for="reason">审批说明（选填，申请人可见）</label>
      <textarea id="reason" name="reason" maxlength="500" rows="3" placeholder="填写审批意见"></textarea>
    </div>
    <div class="form-buttons">
      <button class="button ghost" type="button" data-cancel>取消</button>
      <button class="button danger" type="submit" name="decision" value="reject">拒绝申请</button>
      <button class="button" type="submit" name="decision" value="approve">批准申请</button>
    </div>
  </form>`);
  const form = document.getElementById("dialog-form");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const approve = event.submitter?.value === "approve";
    if (!event.submitter) return;
    finishDialog(form, async () => {
      await api("/requests/" + request.id + "/review", { approve, reason: new FormData(form).get("reason") });
      navigate("requests");
      return approve ? "申请 #" + request.id + " 已批准。" : "申请 #" + request.id + " 已拒绝。";
    });
  });
}

function renderWaitlist(content, entries) {
  const staff = isLibrarian();
  const canFilter = reference.titles.length && reference.libraries.length;
  const filter = staff ? `<section class="panel panel-pad" aria-labelledby="queue-filter-title">
    <div class="panel-title"><h2 id="queue-filter-title">按书目和出借馆查询</h2><p>候补按加入顺序显示。</p></div>
    ${canFilter ? `<form class="form-row" id="queue-filter">
      <div class="field"><label for="queue-title">书目</label>
        <select required id="queue-title" name="title_id">
          <option value="">选择书目</option>${titleOptions(waitlistFilter?.title_id)}
        </select>
      </div>
      <div class="field"><label for="queue-library">出借馆</label>
        <select required id="queue-library" name="lender_library_id">
          <option value="">选择出借馆</option>${libraryOptions(waitlistFilter?.lender_library_id)}
        </select>
      </div>
      <button class="button" type="submit">查询候补</button>
    </form>` : '<p class="muted">请先登记合作馆和书目。</p>'}
  </section>` : "";
  const rows = entries?.map((entry) => `<tr>
    <td><strong>${escapeHtml(titleName(entry.title_id))}</strong><span class="subline">候补 #${escapeHtml(entry.id)}</span></td>
    <td data-label="出借馆">${escapeHtml(libraryName(entry.lender_library_id))}</td>
    ${staff ? `<td data-label="读者">#${escapeHtml(entry.reader_id)}</td>` : ""}
    <td data-label="状态">${entry.notified_at ?
      `<div><span class="badge approved">已通知</span><span class="subline">${escapeHtml(humanTime(entry.notified_at))}</span></div>` :
      '<span class="badge waiting">待通知</span>'}</td>
  </tr>`).join("");
  content.innerHTML = `<div class="page-head">
    <div><h1>${labelFor("waitlist")}</h1>
      <p>${staff ? "查看某家出借馆的一项书目的待通知队列。" : "查看你加入的候补及通知状态。"}</p>
    </div>
  </div>
  ${filter}
  ${entries?.length ? `<div class="panel table-wrap card-table">
    <table aria-label="${labelFor("waitlist")}">
      <thead><tr><th scope="col">候补书目</th><th scope="col">出借馆</th>${staff ? '<th scope="col">读者</th>' : ""}<th scope="col">通知状态</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
  </div>` : entries ? '<p class="empty">暂无候补记录。</p>' : ""}`;
  document.getElementById("queue-filter")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const filterValues = {
      title_id: Number(values.get("title_id")),
      lender_library_id: Number(values.get("lender_library_id")),
    };
    showFeedback("");
    await submitForm(form, async () => {
      const version = viewVersion;
      const data = await api("/waitlist?" + new URLSearchParams(filterValues));
      if (version !== viewVersion) return;
      waitlistFilter = filterValues;
      renderWaitlist(content, data.entries);
      document.getElementById("queue-title")?.focus();
    });
  });
}

function renderNotifications(content, notifications) {
  const unread = notifications.filter((item) => !item.read_at).length;
  const items = notifications.map((item) => `<li class="panel notification-item${item.read_at ? "" : " unread"}">
    <div>
      <h2>${escapeHtml(notificationKinds[item.kind] || "馆际互借通知")}</h2>
      <p>${escapeHtml(item.message)}</p>
      <time datetime="${escapeHtml(item.created_at)}">${escapeHtml(humanTime(item.created_at))}</time>
    </div>
    <div class="notification-actions">
      ${item.request_id ? `<button type="button" class="button ghost small" data-progress="${escapeHtml(item.request_id)}">查看申请</button>` : ""}
      ${item.read_at ? '<span class="badge">已读</span>' : `<button type="button" class="button secondary small" data-notification-id="${escapeHtml(item.id)}">标记已读</button>`}
    </div>
  </li>`).join("");
  content.innerHTML = `<div class="page-head">
    <div><h1>站内通知</h1><p>查询馆际申请的进度和候补通知。</p></div>
    <span class="count">${unread} 条未读</span>
  </div>
  ${items ? `<ul class="notification-list">${items}</ul>` : '<p class="empty">暂无站内通知。</p>'}`;
  content.querySelectorAll("[data-progress]").forEach((button) => {
    button.addEventListener("click", () => showProgress(Number(button.dataset.progress)));
  });
  content.querySelectorAll("[data-notification-id]").forEach((button) => {
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await api("/notifications/" + button.dataset.notificationId + "/read", {});
        if (view === "notifications" && button.isConnected) await navigate("notifications");
      } catch (error) {
        if (!sessionExpired(error)) showFeedback(errorMessage(error), "error");
      } finally {
        button.disabled = false;
      }
    });
  });
}

function renderAudit(content, entries) {
  const titles = { ...circulationActions, approved: "批准申请", rejected: "拒绝申请" };
  const rows = entries.map((item) => `<tr>
    <td><strong>${escapeHtml(titles[item.action] || item.action)}</strong>
      ${item.detail ? `<span class="subline">${escapeHtml(item.detail)}</span>` : ""}</td>
    <td data-label="馆员"><div>${escapeHtml(item.username || "馆员 #" + item.actor_id)}
      ${item.library_id ? `<span class="subline">${escapeHtml(libraryName(item.library_id))}</span>` : ""}</div></td>
    <td data-label="时间"><time datetime="${escapeHtml(item.recorded_at)}">${escapeHtml(humanTime(item.recorded_at))}</time></td>
    <td class="actions"><button class="button ghost small" type="button" data-progress="${escapeHtml(item.request_id)}">申请 #${escapeHtml(item.request_id)}</button></td>
  </tr>`).join("");
  content.innerHTML = `<div class="page-head"><div><h1>操作记录</h1><p>查看馆员的流转与异常处理记录。</p></div></div>
    ${rows ? `<div class="panel table-wrap card-table"><table aria-label="操作记录">
      <thead><tr><th scope="col">操作</th><th scope="col">馆员</th><th scope="col">操作时间</th><th scope="col">申请</th></tr></thead>
      <tbody>${rows}</tbody></table></div>` : '<p class="empty">暂无操作记录。</p>'}`;
  content.querySelectorAll("[data-progress]").forEach((button) => {
    button.addEventListener("click", () => showProgress(Number(button.dataset.progress)));
  });
}

function renderMaintenance(content) {
  const canRegisterCopy = reference.titles.length > 0 && reference.libraries.length > 0;
  const libraryId = user.library_id;
  const ownerOptions = libraryOptions(libraryId, undefined, libraryId);
  content.innerHTML = `<div class="page-head">
    <div><h1>馆藏与用户登记</h1><p>维护合作馆、书目、复本和读者账号。</p></div>
  </div>
  <div class="maintenance-grid">
    ${!libraryId ? `<section class="panel panel-pad" aria-labelledby="library-form-title">
      <div class="panel-title"><h2 id="library-form-title">登记图书馆</h2></div>
      <form class="fields" id="library-form">
        <div class="field"><label for="library-name">图书馆名称</label>
          <input id="library-name" name="name" maxlength="120" required placeholder="输入图书馆名称">
        </div>
        <div class="form-buttons"><button class="button" type="submit">登记图书馆</button></div>
      </form>
    </section>` : ""}
    <section class="panel panel-pad" aria-labelledby="title-form-title">
      <div class="panel-title"><h2 id="title-form-title">登记书目</h2></div>
      <form class="fields" id="title-form">
        <div class="field"><label for="book-title">题名</label>
          <input id="book-title" name="title" maxlength="250" required placeholder="输入图书题名">
        </div>
        <div class="field"><label for="book-author">作者</label>
          <input id="book-author" name="author" maxlength="150" required placeholder="输入作者姓名">
        </div>
        <div class="field"><label for="book-publisher">出版社（选填）</label>
          <input id="book-publisher" name="publisher" maxlength="160" placeholder="输入出版社名称">
        </div>
        <div class="form-pair">
          <div class="field"><label for="book-edition">版次（选填）</label>
            <input id="book-edition" name="edition" maxlength="80" placeholder="例如 第 2 版">
          </div>
          <div class="field"><label for="book-year">出版年（选填）</label>
            <input id="book-year" name="publication_year" type="number" min="1" max="9999" placeholder="例如 2024">
          </div>
        </div>
        <div class="field"><label for="book-isbn">ISBN（选填）</label>
          <input id="book-isbn" name="isbn" maxlength="32" placeholder="输入 ISBN">
        </div>
        <div class="form-buttons"><button class="button" type="submit">登记书目</button></div>
      </form>
    </section>
    <section class="panel panel-pad" aria-labelledby="copy-form-title">
      <div class="panel-title"><h2 id="copy-form-title">登记复本</h2><p>为图书的一册实体复本分配独立编号。</p></div>
      ${canRegisterCopy ? `<form class="fields" id="copy-form">
        <div class="field"><label for="copy-title">书目</label>
          <select id="copy-title" name="title_id" required><option value="">选择书目</option>${titleOptions()}</select>
        </div>
        <div class="field"><label for="copy-owner">所属馆</label>
          <select id="copy-owner" name="owner_library_id" required><option value="">选择所属馆</option>${ownerOptions}</select>
        </div>
        <div class="field"><label for="copy-location">当前所在馆</label>
          <select id="copy-location" name="current_library_id"><option value="">与所属馆相同</option>${libraryOptions(undefined, undefined, libraryId)}</select>
        </div>
        <div class="field"><label for="copy-barcode">复本条码（选填）</label>
          <input id="copy-barcode" name="barcode" maxlength="80" placeholder="扫描或输入条码">
        </div>
        <label class="checkbox-field"><input type="checkbox" name="available" checked> 标记为可借</label>
        <div class="form-buttons"><button class="button" type="submit">登记复本</button></div>
      </form>` : '<p class="notice">登记复本前，请先添加图书馆和书目。</p>'}
    </section>
    ${!libraryId ? `<section class="panel panel-pad" aria-labelledby="librarian-form-title">
      <div class="panel-title"><h2 id="librarian-form-title">登记分馆馆员</h2><p>馆员办理所属馆的馆际业务。</p></div>
      ${reference.libraries.length ? `<form class="fields" id="librarian-form">
        <div class="field"><label for="librarian-username">馆员用户名</label>
          <input id="librarian-username" name="username" maxlength="64" autocomplete="off" required>
        </div>
        <div class="field"><label for="librarian-password">初始密码</label>
          <input id="librarian-password" name="password" type="password" minlength="8" maxlength="128" autocomplete="new-password" required>
        </div>
        <div class="field"><label for="librarian-library">所属馆</label>
          <select id="librarian-library" name="library_id" required><option value="">选择所属馆</option>${libraryOptions()}</select>
        </div>
        <div class="form-buttons"><button type="submit" class="button">登记馆员</button></div>
      </form>` : '<p class="notice">请先登记图书馆。</p>'}
    </section>` : ""}
    <section class="panel panel-pad" aria-labelledby="reader-form-title">
      <div class="panel-title"><h2 id="reader-form-title">登记读者</h2></div>
      <form class="fields" id="reader-form">
        <div class="field"><label for="reader-username">读者用户名</label>
          <input id="reader-username" name="username" maxlength="64" autocomplete="off" required placeholder="输入新的用户名">
        </div>
        <div class="field"><label for="reader-password">初始密码</label>
          <input id="reader-password" type="password" name="password" minlength="8" maxlength="128" autocomplete="new-password" required placeholder="至少 8 个字符">
        </div>
        <div class="form-buttons"><button class="button" type="submit">登记读者</button></div>
      </form>
    </section>
    ${!libraryId ? `<section class="panel panel-pad publisher-panel" aria-labelledby="publisher-form-title">
      <div class="panel-title"><h2 id="publisher-form-title">补录出版社</h2></div>
      ${reference.titles.length ? `<form class="form-row" id="publisher-form">
        <div class="field"><label for="publisher-title">书目</label>
          <select id="publisher-title" name="title_id" required><option value="">选择书目</option>${titleOptions()}</select>
        </div>
        <div class="field"><label for="publisher-name">出版社</label>
          <input id="publisher-name" name="publisher" maxlength="160" required disabled placeholder="输入出版社名称">
        </div>
        <button class="button" type="submit">保存出版社</button>
      </form>` : '<p class="notice">请先登记书目。</p>'}
    </section>` : ""}
    <section class="panel panel-pad csv-panel" aria-labelledby="csv-form-title">
      <div class="panel-title"><h2 id="csv-form-title">批量导入馆藏</h2><p>从 UTF-8 CSV 文件登记书目与复本。</p></div>
      ${reference.libraries.length ? `<form id="csv-form" class="fields">
        <div class="csv-fields">
          <div class="field"><label for="csv-library">导入到</label>
            <select id="csv-library" name="library_id" required><option value="">选择所属馆</option>${ownerOptions}</select>
          </div>
          <div class="field"><label for="csv-file">CSV 文件</label>
            <input type="file" id="csv-file" name="csv" accept=".csv,text/csv" required>
          </div>
          <button class="button" type="submit">导入馆藏</button>
        </div>
      </form>
      <details class="csv-format"><summary>查看表头格式</summary>
        <code>title,author,publisher,publication_year,edition,isbn,barcode</code>
        <p>必填列为题名（title）、作者（author）和复本条码（barcode）。</p>
      </details>` : '<p class="notice">请先登记图书馆。</p>'}
    </section>
  </div>`;
  bindRegistration("library-form", "/libraries", "library", "图书馆");
  bindRegistration("title-form", "/titles", "title", "书目", (values) => ({
    ...Object.fromEntries(values),
    publication_year: values.get("publication_year") ? Number(values.get("publication_year")) : null,
  }));
  bindRegistration("copy-form", "/copies", "copy", "复本", (values) => ({
    title_id: Number(values.get("title_id")),
    owner_library_id: Number(values.get("owner_library_id")),
    current_library_id: Number(values.get("current_library_id")) || null,
    available: values.has("available"),
    barcode: values.get("barcode"),
  }));
  bindRegistration("reader-form", "/readers", "user", "读者");
  bindRegistration("librarian-form", "/librarians", "user", "馆员", (values) => ({
    ...Object.fromEntries(values),
    library_id: Number(values.get("library_id")),
  }));
  bindPublisherForm();
  bindCsvForm();
}

function bindCsvForm() {
  document.getElementById("csv-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    showFeedback("");
    await submitForm(form, async () => {
      const result = await api("/catalog/import", {
        library_id: Number(values.get("library_id")),
        csv: await values.get("csv").text(),
      });
      if (!form.isConnected) return;
      await navigate("maintenance", { focus: false });
      showFeedback(`已导入 ${result.titles_added} 条书目、${result.copies_added} 册复本。`);
      document.getElementById("csv-file")?.focus();
    });
  });
}

function bindPublisherForm() {
  const form = document.getElementById("publisher-form");
  if (!form) return;
  const book = document.getElementById("publisher-title");
  const publisher = document.getElementById("publisher-name");
  book.addEventListener("change", () => {
    const title = reference.titles.find((entry) => entry.id === Number(book.value));
    publisher.value = title?.publisher ?? "";
    publisher.disabled = !title;
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    showFeedback("");
    const titleId = Number(book.value);
    const publisherName = publisher.value;
    await submitForm(form, async () => {
      const { title } = await api(`/titles/${titleId}/publisher`, { publisher: publisherName });
      if (!form.isConnected) return;
      reference.titles = reference.titles.map((entry) => entry.id === title.id ? title : entry);
      const copyTitle = document.getElementById("copy-title");
      for (const select of [book, copyTitle]) {
        if (select) {
          const selected = Number(select.value);
          select.innerHTML = '<option value="">选择书目</option>' + titleOptions(selected);
        }
      }
      if (Number(book.value) === titleId && publisher.value === publisherName) {
        publisher.value = title.publisher;
      }
      showFeedback("已更新《" + title.title + "》的出版社。");
    });
  });
}

function bindRegistration(formId, path, field, label, payload = Object.fromEntries) {
  document.getElementById(formId)?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    showFeedback("");
    await submitForm(form, async () => {
      const data = await api(path, payload(new FormData(form)));
      form.reset();
      showFeedback("已登记" + label + "，编号 #" + data[field].id + "。");
      if (path === "/libraries" || path === "/titles") {
        if (view !== "maintenance" || !form.isConnected) return;
        const version = viewVersion;
        const updated = await api("/reference");
        if (version !== viewVersion) return;
        reference = updated;
        renderMaintenance(document.getElementById("content"));
        document.querySelector("#" + formId + " input")?.focus();
      } else {
        form.querySelector("input, select")?.focus();
      }
    });
  });
}

async function submitForm(form, action, errorRegion = document.getElementById("feedback")) {
  if (form.getAttribute("aria-busy") === "true") return;
  const submits = form.querySelectorAll("button[type=submit]");
  form.setAttribute("aria-busy", "true");
  submits.forEach((button) => { button.disabled = true; });
  try {
    await action();
  } catch (error) {
    if (!sessionExpired(error)) showFeedback(errorMessage(error), "error", errorRegion);
  } finally {
    form.removeAttribute("aria-busy");
    submits.forEach((button) => { button.disabled = false; });
  }
}

async function finishDialog(form, action) {
  const region = document.getElementById("dialog-feedback");
  showFeedback("", "", region);
  await submitForm(form, async () => {
    const message = await action();
    if (form.isConnected && dialog.open) {
      dialog.close();
      document.getElementById("main-content")?.focus();
    }
    showFeedback(message);
  }, region);
}

dialog.addEventListener("close", () => { dialogVersion += 1; });

api("/session").then((data) => {
  user = data.user;
  if (user) renderWorkspace();
  else renderLogin();
}).catch((error) => renderLogin(errorMessage(error)));
