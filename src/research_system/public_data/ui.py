"""Same-origin owner UI for bounded public YouTube observations."""

PUBLIC_DATA_PAGE = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Research Public Data</title>
  <style>
    :root { color-scheme:light; --ink:#17202a; --muted:#667085; --line:#d7dee7; --bg:#f4f7fa; --panel:#fff; --accent:#0f766e; --blue:#155eef; --bad:#b42318; --warn:#b54708; --good:#027a48; }
    * { box-sizing:border-box; }
    html, body { margin:0; min-width:0; overflow-x:hidden; }
    body { background:var(--bg); color:var(--ink); font-family:Arial, Helvetica, sans-serif; }
    a { color:var(--blue); }
    button, input, select, textarea { font:inherit; }
    button, .button { min-height:40px; border:1px solid var(--accent); border-radius:6px; padding:8px 14px; color:#fff; background:var(--accent); cursor:pointer; }
    button.secondary, .button.secondary { color:#243b53; background:#fff; border-color:#b8c4d1; }
    button:disabled { cursor:not-allowed; opacity:.55; }
    button:focus-visible, input:focus-visible, select:focus-visible, a:focus-visible { outline:3px solid rgba(21,94,239,.28); outline-offset:2px; }
    input, select, textarea { width:100%; min-width:0; min-height:40px; border:1px solid #b8c4d1; border-radius:5px; padding:8px 10px; background:#fff; color:var(--ink); }
    textarea { min-height:132px; resize:vertical; }
    input[type="checkbox"] { width:18px; min-height:18px; }
    label { display:block; margin-bottom:5px; font-size:13px; font-weight:700; color:#344054; }
    h1, h2, h3 { margin-top:0; overflow-wrap:normal; word-break:normal; }
    h1 { margin-bottom:4px; font-size:24px; }
    h2 { margin-bottom:14px; font-size:18px; }
    h3 { margin-bottom:7px; font-size:15px; }
    .topbar { position:sticky; top:0; z-index:5; border-bottom:1px solid var(--line); background:#fff; }
    .topbar-inner { max-width:1500px; margin:0 auto; padding:14px 22px; display:flex; align-items:center; justify-content:space-between; gap:16px; }
    .topbar a { text-decoration:none; font-weight:700; }
    .layout { width:min(1500px, 100%); margin:0 auto; padding:20px 22px 36px; display:grid; grid-template-columns:minmax(0, 1fr); gap:16px; }
    .panel { min-width:0; border:1px solid var(--line); border-radius:7px; padding:18px; background:var(--panel); box-shadow:0 1px 2px rgba(16,24,40,.04); }
    .grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 310px), 1fr)); gap:12px; }
    .fields { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 210px), 1fr)); gap:12px; }
    .row { display:flex; align-items:center; flex-wrap:wrap; gap:10px; }
    .split { display:flex; align-items:flex-start; justify-content:space-between; gap:14px; min-width:0; }
    .card { min-width:0; border:1px solid #e1e7ef; border-radius:6px; padding:14px; background:#fbfcfe; }
    .meta { color:var(--muted); font-size:13px; line-height:1.45; }
    .mono { font-family:Consolas, monospace; overflow-wrap:anywhere; word-break:break-word; }
    .pill { display:inline-flex; max-width:100%; border-radius:999px; padding:4px 9px; font-size:12px; font-weight:700; background:#eef2f6; color:#344054; overflow-wrap:normal; word-break:normal; }
    .pill.good { background:#ecfdf3; color:var(--good); }
    .pill.warn { background:#fffaeb; color:var(--warn); }
    .pill.bad { background:#fef3f2; color:var(--bad); }
    .status { min-height:20px; margin-top:10px; color:var(--muted); font-size:13px; }
    .status.error { color:var(--bad); }
    .table-wrap { width:100%; overflow-x:auto; border:1px solid var(--line); border-radius:6px; }
    table { width:100%; border-collapse:collapse; font-size:13px; }
    th, td { padding:10px; border-bottom:1px solid #e8edf3; text-align:left; vertical-align:top; overflow-wrap:normal; word-break:normal; }
    th { color:#475467; background:#f8fafc; white-space:nowrap; }
    td.machine { max-width:260px; font-family:Consolas, monospace; overflow-wrap:anywhere; word-break:break-word; }
    tbody tr:last-child td { border-bottom:0; }
    .empty { padding:16px; color:var(--muted); text-align:center; }
    .dataset-select { width:18px; min-height:18px; }
    .notice { border-left:3px solid var(--blue); padding:9px 11px; background:#f5f8ff; color:#344054; font-size:13px; line-height:1.45; }
    .job-channel-list { display:grid; gap:12px; margin-top:14px; }
    .job-channel-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 250px), 1fr)); gap:10px; margin-top:10px; }
    .job-channel-result { min-width:0; border-left:3px solid #b8c4d1; padding:10px 11px; background:#fff; }
    .job-channel-result h3 { overflow-wrap:normal; word-break:normal; }
    .job-channel-result .machine { display:block; max-width:100%; overflow-wrap:anywhere; word-break:break-word; }
    details { min-width:0; }
    summary { cursor:pointer; font-weight:700; }
    @media (max-width:760px) {
      .topbar-inner, .layout { padding-left:14px; padding-right:14px; }
      .split { display:block; }
      .split > :last-child { margin-top:10px; }
      .row > button { width:100%; }
      .panel { padding:14px; }
      th, td { min-width:130px; }
    }
  </style>
</head>
<body>
  <header class="topbar"><div class="topbar-inner"><div><h1>Public Data</h1><div class="meta">Research System</div></div><div class="row"><a href="/research-modes">Research Modes</a><a href="/">Back to workspace</a></div></div></header>
  <main class="layout">
    <section class="panel" aria-labelledby="connectionHeading">
      <div class="split"><div><h2 id="connectionHeading">Public Connection</h2><div id="connectionSummary" class="meta">Loading...</div></div><div id="connectionPill" class="pill">CHECKING</div></div>
      <form id="connectionForm" autocomplete="off" style="margin-top:14px">
        <div class="fields"><div><label for="apiKey">YouTube Data API key</label><input id="apiKey" name="api_key" type="password" autocomplete="new-password" required></div></div>
        <div class="row" style="margin-top:12px"><button type="submit">Save securely</button><button id="revokeButton" class="secondary" type="button">Revoke</button></div>
      </form>
      <div id="connectionStatus" class="status" role="status"></div>
    </section>

    <section class="panel" aria-labelledby="sourceHeading">
      <h2 id="sourceHeading">Research Sources</h2>
      <div class="grid">
        <form id="channelSourceForm" class="card">
          <h3>Channel source</h3>
          <div><label for="channelLabel">Label</label><input id="channelLabel" required maxlength="120"></div>
          <div style="margin-top:10px"><label for="channelReference">Channel URL, handle, or ID</label><input id="channelReference" required maxlength="300"></div>
          <button type="submit" style="margin-top:12px">Register channel</button>
        </form>
        <form id="querySourceForm" class="card">
          <h3>Market query source</h3>
          <div class="fields"><div><label for="queryLabel">Label</label><input id="queryLabel" required maxlength="120"></div><div><label for="marketQuery">Query</label><input id="marketQuery" required maxlength="240"></div><div><label for="regionCode">Region</label><input id="regionCode" value="US" maxlength="2" required></div><div><label for="languageCode">Language</label><input id="languageCode" value="en" maxlength="2" required></div><div><label for="resultTarget">Result target</label><input id="resultTarget" type="number" min="1" max="50" value="10" required></div></div>
          <button type="submit" style="margin-top:12px">Register query</button>
        </form>
      </div>
      <div id="sourceStatus" class="status" role="status"></div>
      <div id="sourceList" class="grid" style="margin-top:12px"></div>
    </section>

    <section class="panel" aria-labelledby="collectionHeading">
      <h2 id="collectionHeading">New Collection</h2>
      <form id="collectionForm">
        <div class="fields"><div><label for="collectionSource">Source</label><select id="collectionSource" required></select></div><div><label for="requestBudget">Request budget</label><input id="requestBudget" type="number" min="1" max="100" value="20" required></div><div><label for="maxPages">Maximum pages</label><input id="maxPages" type="number" min="1" max="50" value="5" required></div><div><label for="maxResults">Maximum results</label><input id="maxResults" type="number" min="1" max="50" value="10" required></div></div>
        <button id="collectButton" type="submit" style="margin-top:12px">Start public snapshot</button>
      </form>
      <div id="collectionStatus" class="status" role="status"></div>
    </section>

    <section class="panel" aria-labelledby="bulkHeading">
      <h2 id="bulkHeading">Bulk URL Import</h2>
      <div class="notice">The public-view threshold is a technical inclusion filter. It is not an automatic viral or outlier classification.</div>
      <form id="bulkPreviewForm" style="margin-top:14px">
        <div><label for="bulkInput">YouTube channel and video references, one per line</label><textarea id="bulkInput" maxlength="1000000" placeholder="Paste public YouTube channel or video references"></textarea></div>
        <div class="fields" style="margin-top:10px">
          <div><label for="bulkFile">UTF-8 TXT or CSV file</label><input id="bulkFile" type="file" accept=".txt,.csv,text/plain,text/csv"></div>
          <div><label for="bulkFormat">Input format</label><select id="bulkFormat"><option value="TEXT">Multiline text</option><option value="TXT">TXT</option><option value="CSV">CSV</option></select></div>
          <div><label for="bulkCsvColumn">CSV URL/identity column</label><input id="bulkCsvColumn" maxlength="120" placeholder="Auto-detect common header"></div>
        </div>
        <button type="submit" style="margin-top:12px">Create local preview</button>
      </form>
      <div id="bulkStatus" class="status" role="status"></div>
      <div id="bulkSummary" style="margin-top:12px"></div>
      <div id="bulkRows" style="margin-top:12px"></div>
      <div id="bulkActions" class="card" style="display:none;margin-top:12px">
        <div class="fields">
          <div><label for="bulkResolutionBudget">Resolution request budget</label><input id="bulkResolutionBudget" type="number" min="1" max="100" value="25"></div>
          <div><label for="bulkCatalogLimit">Channel candidate catalog limit</label><select id="bulkCatalogLimit"><option value="25">Latest 25 videos</option><option value="50">Latest 50 videos</option><option value="100">Latest 100 videos</option><option value="ALL">All within budget</option></select></div>
          <div><label for="bulkRequestBudget">Collection hard request budget</label><input id="bulkRequestBudget" type="number" min="1" max="100" value="20"></div>
          <div><label for="bulkMaxPages">Maximum pages per channel</label><input id="bulkMaxPages" type="number" min="1" max="50" value="1"></div>
        </div>
        <div class="row" style="margin-top:12px">
          <label class="row" style="margin:0"><input id="bulkPlaylists" type="checkbox"> Include public playlists and bounded membership</label>
          <label class="row" style="margin:0"><input id="bulkThresholdEnabled" type="checkbox" checked> Apply minimum public views</label>
        </div>
        <div class="fields" style="margin-top:10px">
          <div><label for="bulkMinimumViews">Minimum public views (strictly greater than)</label><input id="bulkMinimumViews" type="number" min="0" value="1000"></div>
          <div><label for="bulkConfirmation">Authorization confirmation</label><input id="bulkConfirmation" autocomplete="off" placeholder="CONFIRM_BULK_PUBLIC_COLLECTION"></div>
        </div>
        <div id="bulkConfirmationSummary" class="meta" style="margin-top:10px"></div>
        <div class="row" style="margin-top:12px"><button id="bulkResolveButton" type="button">Resolve official identities</button><button id="bulkCollectButton" type="button" disabled>Confirm and collect</button></div>
      </div>
      <div id="bulkHistory" class="grid" style="margin-top:12px"></div>
    </section>

    <section class="panel" aria-labelledby="jobsHeading"><h2 id="jobsHeading">Collection Jobs</h2><div id="jobTable"></div></section>

    <section class="panel" aria-labelledby="datasetsHeading">
      <div class="split"><h2 id="datasetsHeading">Public Datasets</h2><button id="exportButton" type="button">Export selected</button></div>
      <div id="exportStatus" class="status" role="status"></div>
      <div id="datasetList" class="grid"></div>
    </section>

    <section class="panel" aria-labelledby="exportsHeading"><h2 id="exportsHeading">Public Data Packs</h2><div id="exportList" class="grid"></div></section>
  </main>
  <script>
    const state = { sources: [], datasets: [], bulkBatch: null };
    const byId = (id) => document.getElementById(id);
    const escapeHtml = (value) => String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
    const statusClass = (value) => ["READY", "COMPLETED"].includes(String(value).toUpperCase()) ? "good" : ["FAILED"].includes(String(value).toUpperCase()) ? "bad" : "warn";
    const pill = (value) => `<span class="pill ${statusClass(value)}">${escapeHtml(value || "UNKNOWN")}</span>`;
    async function api(path, options = {}) {
      const response = await fetch(path, { headers:{"Content-Type":"application/json"}, ...options });
      const data = await response.json();
      if (!response.ok) { const error = new Error(data?.error?.message || "Request failed"); error.code = data?.error?.code; throw error; }
      return data;
    }
    function message(id, text, error = false) { const node=byId(id); node.textContent=text; node.className=`status${error ? " error" : ""}`; }
    async function loadConnection() {
      const data = await api("/api/v2/public-data/connection"); const c=data.connection;
      byId("connectionPill").className=`pill ${c.ready ? "good" : "warn"}`; byId("connectionPill").textContent=c.ready ? "READY" : "NOT CONFIGURED";
      byId("connectionSummary").textContent=`Public access | ${c.request_count} requests | ${c.quota_units} estimated quota units | Last used: ${c.last_used_at || "Never"}`;
      byId("revokeButton").disabled=!c.configured;
    }
    async function loadSources() {
      const data=await api("/api/v2/public-data/sources"); state.sources=data.sources || [];
      byId("sourceList").innerHTML=state.sources.length ? state.sources.map(s=>`<article class="card"><div class="split"><div><h3>${escapeHtml(s.label)}</h3><div class="meta">${escapeHtml(s.source_mode === "CHANNEL" ? s.canonical_channel_id : s.canonical_query)}</div></div>${pill(s.active ? "ACTIVE" : "INACTIVE")}</div><div class="meta mono" style="margin-top:8px">${escapeHtml(s.source_id)}</div></article>`).join("") : `<div class="empty">No sources registered.</div>`;
      byId("collectionSource").innerHTML=state.sources.length ? state.sources.map(s=>`<option value="${escapeHtml(s.source_id)}">${escapeHtml(s.label)} (${escapeHtml(s.source_mode)})</option>`).join("") : `<option value="">No sources available</option>`;
      byId("collectButton").disabled=!state.sources.length;
    }
    async function loadJobs() {
      const data=await api("/api/v2/public-data/jobs"); const jobs=(data.jobs || []).slice().reverse();
      const shown = value => value === null || value === undefined || value === "" ? "Unavailable" : escapeHtml(value);
      const resources = value => value && Object.keys(value).length ? Object.entries(value).map(([key, item]) => `${escapeHtml(key)}: ${shown(item)}`).join(" | ") : "Unavailable";
      const perChannel = job => {
        const values=Array.isArray(job.per_channel_results) ? job.per_channel_results : [];
        const datasetLink=job.result_dataset_id ? `<a href="#datasetsHeading">Dataset ${escapeHtml(job.result_dataset_id)}</a>` : "";
        const body=values.length ? `<div class="job-channel-grid">${values.map(item=>`<div class="job-channel-result"><div class="split"><div><h3>${shown(item.channel_title)}</h3><span class="meta machine">${shown(item.canonical_channel_id)}</span></div>${pill(item.completion_state)}</div><div class="meta" style="margin-top:8px">Candidates: ${shown(item.candidate_videos)}<br>Qualified: ${shown(item.qualifying_videos)}<br>Filtered below threshold: ${shown(item.filtered_below_threshold_videos)}<br>View count unavailable: ${shown(item.unavailable_view_counts)}<br>Deleted/private/unavailable: ${shown(item.deleted_private_unavailable)}<br>Channel phase: ${shown(item.channel_phase)}</div></div>`).join("")}</div>` : `<div class="empty">Per-channel counters: Unavailable</div>`;
        return `<article class="card"><div class="split"><div><h3>${shown(job.source_label)}</h3><div class="meta">Canonical per-channel collection results</div></div><div>${pill(job.status)}${datasetLink ? `<div class="meta" style="margin-top:7px">${datasetLink}</div>` : ""}</div></div>${body}</article>`;
      };
      const table=jobs.length ? `<div class="table-wrap"><table><thead><tr><th>Status</th><th>Source</th><th>Phase</th><th>Requests</th><th>Pages/resources</th><th>Updated</th><th>Checkpoint</th><th>Action</th></tr></thead><tbody>${jobs.map(j=>`<tr><td>${pill(j.status)}</td><td>${escapeHtml(j.source_label)}</td><td>${shown(j.phase)}</td><td>${shown(j.official_request_count)} / ${shown(j.request_budget)}</td><td>${shown(j.pages)} / <span class="machine">${resources(j.resource_counts)}</span></td><td>${shown(j.updated_at || j.completed_at)}</td><td>${j.checkpoint_available ? `Yes (${j.resumable ? "resumable" : "not resumable"})` : "No"}<br><span class="meta">${j.counter_history_complete === false ? "Historical counters unavailable" : ""}</span></td><td>${j.status === "RUNNING" ? `<button class="secondary" data-cancel-job="${escapeHtml(j.job_id)}">Cancel</button>` : j.resumable ? `<button class="secondary" data-resume-job="${escapeHtml(j.job_id)}">Resume</button>` : "-"}<details style="margin-top:6px"><summary>Audit</summary><div class="meta" style="margin-top:6px">Failure: ${shown(j.failure_summary)}<br>Diagnostic: ${shown(j.diagnostic_id)}</div></details></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">No collection jobs.</div>`;
      const channelSections=jobs.filter(j=>j.collection_type === "BULK_PUBLIC_URL_SEED").map(perChannel).join("");
      byId("jobTable").innerHTML=table+(channelSections ? `<div class="job-channel-list">${channelSections}</div>` : "");
    }
    async function loadDatasets() {
      const data=await api("/api/v2/public-data/datasets"); state.datasets=data.datasets || [];
      byId("datasetList").innerHTML=state.datasets.length ? state.datasets.slice().reverse().map(d=>`<article class="card"><div class="split"><div><h3>Public snapshot</h3><div class="meta">Collected ${escapeHtml(d.collected_at)}</div></div><input class="dataset-select" type="checkbox" aria-label="Select dataset" value="${escapeHtml(d.dataset_id)}"></div><div class="meta mono" style="margin-top:9px">${escapeHtml(d.dataset_id)}</div><details style="margin-top:10px"><summary>Lineage</summary><div class="meta" style="margin-top:8px">Access: ${escapeHtml(d.data_access_classification)}<br>Parent: ${escapeHtml(d.parent_dataset_id || "None")}<br>Integrity: ${escapeHtml(d.integrity_status)}</div></details><button class="secondary" data-view-dataset="${escapeHtml(d.dataset_id)}" style="margin-top:10px">View coverage</button><div class="meta" data-dataset-detail="${escapeHtml(d.dataset_id)}" style="margin-top:8px"></div></article>`).join("") : `<div class="empty">No public datasets.</div>`;
    }
    async function loadExports() {
      const data=await api("/api/v2/public-data/exports"); const exports=data.exports || [];
      byId("exportList").innerHTML=exports.length ? exports.slice().reverse().map(e=>`<article class="card"><div class="split"><div><h3>Public Data Pack</h3><div class="meta">${escapeHtml(e.dataset_ids.length)} dataset(s)</div></div>${pill(e.status)}</div><div class="meta mono" style="margin-top:8px">${escapeHtml(e.zip_sha256)}</div><a class="button secondary" style="display:inline-flex;align-items:center;text-decoration:none;margin-top:10px" href="${escapeHtml(e.download_url)}">Download ZIP</a></article>`).join("") : `<div class="empty">No exports.</div>`;
    }
    function canonicalBulkRowDetails(batch, row) {
      const sourceType=String(row.canonical_source_type || "");
      const canonicalId=sourceType === "VIDEO" ? row.canonical_video_id : row.canonical_channel_id;
      const resolved=sourceType === "VIDEO"
        ? batch.resolved_videos?.[row.canonical_video_id]
        : batch.resolved_channels?.[row.canonical_channel_id];
      const title=resolved?.snippet?.title || row.owner_readable_title || "Title unavailable";
      const officialHandle=sourceType === "CHANNEL"
        ? (resolved?.snippet?.customUrl || "Handle unavailable")
        : "Not applicable";
      const duplicateGroup=canonicalId
        ? `${sourceType.toLowerCase()}:${canonicalId}`
        : "Unavailable";
      return { canonicalId, title, officialHandle, duplicateGroup };
    }
    function renderBulk(batch) {
      state.bulkBatch=batch;
      byId("bulkActions").style.display="block";
      const totals=batch.totals || {};
      const resolution=batch.resolution || {};
      const counters=batch.collection_state?.counters || {};
      const estimated=batch.confirmation?.estimated_request_maximum ?? resolution.estimated_collection_request_maximum ?? "Pending";
      byId("bulkSummary").innerHTML=`<div class="card"><div class="split"><div><h3>${escapeHtml(batch.status)}</h3><div class="meta">Rows: ${escapeHtml(totals.total_rows || 0)} | Channels: ${escapeHtml(totals.candidate_channels || 0)} | Videos: ${escapeHtml(totals.candidate_videos || 0)} | Duplicates: ${escapeHtml(totals.duplicates || 0)} | Invalid: ${escapeHtml(totals.invalid_rows || 0)} | Unsupported: ${escapeHtml(totals.unsupported_rows || 0)} | Resolution required: ${escapeHtml(totals.rows_requiring_official_resolution || 0)}</div></div>${pill(resolution.status || "NOT_REQUESTED")}</div><div class="meta" style="margin-top:8px">Official resolution requests: ${escapeHtml(resolution.official_request_count || 0)} | Canonical channels: ${escapeHtml(resolution.canonical_channel_count || 0)} | Direct videos: ${escapeHtml(resolution.canonical_direct_video_count || 0)} | Estimated collection maximum: ${escapeHtml(estimated)}</div><div class="meta" style="margin-top:6px">Candidate videos scanned: ${escapeHtml(counters.candidate_videos_resolved ?? "Pending")} | Threshold-qualified: ${escapeHtml(counters.qualifying_videos_collected ?? "Pending")} | Filtered below threshold: ${escapeHtml(counters.videos_filtered_below_view_threshold ?? "Pending")} | View count unavailable: ${escapeHtml(counters.videos_with_unavailable_view_count ?? "Pending")}</div></div>`;
      const shown=value=>value === null || value === undefined || value === "" ? "-" : escapeHtml(value);
      byId("bulkRows").innerHTML=`<div class="table-wrap"><table><thead><tr><th>Row</th><th>Input</th><th>Detected</th><th>Local identity</th><th>Status</th><th>Canonical title</th><th>Canonical ID</th><th>Official handle</th><th>Duplicate group</th><th>Resolution required</th><th>Resolution outcome</th><th>Duplicate row</th><th>Collection outcome</th></tr></thead><tbody>${(batch.rows || []).map(row=>{const details=canonicalBulkRowDetails(batch,row);return `<tr><td>${shown(row.input_row_number)}</td><td class="machine">${shown(row.sanitized_original_input)}</td><td>${shown(row.detected_input_type)}</td><td class="machine">${shown(row.locally_normalized_identity)}</td><td>${shown(row.validity_status)}</td><td>${shown(details.title)}</td><td class="machine">${shown(details.canonicalId)}</td><td class="machine">${shown(details.officialHandle)}</td><td class="machine">${shown(details.duplicateGroup)}</td><td>${row.resolution_required ? "YES" : "NO"}</td><td>${shown(row.resolution_status || row.validity_status)}</td><td>${shown(row.duplicate_of_row)}</td><td>${shown(row.collection_status)}${row.missing_or_failure_reason ? `<br><span class="meta">${shown(row.missing_or_failure_reason)}</span>` : ""}</td></tr>`;}).join("")}</tbody></table></div>`;
      byId("bulkResolveButton").disabled=batch.status !== "LOCAL_PREVIEW";
      byId("bulkCollectButton").disabled=batch.status !== "RESOLVED";
      updateBulkConfirmationSummary();
    }
    function updateBulkConfirmationSummary() {
      const channels=Number(state.bulkBatch?.resolution?.canonical_channel_count || 0);
      const limit=byId("bulkCatalogLimit").value;
      const pages=limit === "ALL" ? Number(byId("bulkMaxPages").value || 1) : Math.ceil(Number(limit) / 50);
      const budget=Number(byId("bulkRequestBudget").value || 0);
      const estimate=Math.min(budget, channels * pages * 2 + (byId("bulkPlaylists").checked ? channels * 2 : 0));
      const threshold=byId("bulkThresholdEnabled").checked ? `public viewCount > ${byId("bulkMinimumViews").value}` : "disabled";
      byId("bulkConfirmationSummary").textContent=`Candidate catalog: ${limit} | Estimated collection requests: up to ${estimate} | Hard budget: ${budget} | Public-view inclusion rule: ${threshold}`;
    }
    async function loadBulkBatches() {
      const data=await api("/api/v2/public-data/bulk"); const batches=data.batches || [];
      byId("bulkHistory").innerHTML=batches.length ? batches.slice().reverse().map(batch=>`<article class="card"><div class="split"><div><h3>Bulk seed batch</h3><div class="meta">${escapeHtml(batch.created_at)} | ${escapeHtml((batch.rows || []).length)} row(s)</div></div>${pill(batch.status)}</div><button class="secondary" data-view-bulk="${escapeHtml(batch.batch_id)}" style="margin-top:10px">View batch</button></article>`).join("") : `<div class="empty">No bulk URL batches.</div>`;
    }
    async function refresh() { await Promise.all([loadConnection(), loadSources(), loadJobs(), loadDatasets(), loadExports(), loadBulkBatches()]); }
    byId("connectionForm").addEventListener("submit", async (event)=>{ event.preventDefault(); const input=byId("apiKey"); try { await api("/api/v2/public-data/connection", {method:"POST", body:JSON.stringify({api_key:input.value})}); input.value=""; message("connectionStatus", "Credential saved in the Research secure store."); await loadConnection(); } catch(error) { input.value=""; message("connectionStatus", error.message, true); } });
    byId("revokeButton").addEventListener("click", async ()=>{ try { await api("/api/v2/public-data/connection/revoke", {method:"POST", body:"{}"}); message("connectionStatus", "Credential revoked."); await loadConnection(); } catch(error) { message("connectionStatus", error.message, true); } });
    byId("channelSourceForm").addEventListener("submit", async (event)=>{ event.preventDefault(); try { await api("/api/v2/public-data/sources", {method:"POST", body:JSON.stringify({source_mode:"CHANNEL",label:byId("channelLabel").value,channel:byId("channelReference").value})}); event.target.reset(); message("sourceStatus", "Channel source registered. No collection was started."); await loadSources(); } catch(error) { message("sourceStatus", error.message, true); } });
    byId("querySourceForm").addEventListener("submit", async (event)=>{ event.preventDefault(); try { await api("/api/v2/public-data/sources", {method:"POST", body:JSON.stringify({source_mode:"MARKET_QUERY",label:byId("queryLabel").value,query:byId("marketQuery").value,region_code:byId("regionCode").value,relevance_language:byId("languageCode").value,result_target:Number(byId("resultTarget").value)})}); event.target.reset(); byId("regionCode").value="US"; byId("languageCode").value="en"; byId("resultTarget").value="10"; message("sourceStatus", "Market query registered. No collection was started."); await loadSources(); } catch(error) { message("sourceStatus", error.message, true); } });
    byId("collectionForm").addEventListener("submit", async (event)=>{ event.preventDefault(); const button=byId("collectButton"); button.disabled=true; message("collectionStatus", "Collecting one bounded public snapshot..."); try { const result=await api("/api/v2/public-data/collections", {method:"POST", body:JSON.stringify({source_id:byId("collectionSource").value,request_budget:Number(byId("requestBudget").value),max_pages:Number(byId("maxPages").value),max_results:Number(byId("maxResults").value)})}); message("collectionStatus", `Collection ${result.job.status.toLowerCase()} with ${result.job.official_request_count} official request(s).`); await refresh(); } catch(error) { message("collectionStatus", error.message, true); } finally { button.disabled=!state.sources.length; } });
    byId("bulkPreviewForm").addEventListener("submit", async (event)=>{ event.preventDefault(); try { const file=byId("bulkFile").files[0]; if (file && file.size > 1000000) throw new Error("The selected file exceeds the 1 MB limit."); const text=file ? await file.text() : byId("bulkInput").value; let format=byId("bulkFormat").value; if (file && file.name.toLowerCase().endsWith(".csv")) format="CSV"; else if (file) format="TXT"; const batch=await api("/api/v2/public-data/bulk/preview",{method:"POST",body:JSON.stringify({input_text:text,input_format:format,csv_column:byId("bulkCsvColumn").value})}); renderBulk(batch); message("bulkStatus","Local preview created. No official request was made."); await loadBulkBatches(); } catch(error) { message("bulkStatus",error.message,true); } });
    byId("bulkResolveButton").addEventListener("click", async ()=>{ if (!state.bulkBatch) return; try { const batch=await api(`/api/v2/public-data/bulk/${encodeURIComponent(state.bulkBatch.batch_id)}/resolve`,{method:"POST",body:JSON.stringify({request_budget:Number(byId("bulkResolutionBudget").value)})}); renderBulk(batch); message("bulkStatus","Official identities resolved. Collection has not started."); await Promise.all([loadConnection(),loadBulkBatches()]); } catch(error) { message("bulkStatus",error.message,true); } });
    byId("bulkThresholdEnabled").addEventListener("change", ()=>{ byId("bulkMinimumViews").disabled=!byId("bulkThresholdEnabled").checked; updateBulkConfirmationSummary(); });
    for (const id of ["bulkCatalogLimit","bulkRequestBudget","bulkMaxPages","bulkPlaylists","bulkMinimumViews"]) byId(id).addEventListener("change", updateBulkConfirmationSummary);
    byId("bulkCollectButton").addEventListener("click", async ()=>{ if (!state.bulkBatch) return; try { const result=await api(`/api/v2/public-data/bulk/${encodeURIComponent(state.bulkBatch.batch_id)}/collect`,{method:"POST",body:JSON.stringify({confirmation:byId("bulkConfirmation").value,catalog_limit:byId("bulkCatalogLimit").value,request_budget:Number(byId("bulkRequestBudget").value),max_pages:Number(byId("bulkMaxPages").value),include_playlists:byId("bulkPlaylists").checked,minimum_public_views_enabled:byId("bulkThresholdEnabled").checked,minimum_public_views:Number(byId("bulkMinimumViews").value)})}); renderBulk(result.batch); message("bulkStatus",`Bulk collection ${result.job.status.toLowerCase()} with ${result.job.official_request_count} official collection request(s).`); await refresh(); } catch(error) { message("bulkStatus",error.message,true); } });
    byId("bulkHistory").addEventListener("click", async (event)=>{ const button=event.target.closest("[data-view-bulk]"); if (!button) return; try { renderBulk(await api(`/api/v2/public-data/bulk/${encodeURIComponent(button.dataset.viewBulk)}`)); } catch(error) { message("bulkStatus",error.message,true); } });
    byId("exportButton").addEventListener("click", async ()=>{ const selected=[...document.querySelectorAll(".dataset-select:checked")].map(node=>node.value); try { const result=await api("/api/v2/public-data/exports", {method:"POST", body:JSON.stringify({dataset_ids:selected})}); message("exportStatus", "Public Data Pack is ready."); await loadExports(); window.location.href=result.download_url; } catch(error) { message("exportStatus", error.message, true); } });
    byId("jobTable").addEventListener("click", async (event)=>{ const cancel=event.target.closest("[data-cancel-job]"); const resume=event.target.closest("[data-resume-job]"); try { if (cancel) await api(`/api/v2/public-data/collections/${encodeURIComponent(cancel.dataset.cancelJob)}/cancel`,{method:"POST",body:"{}"}); if (resume) await api(`/api/v2/public-data/collections/${encodeURIComponent(resume.dataset.resumeJob)}/resume`,{method:"POST",body:"{}"}); await loadJobs(); } catch(error) { message("collectionStatus",error.message,true); } });
    byId("datasetList").addEventListener("click", async (event)=>{ const button=event.target.closest("[data-view-dataset]"); if (!button) return; const id=button.dataset.viewDataset; const target=document.querySelector(`[data-dataset-detail="${CSS.escape(id)}"]`); try { const detail=await api(`/api/v2/public-data/datasets/${encodeURIComponent(id)}`); const c=detail.coverage; target.innerHTML=`${pill(detail.manifest.completeness_status)}<br>Rows: ${escapeHtml(c.row_count)}<br>Collected: ${escapeHtml((c.collected_data_categories || []).join(", ") || "None")}<br>Unavailable: ${escapeHtml((c.unavailable_data_categories || []).join(", ") || "None")}`; } catch(error) { target.textContent=error.message; } });
    refresh().catch(error=>message("connectionStatus", error.message, true));
    setInterval(()=>loadJobs().catch(()=>{}), 1500);
  </script>
</body>
</html>
"""
