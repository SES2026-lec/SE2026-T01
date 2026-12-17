(() => {
  const $ = (selector) => document.querySelector(selector);
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const date = (value) => new Date(value).toLocaleString("ja-JP");
  let table = "reports";
  let page = 1;
  let searchTimer;
  const parkId = new URLSearchParams(location.search).get("park") || "serigaya";
  $("#db-park-select").value = parkId;

  async function loadSummary() {
    const response = await fetch(`/api/admin/database/summary?parkId=${encodeURIComponent(parkId)}`);
    if (response.status === 401) { location.href = "/"; return; }
    const data = await response.json();
    const cards = [
      ["確認待ち", data.reports.pending || 0], ["公開中", data.reports.published || 0],
      ["差し戻し", data.reports.rejected || 0], ["利用者の声", data.feedback],
      ["通知", data.notifications],
    ];
    $("#summary").innerHTML = cards.map(([label, value]) => `<article class="summary-card"><div class="summary-label">${label}</div><div class="summary-value">${Number(value).toLocaleString("ja-JP")}</div></article>`).join("");
  }

  function rowHtml(record) {
    if (table === "reports") {
      const status = { pending: "確認待ち", published: "公開中", rejected: "差し戻し" }[record.status] || record.status;
      const progress = { reported: "確認中", planned: "改善予定", in_progress: "対応中", resolved: "改善済み" }[record.progress] || record.progress;
      return `<article class="record-row"><div><p class="record-title">${esc(record.title)}</p><p class="record-message">${esc(record.memo || "詳細メモなし")}</p><div class="record-tags"><span class="record-tag">${status}</span><span class="record-tag">${progress}</span><span class="record-tag">優先度: ${esc(record.priority)}</span><span class="record-tag">${Number(record.lat).toFixed(5)}, ${Number(record.lng).toFixed(5)}</span></div><div class="record-meta">作成 ${date(record.createdAt)} ・ ID ${esc(record.id)}</div></div><button class="delete-button" data-id="${esc(record.id)}" type="button">投稿を削除</button></article>`;
    }
    if (table === "feedback") return `<article class="record-row"><div><p class="record-title">${esc(record.title)}</p><p class="record-message">${esc(record.message)}</p><div class="record-meta">${date(record.createdAt)} ・ 利用者 ${esc(record.authorId)}</div></div><button class="delete-button" data-id="${record.id}" type="button">削除</button></article>`;
    return `<article class="record-row"><div><p class="record-title">${esc(record.message)}</p><div class="record-meta">${date(record.createdAt)} ・ ${record.readAt ? "既読" : "未読"} ・ 利用者 ${esc(record.authorId)}</div></div><button class="delete-button" data-id="${record.id}" type="button">削除</button></article>`;
  }

  async function loadRecords() {
    $("#db-error").textContent = "";
    const params = new URLSearchParams({ table, page: String(page), q: $("#search").value, parkId });
    if (table === "reports") params.set("status", $("#status-filter").value);
    const response = await fetch(`/api/admin/database/records?${params}`);
    const data = await response.json();
    if (!response.ok) { $("#db-error").textContent = data.error || "読み込みに失敗しました。"; return; }
    $("#record-count").textContent = `${data.total.toLocaleString("ja-JP")}件`;
    $("#page-label").textContent = `${data.page} / ${data.pages} ページ`;
    $("#previous-page").disabled = page <= 1;
    $("#next-page").disabled = page >= data.pages;
    $("#record-list").innerHTML = data.records.length ? data.records.map(rowHtml).join("") : '<p class="empty-state">該当するデータはありません。</p>';
    document.querySelectorAll(".delete-button").forEach((button) => button.addEventListener("click", async () => {
      const noun = table === "reports" ? "投稿と関連通知・フィードバック" : table === "feedback" ? "フィードバック" : "通知";
      if (!confirm(`${noun}を完全に削除します。この操作は取り消せません。必要なら先にバックアップしてください。続けますか？`)) return;
      const result = await fetch(`/api/admin/database/${table}/${encodeURIComponent(button.dataset.id)}`, { method: "DELETE" });
      const body = await result.json();
      if (!result.ok) { $("#db-error").textContent = body.error || "削除に失敗しました。"; return; }
      await Promise.all([loadSummary(), loadRecords()]);
    }));
  }

  document.querySelectorAll("#table-tabs button").forEach((button) => button.addEventListener("click", () => {
    table = button.dataset.table; page = 1;
    document.querySelectorAll("#table-tabs button").forEach((item) => item.classList.toggle("active", item === button));
    $("#status-filter").classList.toggle("hidden", table !== "reports");
    $("#search").placeholder = table === "notifications" ? "通知文を検索" : "タイトル・内容を検索";
    loadRecords();
  }));
  $("#search").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { page = 1; loadRecords(); }, 250); });
  $("#status-filter").addEventListener("change", () => { page = 1; loadRecords(); });
  $("#previous-page").addEventListener("click", () => { page = Math.max(1, page - 1); loadRecords(); });
  $("#next-page").addEventListener("click", () => { page += 1; loadRecords(); });
  $("#db-park-select").addEventListener("change", () => { const params = new URLSearchParams(location.search); params.set("park", $("#db-park-select").value); location.search = params.toString(); });
  $("#csv-link").href = `/api/admin/database/export.csv?parkId=${encodeURIComponent(parkId)}`;
  $("#add-park-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    body.lat = Number(body.lat); body.lng = Number(body.lng);
    const response = await fetch("/api/admin/parks", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const result = await response.json();
    if (!response.ok) { $("#add-park-error").textContent = result.error || "追加できませんでした。"; return; }
    const url = new URL(location.href); url.searchParams.set("park", result.park.id); location.href = url.toString();
  });
  Promise.all([loadSummary(), loadRecords()]);
})();
