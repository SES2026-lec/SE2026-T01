(() => {
  "use strict";

  const kinds = [
    { id: "equipment", label: "遊具の破損", short: "遊", color: "#d97706" },
    { id: "hornet", label: "スズメバチ", short: "蜂", color: "#dc2626" },
    { id: "suspicious", label: "不審者", short: "不", color: "#7c3aed" },
    { id: "other", label: "その他", short: "他", color: "#334155" },
  ];
  const kindById = Object.fromEntries(kinds.map((item) => [item.id, item]));
  const params = new URLSearchParams(window.location.search);
  const parkSelect = document.querySelector("#park-select");
  const requestedPark = params.get("park") || "serigaya";
  parkSelect.value = [...parkSelect.options].some((option) => option.value === requestedPark) ? requestedPark : "serigaya";
  let parkId = parkSelect.value;
  const initialPark = parkSelect.selectedOptions[0];
  const map = L.map("map", { zoomControl: false }).setView([Number(initialPark.dataset.lat), Number(initialPark.dataset.lng)], Number(initialPark.dataset.zoom));
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);
  L.control.zoom({ position: "bottomright" }).addTo(map);

  let authorId = localStorage.getItem("park-app-author-id");
  if (!authorId) {
    authorId = crypto.randomUUID();
    localStorage.setItem("park-app-author-id", authorId);
  }
  let selectedPoint = null;
  let reports = [];
  let notices = [];
  let isAdmin = false;
  let currentRole = "municipal";
  const markers = L.layerGroup().addTo(map);
  const $ = (selector) => document.querySelector(selector);

  fetch("/api/auth/session", { cache: "no-store" }).then((response) => response.json()).then((account) => {
    if (!account.authenticated) return;
    authorId = account.userId;
    const link = $("#account-link");
    link.textContent = `${account.email} · ログアウト`;
    link.href = "#";
    link.addEventListener("click", async (event) => {
      event.preventDefault();
      await fetch("/api/auth/session", { method: "DELETE" });
      window.location.reload();
    });
    refresh();
  }).catch(() => {});

  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);

  function formatDate(value) {
    return new Date(value).toLocaleString("ja-JP", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function renderLegend() {
    $("#legend").innerHTML = kinds.map((kind) => `<li><span class="legend-dot" style="background:${kind.color}"></span>${kind.label}</li>`).join("");
    $("#danger-options").innerHTML = kinds.map((kind, index) => `<label class="danger-option ${index === 0 ? "selected" : ""}" style="${index === 0 ? `background:${kind.color}` : ""}"><input type="radio" name="danger-type" value="${kind.id}" ${index === 0 ? "checked" : ""}><span class="danger-short" style="background:${kind.color}">${kind.short}</span>${kind.label}</label>`).join("");
    document.querySelectorAll(".danger-option input").forEach((input) => input.addEventListener("change", () => {
      document.querySelectorAll(".danger-option").forEach((label) => {
        const active = label.querySelector("input").checked;
        const kind = kindById[label.querySelector("input").value];
        label.classList.toggle("selected", active);
        label.style.background = active ? kind.color : "";
      });
    }));
  }

  function renderReports() {
    markers.clearLayers();
    const published = reports.filter((report) => report.status === "published");
    $("#report-count").textContent = String(published.length);
    published.forEach((report) => {
      const kind = kindById[report.type] || kindById.other;
      const icon = L.divIcon({ className: "park-marker", html: `<div class="park-pin" style="background:${kind.color}">${kind.short}</div>`, iconSize: [36, 44], iconAnchor: [18, 42], popupAnchor: [0, -38] });
      const progressLabels = { reported: "確認中", planned: "改善予定", in_progress: "対応中", resolved: "改善済み" };
      const priorityLabels = { low: "通常", medium: "注意", high: "優先確認" };
      const popup = `<div data-report-popup="${escapeHtml(report.id)}"><p class="popup-kind" style="color:${kind.color}">${kind.label} ・ ${priorityLabels[report.priority] || "確認中"}</p><h3 class="popup-title">${escapeHtml(report.title)}</h3><span class="progress-badge">${progressLabels[report.progress] || "確認中"}</span><p class="popup-memo">${escapeHtml(report.memo || "詳細メモはありません")}</p>${report.policeNote ? `<p class="popup-memo"><b>見回り情報:</b> ${escapeHtml(report.policeNote)}</p>` : ""}<p class="popup-date">${formatDate(report.createdAt)}<br>${Number(report.lat).toFixed(5)}, ${Number(report.lng).toFixed(5)}</p><form class="feedback-form"><input name="message" maxlength="300" required placeholder="情報の更新・感想を送る"><button type="submit">フィードバック</button><span class="feedback-result" aria-live="polite"></span></form></div>`;
      L.marker([report.lat, report.lng], { icon }).bindPopup(popup).addTo(markers);
    });
  }

  map.getContainer().addEventListener("submit", async (event) => {
    if (!event.target.matches(".feedback-form")) return;
    event.preventDefault();
    const form = event.target;
    const reportId = form.closest("[data-report-popup]").dataset.reportPopup;
    const result = form.querySelector(".feedback-result");
    try {
      const response = await fetch("/api/feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reportId, authorId, message: form.elements.message.value }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "送信できませんでした。");
      form.reset(); result.textContent = "送信しました";
    } catch (error) { result.textContent = error.message || "送信できませんでした"; }
  });

  async function refresh() {
    try {
      const [reportResponse, noticeResponse] = await Promise.all([
        fetch(`/api/reports?parkId=${encodeURIComponent(parkId)}`, { cache: "no-store" }),
        fetch(`/api/notifications?authorId=${encodeURIComponent(authorId)}&parkId=${encodeURIComponent(parkId)}`, { cache: "no-store" }),
      ]);
      const reportData = await reportResponse.json();
      const noticeData = await noticeResponse.json();
      reports = reportData.reports || [];
      notices = noticeData.notifications || [];
      renderReports();
      renderNotices();
    } catch {
      // Keep the map responsive while the server reconnects.
    }
  }

  function renderNotices() {
    const unread = notices.filter((notice) => !notice.readAt).length;
    $("#notices-button").textContent = `お知らせ${unread ? ` ${unread}件` : ""}`;
    const list = $("#notice-list");
    list.innerHTML = notices.length
      ? notices.map((notice) => `<article class="notice-item ${notice.readAt ? "read" : ""}">${escapeHtml(notice.message)}<div class="notice-date">${formatDate(notice.createdAt)}</div></article>`).join("")
      : '<p class="empty-state">まだお知らせはありません。</p>';
    if (unread) list.insertAdjacentHTML("beforeend", '<button class="small-link" id="mark-read" type="button">すべて既読にする</button>');
    $("#mark-read")?.addEventListener("click", async () => {
      await fetch("/api/notifications", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ authorId, parkId }) });
      notices = notices.map((notice) => ({ ...notice, readAt: notice.readAt || new Date().toISOString() }));
      renderNotices();
    });
  }

  function openReport(point) {
    selectedPoint = point;
    $("#coordinates").textContent = `${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}`;
    $("#report-error").textContent = "";
    $("#report-title").value = "";
    $("#report-memo").value = "";
    $("#report-overlay").classList.remove("hidden");
    setTimeout(() => $("#report-title").focus(), 40);
  }

  map.on("click", (event) => {
    if (event.originalEvent.target.closest(".leaflet-marker-icon, .leaflet-popup, .leaflet-control")) return;
    openReport({ lat: event.latlng.lat, lng: event.latlng.lng });
  });

  $("#report-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = $("#submit-report");
    button.disabled = true;
    button.textContent = "送信中…";
    $("#report-error").textContent = "";
    const body = {
      ...selectedPoint,
      type: document.querySelector('input[name="danger-type"]:checked').value,
      title: $("#report-title").value.trim(),
      memo: $("#report-memo").value.trim(),
      authorId,
      parkId,
    };
    try {
      const response = await fetch("/api/reports", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "投稿できませんでした。");
      $("#report-overlay").classList.add("hidden");
      window.alert("投稿を受け付けました。管理者が確認すると地図に公開されます。");
      await refresh();
    } catch (error) {
      $("#report-error").textContent = error.message || "投稿に失敗しました。";
    } finally {
      button.disabled = false;
      button.textContent = "この場所に投稿する";
    }
  });

  async function loadAdminReports() {
    const response = await fetch(`/api/reports?parkId=${encodeURIComponent(parkId)}`, { cache: "no-store" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "投稿一覧を読み込めませんでした。");
    reports = data.reports || [];
    currentRole = data.role || "municipal";
    renderReports();
    const panel = $("#admin-reports");
    panel.innerHTML = reports.length ? reports.map((report) => {
      const status = report.status === "pending" ? "確認待ち" : report.status === "published" ? "公開中" : "差し戻し";
      if (currentRole === "police") return `<article class="admin-card" data-report="${escapeHtml(report.id)}"><div class="admin-meta"><span>不審者情報</span><span>${formatDate(report.createdAt)}</span></div><strong>${escapeHtml(report.title)}</strong><p class="popup-memo">${escapeHtml(report.memo || "詳細なし")}</p><label class="edit-label">見回り結果<textarea class="police-note edit-memo" maxlength="300" rows="2">${escapeHtml(report.policeNote || "")}</textarea></label><div class="admin-actions"><button class="publish-button" data-police-note="true" type="button">見回り結果を通知</button></div></article>`;
      return `<article class="admin-card" data-report="${escapeHtml(report.id)}"><div class="admin-meta"><span>${status}</span><span>${formatDate(report.createdAt)}</span></div><label class="edit-label">タイトル<input class="edit-title" maxlength="60" value="${escapeHtml(report.title)}"></label><label class="edit-label">メモ<textarea class="edit-memo" maxlength="400" rows="2">${escapeHtml(report.memo)}</textarea></label><div class="admin-fields"><label class="edit-label">優先度<select class="edit-priority"><option value="low" ${report.priority === "low" ? "selected" : ""}>通常</option><option value="medium" ${report.priority === "medium" ? "selected" : ""}>注意</option><option value="high" ${report.priority === "high" ? "selected" : ""}>優先確認</option></select></label><label class="edit-label">改善状況<select class="edit-progress"><option value="reported" ${report.progress === "reported" ? "selected" : ""}>確認中</option><option value="planned" ${report.progress === "planned" ? "selected" : ""}>改善予定</option><option value="in_progress" ${report.progress === "in_progress" ? "selected" : ""}>対応中</option><option value="resolved" ${report.progress === "resolved" ? "selected" : ""}>改善済み</option></select></label></div><div class="admin-actions"><button class="publish-button" data-status="published" type="button">修正・状況を保存して公開</button>${report.status !== "rejected" ? '<button class="reject-button" data-status="rejected" type="button">差し戻す</button>' : ""}</div></article>`;
    }).join("") : '<p class="empty-state">投稿はまだありません。</p>';
    if (currentRole === "municipal") {
      const response = await fetch(`/api/feedback?parkId=${encodeURIComponent(parkId)}`);
      if (response.ok) {
        const data = await response.json();
        panel.insertAdjacentHTML("beforeend", `<h3>利用者の声</h3>${data.feedback.length ? data.feedback.map((item) => `<article class="notice-item"><b>${escapeHtml(item.title)}</b><br>${escapeHtml(item.message)}<div class="notice-date">${formatDate(item.createdAt)}</div></article>`).join("") : '<p class="empty-state">フィードバックはまだありません。</p>'}`);
      }
    }
    panel.querySelectorAll("[data-status], [data-police-note]").forEach((button) => button.addEventListener("click", () => moderate(button)));
  }

  async function moderate(button) {
    const card = button.closest(".admin-card");
    const actionButtons = card.querySelectorAll("button");
    actionButtons.forEach((item) => { item.disabled = true; });
    $("#admin-error").textContent = "";
    try {
      const response = button.dataset.policeNote
        ? await fetch(`/api/reports/${encodeURIComponent(card.dataset.report)}/police-note`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ note: card.querySelector(".police-note").value }) })
        : await fetch(`/api/reports/${encodeURIComponent(card.dataset.report)}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: card.querySelector(".edit-title").value, memo: card.querySelector(".edit-memo").value, status: button.dataset.status, progress: card.querySelector(".edit-progress").value, priority: card.querySelector(".edit-priority").value }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "投稿を更新できませんでした。");
      await loadAdminReports();
      await refresh();
    } catch (error) {
      $("#admin-error").textContent = error.message || "投稿を更新できませんでした。";
      actionButtons.forEach((item) => { item.disabled = false; });
    }
  }

  $("#notices-button").addEventListener("click", () => $("#notice-panel").classList.toggle("hidden"));
  $("#admin-button").addEventListener("click", () => {
    $("#admin-error").textContent = "";
    $("#admin-overlay").classList.remove("hidden");
    $("#login-form").classList.toggle("hidden", isAdmin);
    $("#admin-reports").classList.toggle("hidden", !isAdmin);
    $("#admin-logout").classList.toggle("hidden", !isAdmin);
    $("#database-link").classList.toggle("hidden", !isAdmin || currentRole !== "municipal");
    if (isAdmin) loadAdminReports().catch((error) => { $("#admin-error").textContent = error.message; });
    $("#database-link").href = `/admin/database?park=${encodeURIComponent(parkId)}`;
  });
  $("#login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.currentTarget.querySelector("button");
    button.disabled = true;
    $("#admin-error").textContent = "";
    try {
      const response = await fetch("/api/admin/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: $("#admin-password").value, role: $("#admin-role").value }) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "ログインできませんでした。");
      isAdmin = true;
      $("#login-form").classList.add("hidden");
      $("#admin-reports").classList.remove("hidden");
      $("#admin-logout").classList.remove("hidden");
      $("#admin-password").value = "";
      await loadAdminReports();
      $("#database-link").classList.toggle("hidden", currentRole !== "municipal");
      $("#database-link").href = `/admin/database?park=${encodeURIComponent(parkId)}`;
    } catch (error) {
      $("#admin-error").textContent = error.message || "ログインできませんでした。";
    } finally { button.disabled = false; }
  });
  $("#admin-logout").addEventListener("click", async () => {
    await fetch("/api/admin/login", { method: "DELETE" });
    isAdmin = false;
    $("#admin-logout").classList.add("hidden");
    $("#admin-reports").classList.add("hidden");
    $("#database-link").classList.add("hidden");
    $("#login-form").classList.remove("hidden");
  });
  document.querySelectorAll("[data-close]").forEach((button) => button.addEventListener("click", () => $(`#${button.dataset.close}`).classList.add("hidden")));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") document.querySelectorAll(".overlay:not(.hidden), .floating-panel:not(.hidden)").forEach((panel) => panel.classList.add("hidden"));
  });

  renderLegend();
  refresh();
  parkSelect.addEventListener("change", () => {
    const nextParams = new URLSearchParams(window.location.search);
    nextParams.set("park", parkSelect.value);
    nextParams.delete("lat"); nextParams.delete("lng");
    window.location.search = nextParams.toString();
  });
  const qrLat = Number(params.get("lat"));
  const qrLng = Number(params.get("lng"));
  if (params.has("lat") && params.has("lng") && Number.isFinite(qrLat) && Number.isFinite(qrLng) && Math.abs(qrLat) <= 90 && Math.abs(qrLng) <= 180) {
    map.setView([qrLat, qrLng], 18);
    window.setTimeout(() => openReport({ lat: qrLat, lng: qrLng }), 350);
  }
  window.setInterval(refresh, 20000);
})();
