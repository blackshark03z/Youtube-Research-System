"""Same-origin owner UI for bounded public YouTube observations."""

PUBLIC_DATA_PAGE = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Research Public Data</title>
  <style>
    :root { color-scheme:light; --ink:#17202a; --muted:#667085; --line:#d7dee7; --bg:#f4f7fa; --panel:#fff; --soft:#fbfcfe; --accent:#0f766e; --blue:#155eef; --bad:#b42318; --warn:#b54708; --good:#027a48; }
    * { box-sizing:border-box; }
    html, body { margin:0; min-width:0; overflow-x:hidden; }
    body { background:var(--bg); color:var(--ink); font-family:Arial, Helvetica, sans-serif; }
    a { color:var(--blue); }
    button, input, select, textarea { font:inherit; }
    button, .button { min-height:40px; border:1px solid var(--accent); border-radius:6px; padding:8px 14px; color:#fff; background:var(--accent); cursor:pointer; text-decoration:none; display:inline-flex; align-items:center; justify-content:center; gap:7px; }
    button.secondary, .button.secondary { color:#243b53; background:#fff; border-color:#b8c4d1; }
    button:disabled { cursor:not-allowed; opacity:.55; }
    button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, a:focus-visible, summary:focus-visible { outline:3px solid rgba(21,94,239,.28); outline-offset:2px; }
    input, select, textarea { width:100%; min-width:0; min-height:40px; border:1px solid #b8c4d1; border-radius:5px; padding:8px 10px; background:#fff; color:var(--ink); }
    textarea { min-height:132px; resize:vertical; }
    input[type="checkbox"], input[type="radio"] { width:18px; min-height:18px; }
    label { display:block; margin-bottom:5px; font-size:13px; font-weight:700; color:#344054; }
    h1, h2, h3, p { overflow-wrap:normal; word-break:normal; }
    h1 { margin:0 0 4px; font-size:24px; }
    h2 { margin:0 0 8px; font-size:20px; }
    h3 { margin:0 0 7px; font-size:16px; }
    p { margin:0; line-height:1.45; }
    .topbar { position:sticky; top:0; z-index:5; border-bottom:1px solid var(--line); background:#fff; }
    .topbar-inner { max-width:1500px; margin:0 auto; padding:14px 22px; display:flex; align-items:center; justify-content:space-between; gap:16px; min-width:0; }
    .topbar a { text-decoration:none; font-weight:700; }
    .layout { width:min(1500px, 100%); margin:0 auto; padding:18px 22px 36px; display:grid; grid-template-columns:minmax(0, 230px) minmax(0, 1fr); gap:18px; }
    .data-nav { position:sticky; top:78px; align-self:start; min-width:0; border:1px solid var(--line); border-radius:7px; padding:10px; background:#fff; }
    .data-nav h2 { margin:0 0 8px; font-size:14px; color:#475467; }
    .data-nav-list { display:grid; gap:6px; }
    .data-nav a { min-width:0; border-radius:6px; padding:9px 10px; color:#344054; text-decoration:none; font-weight:700; overflow-wrap:normal; word-break:normal; }
    .data-nav a[aria-current="page"] { background:#e6fffb; color:#0f766e; }
    .content { min-width:0; display:grid; gap:16px; }
    .section { display:none; min-width:0; }
    .section.active { display:grid; gap:16px; }
    .panel { min-width:0; border:1px solid var(--line); border-radius:7px; padding:18px; background:var(--panel); box-shadow:0 1px 2px rgba(16,24,40,.04); }
    .panel-intro { margin-bottom:14px; color:var(--muted); font-size:14px; line-height:1.45; }
    .grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 320px), 1fr)); gap:12px; }
    .metric-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 150px), 1fr)); gap:10px; }
    .fields { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap:12px; }
    .row { display:flex; align-items:center; flex-wrap:wrap; gap:10px; min-width:0; }
    .split { display:flex; align-items:flex-start; justify-content:space-between; gap:14px; min-width:0; }
    .stack { display:grid; gap:12px; min-width:0; }
    .card { min-width:0; border:1px solid #e1e7ef; border-radius:6px; padding:14px; background:var(--soft); }
    .action-help { margin-top:6px; color:var(--muted); font-size:13px; line-height:1.4; }
    .meta { color:var(--muted); font-size:13px; line-height:1.45; }
    .mono { font-family:Consolas, monospace; overflow-wrap:anywhere; word-break:break-word; }
    .pill { display:inline-flex; max-width:100%; border-radius:999px; padding:4px 9px; font-size:12px; font-weight:700; background:#eef2f6; color:#344054; overflow-wrap:normal; word-break:normal; }
    .pill.good { background:#ecfdf3; color:var(--good); }
    .pill.warn { background:#fffaeb; color:var(--warn); }
    .pill.bad { background:#fef3f2; color:var(--bad); }
    .status { min-height:20px; margin-top:10px; color:var(--muted); font-size:13px; }
    .status.error { color:var(--bad); }
    .table-wrap { width:100%; overflow-x:auto; border:1px solid var(--line); border-radius:6px; }
    table { width:100%; border-collapse:collapse; font-size:13px; min-width:760px; }
    th, td { padding:10px; border-bottom:1px solid #e8edf3; text-align:left; vertical-align:top; overflow-wrap:normal; word-break:normal; }
    th { color:#475467; background:#f8fafc; white-space:nowrap; }
    td.machine { max-width:260px; font-family:Consolas, monospace; overflow-wrap:anywhere; word-break:break-word; }
    tbody tr:last-child td { border-bottom:0; }
    .empty { padding:16px; color:var(--muted); text-align:center; border:1px dashed #c8d3df; border-radius:6px; background:#fff; }
    .dataset-select { width:18px; min-height:18px; }
    .notice { border-left:3px solid var(--blue); padding:9px 11px; background:#f5f8ff; color:#344054; font-size:13px; line-height:1.45; }
    .primary-action { font-size:15px; font-weight:800; min-height:46px; }
    .plan-step { border-left:4px solid var(--accent); padding:14px; background:#fff; border-radius:6px; display:grid; gap:12px; min-width:0; }
    .plan-step h3 { font-size:18px; }
    .review-box { white-space:pre-wrap; border:1px solid var(--line); border-radius:6px; padding:12px; background:#fff; line-height:1.5; overflow-wrap:break-word; word-break:normal; }
    .step-picker { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 210px), 1fr)); gap:10px; }
    .choice { display:flex; align-items:flex-start; gap:9px; min-width:0; border:1px solid #d7dee7; border-radius:6px; padding:10px; background:#fff; }
    .choice strong { display:block; margin-bottom:2px; }
    .collection-panel { display:none; }
    .collection-panel.active { display:block; }
    .job-card-list { display:grid; gap:12px; }
    .job-channel-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 240px), 1fr)); gap:10px; margin-top:10px; }
    .job-channel-result { min-width:0; border-left:3px solid #b8c4d1; padding:10px 11px; background:#fff; }
    .job-channel-result .machine { display:block; max-width:100%; overflow-wrap:anywhere; word-break:break-word; }
    details { min-width:0; }
    summary { cursor:pointer; font-weight:700; }
    .settings-secret-form[hidden], .hidden { display:none !important; }
    @media (max-width:900px) {
      .layout { grid-template-columns:minmax(0, 1fr); padding-left:14px; padding-right:14px; }
      .data-nav { position:static; overflow-x:auto; }
      .data-nav-list { display:flex; gap:8px; min-width:max-content; }
      .data-nav a { white-space:nowrap; min-width:120px; text-align:center; }
    }
    @media (max-width:640px) {
      .topbar-inner { display:block; padding-left:14px; padding-right:14px; }
      .topbar-inner .row { margin-top:10px; }
      .split { display:block; }
      .split > :last-child { margin-top:10px; }
      .row > button { width:100%; }
      .row > .button { width:100%; }
      .panel { padding:14px; }
      table { min-width:680px; }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div><h1>Public Data</h1><div class="meta">Research System owner workspace</div></div>
      <div class="row"><a href="/">Back to Research workspace</a></div>
    </div>
  </header>
  <main class="layout">
    <nav class="data-nav" aria-label="Research Data navigation">
      <h2>Research Data</h2>
      <div class="data-nav-list">
        <a href="/public-data" data-nav-section="overview">Tổng quan</a>
        <a href="/public-data/research-plans/new" data-nav-section="new-plan">Nghiên cứu mới</a>
        <a href="/public-data/research-plans" data-nav-section="research-plans">Kế hoạch nghiên cứu</a>
        <a href="/public-data/sources" data-nav-section="sources">Nguồn dữ liệu</a>
        <a href="/public-data/collect" data-nav-section="collect">Thu dữ liệu</a>
        <a href="/public-data/jobs" data-nav-section="jobs">Công việc</a>
        <a href="/public-data/datasets" data-nav-section="datasets">Datasets &amp; Export</a>
        <a href="/research-modes">Research Modes</a>
        <a href="/public-data/settings" data-nav-section="settings">Cài đặt</a>
      </div>
    </nav>

    <div class="content">
      <section id="section-overview" class="section" data-section="overview" aria-labelledby="overviewHeading">
        <section class="panel">
          <h2 id="overviewHeading">Overview</h2>
          <p class="panel-intro">A read-only status map for public YouTube data. Collection and credential controls live in their own sections.</p>
          <p class="meta">YouTube Public API readiness, saved public sources, collection activity, and latest published dataset are summarized here without showing credential input fields. Use Manage connection to open Settings.</p>
          <div class="grid" id="overviewCards"></div>
        </section>
      </section>

      <section id="section-new-plan" class="section" data-section="new-plan" aria-labelledby="newPlanHeading">
        <section class="panel">
          <h2 id="newPlanHeading">Bắt đầu nghiên cứu mới</h2>
          <p class="panel-intro">Define the purpose, sources and collection scope before calling the API.</p>
          <form id="researchPlanForm" class="stack">
            <article class="plan-step">
              <h3>1. Bạn đang muốn giải quyết việc gì?</h3>
              <div class="fields">
                <div><label for="planObjectiveType">Mẫu mục tiêu</label><select id="planObjectiveType" required><option value="CHANNEL_CONTINUATION">Tìm nội dung tiếp theo cho kênh hiện tại</option><option value="MARKET_DISCOVERY">Khám phá niche hoặc thị trường mới</option><option value="HISTORICAL_TOPIC_RESEARCH">Nghiên cứu một chủ đề hoặc giai đoạn lịch sử</option><option value="PACKAGING_COMPARISON">So sánh cách đóng gói nội dung</option><option value="CUSTOM">Mục tiêu khác</option></select></div>
                <div><label for="planTitle">Tên kế hoạch</label><input id="planTitle" maxlength="160" required placeholder="Ví dụ: Mist of Ages next topic research"></div>
              </div>
              <div><label for="planObjective">Mục tiêu cụ thể</label><textarea id="planObjective" required placeholder="Ví dụ: Tìm hướng video tiếp theo cho Mist of Ages."></textarea></div>
              <p class="meta">Không dùng mục tiêu rỗng hoặc chung chung như test, research, collect data.</p>
            </article>
            <article class="plan-step">
              <h3>2. Bạn muốn dữ liệu giúp trả lời câu hỏi nào?</h3>
              <label for="planQuestions">Mỗi dòng là một câu hỏi</label>
              <textarea id="planQuestions" required placeholder="Những nhóm chủ đề nào xuất hiện lặp lại ở các kênh tham khảo?&#10;Các video thường có độ dài và cấu trúc tiêu đề thế nào?"></textarea>
              <p class="meta">Research collects observations. It does not answer these questions automatically.</p>
            </article>
            <article class="plan-step">
              <h3>3. Kết quả sẽ được dùng ở đâu?</h3>
              <div class="grid" id="intendedUseChoices">
                <label class="choice"><input type="checkbox" value="CHANNEL_CONTINUATION_WORKSPACE"><span><strong>Tạo workspace Channel Continuation.</strong><span class="meta">Records intent only; no workspace is created automatically.</span></span></label>
                <label class="choice"><input type="checkbox" value="MARKET_DISCOVERY_WORKSPACE"><span><strong>Tạo workspace Market Discovery.</strong><span class="meta">Records intent only; no workspace is created automatically.</span></span></label>
                <label class="choice"><input type="checkbox" value="STUDIO_COMBINED_CHATGPT_EXPORT"><span><strong>Đưa vào Studio Combined ChatGPT Export.</strong><span class="meta">Records intent only; no export is created automatically.</span></span></label>
                <label class="choice"><input type="checkbox" value="INDEPENDENT_SOURCE_RESEARCH_PLAN"><span><strong>Chuẩn bị kế hoạch tìm nguồn độc lập.</strong><span class="meta">No evidence or script is created.</span></span></label>
                <label class="choice"><input type="checkbox" value="MANUAL_RESEARCH_WORKFLOW_INPUT"><span><strong>Chuẩn bị đầu vào cho Research workflow thủ công.</strong><span class="meta">Owner review remains required.</span></span></label>
                <label class="choice"><input type="checkbox" value="SNAPSHOT_FOR_TRACKING_ONLY"><span><strong>Chỉ lưu snapshot để theo dõi.</strong><span class="meta">No downstream action is performed.</span></span></label>
              </div>
            </article>
            <article class="plan-step">
              <h3>4. Bạn muốn lấy nguồn từ đâu?</h3>
              <div class="fields">
                <div><label for="planSourceStrategy">Source strategy</label><select id="planSourceStrategy"><option value="OWNER_SUPPLIED_LINKS">Tôi có link kênh hoặc video</option><option value="EXISTING_RESEARCH_SOURCES">Dùng nguồn đã lưu trong Research</option><option value="API_CANDIDATE_DISCOVERY">Tìm nguồn ứng viên qua YouTube Data API</option><option value="COMBINED">Kết hợp các cách trên</option></select></div>
                <div><label for="planSource">Nguồn đã lưu để thu dữ liệu</label><select id="planSource" required></select></div>
              </div>
              <div class="notice">Kiểm tra URL không gọi YouTube API. Official resolution and candidate discovery are separate owner-triggered actions with visible request estimates.</div>
              <details open>
                <summary>Tôi có link kênh hoặc video</summary>
                <div style="margin-top:12px">
                  <label for="ownerSourceLinks">Owner-supplied links, handles, channel IDs or video URLs</label>
                  <textarea id="ownerSourceLinks" placeholder="https://www.youtube.com/@example&#10;https://www.youtube.com/watch?v=VIDEO_ID"></textarea>
                </div>
                <button id="validateOwnerLinksButton" type="button" class="secondary" style="margin-top:10px" aria-describedby="ownerLinkHelp">Kiểm tra URL</button>
                <div id="ownerLinkHelp" class="action-help">Validates locally. No API call. No job created. No source registered. No dataset created.</div>
                <div id="ownerLinkResults" class="grid" style="margin-top:12px"></div>
              </details>
              <details>
                <summary>Tìm nguồn ứng viên</summary>
                <div class="fields" style="margin-top:12px">
                  <div><label for="candidateQuery">Search phrase</label><input id="candidateQuery" maxlength="240" placeholder="roman history"></div>
                  <div><label for="candidateRegion">Region</label><input id="candidateRegion" value="US" maxlength="2"></div>
                  <div><label for="candidateLimit">Result limit</label><input id="candidateLimit" type="number" min="1" max="50" value="10"></div>
                  <div><label for="candidateBudget">Request budget</label><input id="candidateBudget" type="number" min="1" max="25" value="5"></div>
                </div>
                <button id="candidateSearchButton" type="button" class="secondary" style="margin-top:10px" aria-describedby="candidateSearchHelp">Tìm nguồn ứng viên</button>
                <div id="candidateSearchHelp" class="action-help">Calls the official public API. Consumes bounded quota. Creates only a search snapshot. Does not add sources or collect channel catalogs automatically.</div>
                <div id="candidateResults" class="grid" style="margin-top:12px"></div>
              </details>
            </article>
            <article class="plan-step">
              <h3>5. Tại sao các nguồn này phù hợp với nghiên cứu?</h3>
              <div class="fields">
                <div><label for="planSourceRole">Source role</label><select id="planSourceRole"><option value="TARGET_CHANNEL">TARGET_CHANNEL - Kênh mục tiêu</option><option value="COMPARISON_CHANNEL">COMPARISON_CHANNEL - Kênh so sánh</option><option value="PACKAGING_REFERENCE">PACKAGING_REFERENCE - Tham khảo cách đóng gói</option><option value="MARKET_REFERENCE">MARKET_REFERENCE - Tham khảo thị trường</option><option value="TOPIC_REFERENCE">TOPIC_REFERENCE - Tham khảo chủ đề</option><option value="DIRECT_VIDEO_REFERENCE">DIRECT_VIDEO_REFERENCE - Video trực tiếp</option><option value="OWNER_SPECIFIED_OTHER">OWNER_SPECIFIED_OTHER - Lý do khác</option></select></div>
                <div><label for="planSourceRationale">Owner rationale</label><input id="planSourceRationale" required placeholder="Cùng chủ đề với kênh của tôi."></div>
              </div>
            </article>
            <article class="plan-step">
              <h3>6. Cần thu dữ liệu gì?</h3>
              <div class="grid">
                <label class="choice"><input type="checkbox" class="data-category" value="CHANNEL_PUBLIC_METADATA" checked><span><strong>CHANNEL PUBLIC METADATA</strong><span class="meta">Title, description when public, published time, country when returned, public channel statistics when returned.</span></span></label>
                <label class="choice"><input type="checkbox" class="data-category" value="VIDEO_PUBLIC_METADATA" checked><span><strong>VIDEO PUBLIC METADATA</strong><span class="meta">Video ID, title, description, tags when returned, published time, duration, category, thumbnail URLs, public statistics when returned.</span></span></label>
                <label class="choice"><input type="checkbox" class="data-category" value="SEARCH_SNAPSHOT"><span><strong>SEARCH SNAPSHOT</strong><span class="meta">Query, region, snapshot time, result ordering, result type, canonical identities.</span></span></label>
              </div>
              <p class="meta">Cấu hình gợi ý theo loại nghiên cứu. It is deterministic setup guidance, not analytical advice.</p>
              <div class="notice">Research does not collect CTR, impressions, retention, watch time, traffic sources, subscriber analytics, private competitor metrics, transcripts, captions, comments content, video, audio, or downloaded thumbnails.</div>
            </article>
            <article class="plan-step">
              <h3>7. Thu bao nhiêu là đủ?</h3>
              <div class="fields">
                <div><label for="planBudget">Request budget</label><input id="planBudget" type="number" min="1" max="100" value="20"></div>
                <div><label for="planPages">Maximum pages</label><input id="planPages" type="number" min="1" max="50" value="1"></div>
                <div><label for="planResults">Latest video / result limit</label><input id="planResults" type="number" min="1" max="50" value="10"></div>
              </div>
              <div class="notice">Strict public viewCount &gt; 1000. Exactly 1000 is excluded; missing or hidden is not zero. The threshold reduces the exported corpus; it does not prove a video is viral or successful. Statistics must still be requested before filtering.</div>
            </article>
            <article class="plan-step">
              <h3>8. KẾ HOẠCH NGHIÊN CỨU</h3>
              <div id="planReview" class="review-box">Review summary will appear before confirmation.</div>
              <label class="choice"><input id="planConfirmation" type="checkbox"><span><strong>Xác nhận kế hoạch</strong><span class="meta">Freezes the current plan revision. Does not call the API.</span></span></label>
              <div class="row">
                <button id="savePlanButton" type="submit">Lưu kế hoạch</button>
                <button id="confirmPlanButton" type="button" class="secondary">Xác nhận kế hoạch</button>
                <button id="collectPlanButton" type="button" class="secondary">Xác nhận và thu dữ liệu</button>
              </div>
              <div class="action-help">Xác nhận và thu dữ liệu calls the API and creates one bounded collection job. It does not perform analysis, choose a niche, write scripts, create a Research Brief, or create a Production Package.</div>
            </article>
          </form>
          <div id="researchPlanStatus" class="status" role="status"></div>
        </section>
      </section>

      <section id="section-research-plans" class="section" data-section="research-plans" aria-labelledby="plansHeading">
        <section class="panel">
          <div class="split"><div><h2 id="plansHeading">Kế hoạch nghiên cứu</h2><p class="panel-intro">Plans record why data is collected before any owner collection starts.</p></div><button class="primary-action" onclick="go('new-plan')">Bắt đầu nghiên cứu mới</button></div>
          <div id="researchPlanList" class="grid"></div>
        </section>
      </section>

      <section id="section-sources" class="section" data-section="sources" aria-labelledby="sourceHeading">
        <section class="panel">
          <h2 id="sourceHeading">Sources</h2>
          <p class="panel-intro">Save reusable public YouTube sources. Registration only records the source; it does not collect videos or consume collection quota.</p>
          <div class="grid">
            <form id="channelSourceForm" class="card">
              <h3>Channel sources</h3>
              <p class="meta">Purpose: save a public YouTube channel as a reusable Research source.</p>
              <p class="meta">Result: the channel appears in the source list. No video data is collected yet.</p>
              <div style="margin-top:10px"><label for="channelLabel">Owner-readable label</label><input id="channelLabel" required maxlength="120"></div>
              <div style="margin-top:10px"><label for="channelReference">Channel URL, handle, or ID</label><input id="channelReference" required maxlength="300"></div>
              <button type="submit" style="margin-top:12px" aria-describedby="saveChannelHelp">Save channel source</button>
              <div id="saveChannelHelp" class="action-help">Saves the channel for later collection. Does not collect videos.</div>
            </form>
            <form id="querySourceForm" class="card">
              <h3>Market query sources</h3>
              <p class="meta">Purpose: save a public YouTube search query for a bounded snapshot.</p>
              <p class="meta">Result: the query becomes reusable. No search snapshot is collected yet.</p>
              <div class="fields" style="margin-top:10px">
                <div><label for="queryLabel">Label</label><input id="queryLabel" required maxlength="120"></div>
                <div><label for="marketQuery">Query</label><input id="marketQuery" required maxlength="240"></div>
                <div><label for="regionCode">Region</label><input id="regionCode" value="US" maxlength="2" required></div>
                <div><label for="languageCode">Language</label><input id="languageCode" value="en" maxlength="2" required></div>
                <div><label for="resultTarget">Result limit</label><input id="resultTarget" type="number" min="1" max="50" value="10" required></div>
              </div>
              <button type="submit" style="margin-top:12px" aria-describedby="saveQueryHelp">Save market query</button>
              <div id="saveQueryHelp" class="action-help">Saves the query for later collection. Search ordering is not search volume, demand, or market size.</div>
            </form>
          </div>
          <div id="sourceStatus" class="status" role="status"></div>
        </section>
        <section class="panel">
          <h2>Channel sources</h2>
          <div id="channelSourceList" class="grid"></div>
        </section>
        <section class="panel">
          <h2>Market query sources</h2>
          <div id="querySourceList" class="grid"></div>
        </section>
      </section>

      <section id="section-collect" class="section" data-section="collect" aria-labelledby="collectionHeading">
        <section class="panel">
          <h2 id="collectionHeading">Thu dữ liệu</h2>
          <p class="panel-intro">Bắt đầu từ một Research Plan đã xác nhận. Công cụ thu thô chỉ dùng để phục hồi, resume hoặc quản trị.</p>
          <article class="card">
            <div class="split">
              <div><h3>Bắt đầu từ Research Plan đã xác nhận</h3><p class="meta">Mỗi lần owner thu dữ liệu công khai cần có mục tiêu, lý do chọn nguồn, phạm vi và ngân sách đã xác nhận.</p></div>
              <button class="primary-action" onclick="go('new-plan')">Bắt đầu nghiên cứu mới</button>
            </div>
            <div id="confirmedPlanCollectionList" class="grid" style="margin-top:12px"></div>
          </article>
          <details class="card">
            <summary>Công cụ kỹ thuật</summary>
            <p class="meta" style="margin-top:8px">Chỉ dùng để phục hồi, resume hoặc quản trị. Công việc lịch sử vẫn đọc được mà không cần tạo kế hoạch giả.</p>
          <div class="stack">
            <article class="card">
              <h3>Step 1 - Choose collection type</h3>
              <div class="step-picker" role="radiogroup" aria-label="Collection type">
                <label class="choice"><input type="radio" name="collectionType" value="single" checked><span><strong>One registered source</strong><span class="meta">Collect from a saved channel or market query.</span></span></label>
                <label class="choice"><input type="radio" name="collectionType" value="bulk"><span><strong>Multiple channel URLs</strong><span class="meta">Preview owner-provided channels or videos before official resolution.</span></span></label>
                <label class="choice"><input type="radio" name="collectionType" value="market"><span><strong>Market query snapshot</strong><span class="meta">Choose a saved market-query source.</span></span></label>
              </div>
            </article>
            <article class="card">
              <h3>Step 2 - Choose inputs</h3>
              <div id="singleCollectionPanel" class="collection-panel active">
                <form id="collectionForm">
                  <div class="fields">
                    <div><label for="collectionSource">Registered source</label><select id="collectionSource" required></select></div>
                    <div><label for="requestBudget">Request budget</label><input id="requestBudget" type="number" min="1" max="100" value="20" required></div>
                    <div><label for="maxPages">Maximum pages</label><input id="maxPages" type="number" min="1" max="50" value="5" required></div>
                    <div><label for="maxResults">Maximum results</label><input id="maxResults" type="number" min="1" max="50" value="10" required></div>
                  </div>
                  <div class="notice" style="margin-top:12px">When you continue, the system will call the official YouTube Data API, create one collection job, preserve counters and checkpoints, publish an immutable PUBLIC dataset when successful, and not collect transcripts, captions, media, analysis, or recommendations.</div>
                  <button id="collectButton" type="submit" style="margin-top:12px" aria-describedby="collectSourceHelp">Collect data from this source</button>
                  <div id="collectSourceHelp" class="action-help">Starts one bounded official collection job for the selected source.</div>
                </form>
              </div>
              <div id="marketCollectionPanel" class="collection-panel">
                <div class="notice">Choose a saved market-query source above. A final collection uses the same canonical source selection and explicit bounds.</div>
              </div>
              <div id="bulkCollectionPanel" class="collection-panel">
                <h3>Bulk URL Import</h3>
                <form id="bulkPreviewForm">
                  <div><label for="bulkInput">YouTube channel and video references, one per line</label><textarea id="bulkInput" maxlength="1000000" placeholder="Paste public YouTube channel or video references"></textarea></div>
                  <div class="fields" style="margin-top:10px">
                    <div><label for="bulkFile">UTF-8 TXT or CSV file</label><input id="bulkFile" type="file" accept=".txt,.csv,text/plain,text/csv"></div>
                    <div><label for="bulkFormat">Input format</label><select id="bulkFormat"><option value="TEXT">Multiline text</option><option value="TXT">TXT</option><option value="CSV">CSV</option></select></div>
                    <div><label for="bulkCsvColumn">CSV URL/identity column</label><input id="bulkCsvColumn" maxlength="120" placeholder="Auto-detect common header"></div>
                  </div>
                  <button type="submit" style="margin-top:12px" aria-describedby="checkUrlHelp">Check URL list</button>
                  <div id="checkUrlHelp" class="action-help">Validates inputs locally. Does not call YouTube or consume API quota.</div>
                </form>
              </div>
            </article>
            <article class="card">
              <h3>Step 3 - Choose scope</h3>
              <div class="notice">Only videos with public viewCount &gt; 1000 receive full corpus records. Exactly 1000 is excluded. Missing or hidden view counts are unavailable, not zero. This threshold is an inclusion filter, not a viral classification.</div>
            </article>
            <article class="card" id="bulkActions" style="display:none">
              <h3>Step 4 - Preview and estimate</h3>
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
              <div class="notice" style="margin-top:10px">When you continue, the system will call the official YouTube Data API, create one bounded collection job, preserve counters and checkpoints, publish an immutable PUBLIC dataset when successful, and not collect transcripts, captions, media, analysis, or recommendations.</div>
              <div class="row" style="margin-top:12px">
                <button id="bulkResolveButton" type="button" aria-describedby="resolveHelp">Resolve public identities</button>
                <button id="bulkCollectButton" type="button" disabled aria-describedby="bulkCollectHelp">Start bulk public collection</button>
              </div>
              <div id="resolveHelp" class="action-help">Calls the official API to identify channels. Does not collect channel catalogs.</div>
              <div id="bulkCollectHelp" class="action-help">Calls YouTube and creates one bounded collection job. The canonical confirmation phrase is still required.</div>
            </article>
          </div>
          </details>
          <div id="collectionStatus" class="status" role="status"></div>
          <div id="bulkStatus" class="status" role="status"></div>
          <div id="bulkSummary" style="margin-top:12px"></div>
          <div id="bulkRows" style="margin-top:12px"></div>
        </section>
      </section>

      <section id="section-jobs" class="section" data-section="jobs" aria-labelledby="jobsHeading">
        <section class="panel">
          <h2 id="jobsHeading">Collection Jobs</h2>
          <p class="panel-intro">Review collection progress, completed results, partial jobs, and preserved technical audit data.</p>
          <div id="jobSummary" class="grid"></div>
          <div id="jobTable" class="job-card-list" style="margin-top:12px"></div>
          <div id="bulkHistory" class="grid" style="margin-top:12px"></div>
        </section>
      </section>

      <section id="section-datasets" class="section" data-section="datasets" aria-labelledby="datasetsHeading">
        <section class="panel">
          <div class="split"><div><h2 id="datasetsHeading">Datasets &amp; Export</h2><p class="panel-intro">Published PUBLIC datasets and portable Research data packs.</p></div><button id="exportButton" type="button" aria-describedby="downloadPackHelp">Download research pack</button></div>
          <div id="downloadPackHelp" class="action-help">Creates or downloads the portable public-data ZIP for selected datasets.</div>
          <div id="exportStatus" class="status" role="status"></div>
          <div id="datasetList" class="grid"></div>
        </section>
        <section class="panel" aria-labelledby="exportsHeading">
          <h2 id="exportsHeading">Export history</h2>
          <div id="exportList" class="grid"></div>
        </section>
      </section>

      <section id="section-settings" class="section" data-section="settings" aria-labelledby="connectionHeading">
        <section class="panel">
          <div class="split"><div><h2 id="connectionHeading">Public API Settings</h2><div id="connectionSummary" class="meta">Loading...</div></div><div id="connectionPill" class="pill">Checking</div></div>
          <div class="row" style="margin-top:12px">
            <button id="replaceKeyButton" type="button" class="secondary" aria-controls="connectionForm" aria-expanded="false">Replace API key</button>
            <button id="revalidateButton" type="button" class="secondary" aria-describedby="revalidateHelp">Revalidate connection</button>
            <button id="revokeButton" class="secondary" type="button">Revoke connection</button>
          </div>
          <div id="revalidateHelp" class="action-help">Makes a bounded official validation request through the existing API boundary.</div>
          <form id="connectionForm" class="settings-secret-form" autocomplete="off" style="margin-top:14px" hidden>
            <div class="fields"><div><label for="apiKey">YouTube Data API key</label><input id="apiKey" name="api_key" type="password" autocomplete="new-password" required></div></div>
            <button type="submit" style="margin-top:12px">Save securely</button>
            <div class="action-help">Replacing or revoking the key affects future public collections only. Existing datasets and exports remain unchanged. A saved key is never redisplayed.</div>
          </form>
          <div id="connectionStatus" class="status" role="status"></div>
          <details style="margin-top:12px"><summary>Audit details</summary><div id="connectionAudit" class="meta mono" style="margin-top:8px"></div></details>
        </section>
      </section>
    </div>
  </main>
  <script>
    const state = { connection:null, sources:[], jobs:[], datasets:[], datasetDetails:{}, exports:[], bulkBatch:null, bulkBatches:[], plans:[], currentPlan:null, ownerInputs:[] };
    const sections = {
      overview: "/public-data",
      "new-plan": "/public-data/research-plans/new",
      "research-plans": "/public-data/research-plans",
      sources: "/public-data/sources",
      collect: "/public-data/collect",
      jobs: "/public-data/jobs",
      datasets: "/public-data/datasets",
      settings: "/public-data/settings",
    };
    const byId = (id) => document.getElementById(id);
    const escapeHtml = (value) => String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
    const isReady = (value) => ["READY", "COMPLETED", "COMPLETE", true].includes(value) || ["READY", "COMPLETED", "COMPLETE"].includes(String(value).toUpperCase());
    const statusClass = (value) => {
      const text = String(value ?? "").toUpperCase();
      if (["READY","COMPLETED","COMPLETE","ACTIVE"].includes(text) || value === true) return "good";
      if (["FAILED","CANCELLED"].includes(text)) return "bad";
      return "warn";
    };
    const friendlyStatusLabel = (value) => {
      const text = String(value ?? "UNKNOWN").toUpperCase();
      return ({
        READY:"Ready", RUNNING:"Running", COMPLETED:"Completed", COMPLETE:"Completed", PARTIAL:"Completed partially",
        INTERRUPTED:"Interrupted", FAILED:"Failed", CANCELLED:"Cancelled", ACTIVE:"Ready", INACTIVE:"Inactive",
        DRAFT:"Draft", READY_FOR_REVIEW:"Ready for review", CONFIRMED:"Confirmed", COLLECTING:"Collecting", BLOCKED:"Blocked",
        LOCAL_PREVIEW:"Ready for resolution", RESOLVED:"Ready for collection", NOT_CONFIGURED:"Not configured",
      })[text] || "Needs attention";
    };
    const pill = (value) => `<span class="pill ${statusClass(value)}">${escapeHtml(friendlyStatusLabel(value))}</span>`;
    const techPill = (value) => `<span class="pill ${statusClass(value)}">${escapeHtml(value || "UNKNOWN")}</span>`;
    const shown = (value) => value === null || value === undefined || value === "" ? "Unavailable" : escapeHtml(value);
    const sum = (items, fn) => items.reduce((total, item) => total + Number(fn(item) || 0), 0);
    async function api(path, options = {}) {
      const response = await fetch(path, { headers:{"Content-Type":"application/json"}, ...options });
      const data = await response.json();
      if (!response.ok) { const error = new Error(data?.error?.message || "Request failed"); error.code = data?.error?.code; throw error; }
      return data;
    }
    function message(id, text, error = false) { const node=byId(id); if (!node) return; node.textContent=text; node.className=`status${error ? " error" : ""}`; }
    function sectionFromPath(path) {
      if (path === "/public-data/research-plans/new") return "new-plan";
      if (path === "/public-data/research-plans") return "research-plans";
      if (path === "/public-data/sources") return "sources";
      if (path === "/public-data/collect") return "collect";
      if (path === "/public-data/jobs") return "jobs";
      if (path === "/public-data/datasets") return "datasets";
      if (path === "/public-data/settings") return "settings";
      return "overview";
    }
    function showSection(section, push = true) {
      const name = sections[section] ? section : "overview";
      document.querySelectorAll("[data-section]").forEach(node => node.classList.toggle("active", node.dataset.section === name));
      document.querySelectorAll("[data-nav-section]").forEach(node => {
        if (node.dataset.navSection === name) node.setAttribute("aria-current", "page");
        else node.removeAttribute("aria-current");
      });
      if (push && location.pathname !== sections[name]) history.pushState({ section:name }, "", sections[name]);
      document.title = name === "overview" ? "Research Public Data" : `Research Public Data - ${name}`;
    }
    document.querySelectorAll("[data-nav-section]").forEach(link => link.addEventListener("click", event => {
      event.preventDefault();
      showSection(link.dataset.navSection);
    }));
    window.addEventListener("popstate", () => showSection(sectionFromPath(location.pathname), false));
    function go(section) { showSection(section); }
    function newest(items, key) {
      return (items || []).slice().sort((a, b) => String(b[key] || "").localeCompare(String(a[key] || "")))[0] || null;
    }
    function datasetJob(datasetId) {
      return state.jobs.find(job => job.result_dataset_id === datasetId || (job.contract?.result_dataset_ids || []).includes(datasetId));
    }
    function datasetCounts(dataset) {
      const job = datasetJob(dataset.dataset_id);
      const counts = job?.resource_counts || {};
      const channels = Number(counts.channels_collected ?? dataset.included_channels?.length ?? 0);
      const candidates = Number(counts.candidate_videos_resolved ?? 0);
      const qualifying = Number(counts.qualifying_videos_collected ?? counts.schema_valid_video_records ?? 0);
      const filtered = Number(counts.videos_filtered_below_view_threshold ?? 0);
      return { channels, candidates, qualifying, filtered, missing:Number(counts.videos_with_unavailable_view_count ?? 0), unavailable:Number(counts.unavailable_resources ?? 0) };
    }
    function renderMetric(label, value) {
      return `<div class="card"><div class="meta">${escapeHtml(label)}</div><h3>${escapeHtml(value)}</h3></div>`;
    }
    const lineList = (value) => String(value || "").split(/\r?\n/).map(item => item.trim()).filter(Boolean);
    const checkedValues = (selector) => [...document.querySelectorAll(selector)].filter(node => node.checked).map(node => node.value);
    function sourceById(sourceId) { return state.sources.find(source => source.source_id === sourceId); }
    function plansUsingSource(sourceId) {
      return state.plans.filter(plan => (plan.selected_sources || []).some(source => source.source_id === sourceId));
    }
    function planNextAction(plan) {
      if (plan.status === "DRAFT") return "Complete the research questions.";
      if (plan.status === "READY_FOR_REVIEW") return "Review scope and API budget.";
      if (plan.status === "CONFIRMED") return "Ready to collect.";
      if (plan.status === "COLLECTING") return "View collection job.";
      if (plan.status === "COMPLETED") return "View dataset or open in Research Modes.";
      return "Review the plan state.";
    }
    function classifyOwnerReference(value) {
      const input = String(value || "").trim();
      if (!input) return null;
      let detected = "UNKNOWN_PUBLIC_YOUTUBE_REFERENCE";
      let normalized = input;
      try {
        const withScheme = /^https?:\/\//i.test(input) ? input : `https://${input}`;
        const url = new URL(withScheme);
        const host = url.hostname.replace(/^www\./, "").toLowerCase();
        const path = url.pathname.split("/").filter(Boolean);
        if (host === "youtu.be" && path[0]) {
          detected = "VIDEO_URL";
          normalized = `video:${path[0]}`;
        } else if (host.endsWith("youtube.com")) {
          if (url.searchParams.get("v")) {
            detected = "VIDEO_URL";
            normalized = `video:${url.searchParams.get("v")}`;
          } else if (path[0] === "channel" && path[1]) {
            detected = "CHANNEL_ID";
            normalized = `channel:${path[1]}`;
          } else if (path[0] && path[0].startsWith("@")) {
            detected = "CHANNEL_HANDLE";
            normalized = `handle:${path[0]}`;
          } else if (path[0] === "c" || path[0] === "user") {
            detected = "CHANNEL_URL_REQUIRES_OFFICIAL_RESOLUTION";
            normalized = path.join("/");
          }
        }
      } catch (_) {}
      if (/^UC[A-Za-z0-9_-]{22}$/.test(input)) {
        detected = "CHANNEL_ID";
        normalized = `channel:${input}`;
      } else if (/^@[A-Za-z0-9._-]{3,}$/.test(input)) {
        detected = "CHANNEL_HANDLE";
        normalized = `handle:${input}`;
      } else if (/^[A-Za-z0-9_-]{11}$/.test(input)) {
        detected = "VIDEO_ID";
        normalized = `video:${input}`;
      }
      return {
        raw_input: input,
        detected_type: detected,
        locally_normalized_identity: normalized,
        local_validation_status: detected === "UNKNOWN_PUBLIC_YOUTUBE_REFERENCE" ? "NEEDS_OWNER_REVIEW" : "LOCAL_PREVIEW",
        api_called: false,
        job_created: false,
        dataset_created: false,
      };
    }
    function previewOwnerLinks() {
      state.ownerInputs = lineList(byId("ownerSourceLinks").value).map(classifyOwnerReference).filter(Boolean);
      byId("ownerLinkResults").innerHTML = state.ownerInputs.length
        ? state.ownerInputs.map(item=>`<article class="card"><h3>${escapeHtml(item.detected_type)}</h3><div class="meta mono">${escapeHtml(item.locally_normalized_identity)}</div><div class="meta" style="margin-top:8px">Local status: ${escapeHtml(item.local_validation_status)}<br>API call: NO<br>Job created: NO<br>Dataset created: NO</div></article>`).join("")
        : `<div class="empty">No owner-supplied links to validate.</div>`;
      updatePlanReview();
    }
    function buildPlanPayload() {
      const source = sourceById(byId("planSource").value);
      const questions = lineList(byId("planQuestions").value);
      const firstQuestion = questions[0] || "";
      return {
        plan_id: state.currentPlan?.plan_id,
        title: byId("planTitle").value,
        objective_type: byId("planObjectiveType").value,
        objective_statement: byId("planObjective").value,
        research_questions: questions,
        intended_downstream_use: checkedValues("#intendedUseChoices input[type='checkbox']"),
        source_selection_strategy: byId("planSourceStrategy").value,
        owner_supplied_public_inputs: state.ownerInputs,
        selected_sources: source ? [{
          source_id: source.source_id,
          source_identity: source.canonical_channel_id || source.canonical_query || source.source_id,
          source_label: source.label,
          source_mode: source.source_mode === "CHANNEL" ? "CHANNEL_SOURCE" : "MARKET_QUERY_SOURCE",
          source_origin: "Imported from existing Research source",
          source_role: byId("planSourceRole").value,
          rationale: byId("planSourceRationale").value,
          supports_questions: firstQuestion ? [firstQuestion] : [],
        }] : [],
        requested_public_data_categories: checkedValues(".data-category"),
        explicitly_excluded_categories: ["CTR","IMPRESSIONS","RETENTION","WATCH_TIME","TRAFFIC_SOURCES","SUBSCRIBER_ANALYTICS","PRIVATE_COMPETITOR_METRICS","TRANSCRIPTS","CAPTIONS","COMMENTS_CONTENT","VIDEO","AUDIO","DOWNLOADED_THUMBNAILS"],
        collection_scope: {
          source_id: source?.source_id || "",
          request_budget: Number(byId("planBudget").value || 20),
          max_pages: Number(byId("planPages").value || 1),
          max_results: Number(byId("planResults").value || 10),
          threshold_rule: { field:"public_viewCount", operator:">", value:1000, explanation:"Exactly 1000 is excluded; missing or hidden is unavailable, not zero." },
        },
        expected_candidate_boundary: `Up to ${Number(byId("planResults").value || 10)} latest public results for the selected source.`,
      };
    }
    function updatePlanReview() {
      const payload = buildPlanPayload();
      const source = payload.selected_sources[0] || {};
      byId("planReview").textContent = `KẾ HOẠCH NGHIÊN CỨU

Mục tiêu:
${payload.objective_statement || "Chưa nhập"}

Câu hỏi:
${payload.research_questions.map(item => `- ${item}`).join("\n") || "- Chưa nhập"}

Kết quả dự kiến sử dụng:
${payload.intended_downstream_use.join(", ") || "Chưa chọn"}

Nguồn:
${source.source_label || "Chưa chọn nguồn"}

Nguồn owner cung cấp đã kiểm tra cục bộ:
${payload.owner_supplied_public_inputs.map(item => `- ${item.detected_type}: ${item.locally_normalized_identity}`).join("\n") || "- Chưa nhập link owner-supplied"}

Lý do chọn:
- ${source.owner_rationale || source.rationale || "Chưa nhập lý do"}

Phạm vi:
Tối đa ${payload.collection_scope.max_results} video hoặc kết quả mới nhất, tối đa ${payload.collection_scope.max_pages} page.

Dữ liệu sẽ thu:
${payload.requested_public_data_categories.map(item => `- ${item}`).join("\n") || "- Chưa chọn"}

Dữ liệu không thu:
- private analytics
- transcript
- media

Điều kiện corpus:
public viewCount > 1000.

Dự kiến:
- request budget ${payload.collection_scope.request_budget}
- có thể kết thúc PARTIAL khi hết budget

Đầu ra:
Một immutable PUBLIC dataset có provenance và coverage.

Không tự động:
- phân tích
- chọn niche
- đề xuất video
- viết script
- tạo Research Brief`;
    }
    function renderOverview() {
      const connection = state.connection || {};
      const channelSources = state.sources.filter(item => item.source_mode === "CHANNEL");
      const querySources = state.sources.filter(item => item.source_mode === "MARKET_QUERY");
      const activeJobs = state.jobs.filter(item => item.status === "RUNNING").length;
      const completedJobs = state.jobs.filter(item => item.status === "COMPLETED").length;
      const partialJobs = state.jobs.filter(item => ["PARTIAL","INTERRUPTED","FAILED","CANCELLED"].includes(String(item.status))).length;
      const latestJob = newest(state.jobs, "updated_at");
      const latestDataset = newest(state.datasets, "collected_at");
      const latestCounts = latestDataset ? datasetCounts(latestDataset) : { channels:0, candidates:0, qualifying:0, filtered:0 };
      const latestPlan = newest(state.plans, "updated_at");
      let nextAction = "No public sources have been saved. Add a source.";
      if (partialJobs) nextAction = "A job needs attention. Review its status before starting another collection.";
      if (latestDataset && !partialJobs) nextAction = "Your public dataset is ready. Export it or open it in Research Modes.";
      byId("overviewCards").innerHTML = `
        <article class="card"><div class="split"><div><h3>YouTube Public API</h3><p class="meta">${escapeHtml(connection.classification || "PUBLIC_YOUTUBE_DATA")}</p></div>${pill(connection.ready ? "READY" : "NOT_CONFIGURED")}</div><div class="metric-grid" style="margin-top:10px">${renderMetric("Requests", connection.request_count ?? 0)}${renderMetric("Quota units", connection.quota_units ?? 0)}${renderMetric("Last validation", connection.last_used_at || "Never")}</div><button class="secondary" onclick="go('settings')" style="margin-top:10px">Manage connection</button><div class="action-help">Opens Settings. No credential value is shown here.</div></article>
        <article class="card"><h3>Public sources</h3><div class="metric-grid">${renderMetric("Active channels", channelSources.filter(s=>s.active).length)}${renderMetric("Market queries", querySources.length)}${renderMetric("Latest registration", newest(state.sources, "created_at")?.created_at || "None")}</div><div class="row" style="margin-top:10px"><button class="secondary" onclick="go('sources')">View sources</button><button class="secondary" onclick="go('sources')">Add a source</button></div></article>
        <article class="card"><h3>Purpose-driven collection</h3><p class="meta">Define the purpose, sources and collection scope before calling the API.</p><div class="row" style="margin-top:10px"><button class="primary-action" onclick="go('new-plan')">Bắt đầu nghiên cứu mới</button><button class="secondary" onclick="go('research-plans')">View Research Plans</button></div><div class="metric-grid" style="margin-top:10px">${renderMetric("Recent Research Plans", state.plans.length)}${renderMetric("Latest plan", latestPlan ? friendlyStatusLabel(latestPlan.status) : "None")}</div></article>
        <article class="card"><h3>Collection activity</h3><div class="metric-grid">${renderMetric("Active jobs", activeJobs)}${renderMetric("Completed", completedJobs)}${renderMetric("Needs attention", partialJobs)}${renderMetric("Most recent state", latestJob ? friendlyStatusLabel(latestJob.status) : "No jobs")}</div><div class="row" style="margin-top:10px"><button class="secondary" onclick="go('collect')">Start from a confirmed Research Plan</button><button class="secondary" onclick="go('jobs')">View jobs</button></div></article>
        <article class="card"><h3>Latest published dataset</h3>${latestDataset ? `<p><strong>${latestDataset.dataset_id === "public_dataset:611d48bc7b06125b9a6e" ? "Public Research Dataset - Four Channels" : "Public Research Dataset"}</strong></p><div style="margin-top:8px">${pill(latestDataset.completeness_status)}</div><div class="metric-grid" style="margin-top:10px">${renderMetric("Channels", latestCounts.channels)}${renderMetric("Candidate videos", latestCounts.candidates)}${renderMetric("Full video records", latestCounts.qualifying)}${renderMetric("Filtered outcomes", latestCounts.filtered)}</div><p class="meta" style="margin-top:8px">PUBLIC dataset. Strict public viewCount &gt; 1000 is an inclusion rule, not a viral classification. Publication integrity: ${escapeHtml(latestDataset.integrity_status)}. Collected ${escapeHtml(latestDataset.collected_at)}.</p><div class="row" style="margin-top:10px"><button class="secondary" onclick="go('datasets')">View dataset</button><button class="secondary" onclick="go('datasets')">Export data</button><a class="button secondary" href="/research-modes">Open in Research Modes</a></div>` : `<div class="empty">No public dataset has been published. Complete a collection before exporting.</div>`}</article>
        <article class="card"><h3>Next deterministic action</h3><p>${escapeHtml(nextAction)}</p><p class="meta" style="margin-top:8px">This is deterministic system-state guidance only, not business or content analysis.</p></article>`;
    }
    async function loadConnection() {
      const data = await api("/api/v2/public-data/connection"); const c=data.connection; state.connection=c;
      byId("connectionPill").className=`pill ${c.ready ? "good" : "warn"}`; byId("connectionPill").textContent=friendlyStatusLabel(c.ready ? "READY" : "NOT_CONFIGURED");
      byId("connectionSummary").textContent=`YouTube Public API | ${c.classification || "PUBLIC_YOUTUBE_DATA"} | ${c.request_count} requests | ${c.quota_units} quota units | Last validation: ${c.last_used_at || "Never"}`;
      byId("connectionAudit").textContent=`connection_id=${c.connection_id || "Unavailable"}\ndataset_access=${c.dataset_access || "PUBLIC"}\nstore_error=${c.store_error || "None"}`;
      byId("revokeButton").disabled=!c.configured;
      byId("connectionForm").hidden=!!c.ready && byId("replaceKeyButton").getAttribute("aria-expanded") !== "true";
    }
    function sourceLatestDataset(source) {
      const job = state.jobs.slice().reverse().find(item => item.source_id === source.source_id && item.result_dataset_id);
      return job?.result_dataset_id || "None";
    }
    function sourceLastCollection(source) {
      const job = state.jobs.slice().reverse().find(item => item.source_id === source.source_id);
      return job ? `${friendlyStatusLabel(job.status)} at ${job.updated_at || job.completed_at || "unknown time"}` : "None";
    }
    async function loadSources() {
      const data=await api("/api/v2/public-data/sources"); state.sources=data.sources || [];
      const channels=state.sources.filter(s=>s.source_mode === "CHANNEL");
      const queries=state.sources.filter(s=>s.source_mode === "MARKET_QUERY");
      byId("channelSourceList").innerHTML=channels.length ? channels.map(s=>`<article class="card"><div class="split"><div><h3>${escapeHtml(s.label)}</h3><div class="meta mono">${escapeHtml(s.canonical_channel_id)}</div></div>${pill(s.active ? "ACTIVE" : "INACTIVE")}</div><div class="meta" style="margin-top:8px">Origin: Historical source before rationale requirement<br>Source rationale: Add in a Research Plan before new collection.<br>Plans using this source: ${escapeHtml(plansUsingSource(s.source_id).length)}<br>Last collection: ${escapeHtml(sourceLastCollection(s))}<br>Latest dataset: <span class="mono">${escapeHtml(sourceLatestDataset(s))}</span><br>Freshness: ${escapeHtml(sourceLastCollection(s) === "None" ? "Not collected yet" : "Has previous collection")}</div><div class="row" style="margin-top:10px"><button class="secondary" data-source-collect="${escapeHtml(s.source_id)}">Use in Research Plan</button><button class="secondary" onclick="go('jobs')">View history</button></div><details style="margin-top:10px"><summary>Technical details</summary><div class="meta mono" style="margin-top:8px">source_id=${escapeHtml(s.source_id)}<br>source_api=${escapeHtml(s.source_api)}<br>created_at=${escapeHtml(s.created_at)}</div></details></article>`).join("") : `<div class="empty">No public sources have been saved. Add a channel or market query to begin.</div>`;
      byId("querySourceList").innerHTML=queries.length ? queries.map(s=>`<article class="card"><div class="split"><div><h3>${escapeHtml(s.label)}</h3><div class="meta">${escapeHtml(s.canonical_query)}</div></div>${pill(s.active ? "ACTIVE" : "INACTIVE")}</div><div class="meta" style="margin-top:8px">Origin: Historical source before rationale requirement<br>Source rationale: Add in a Research Plan before new collection.<br>Plans using this source: ${escapeHtml(plansUsingSource(s.source_id).length)}<br>Region: ${escapeHtml(s.region_code)} | Result limit: ${escapeHtml(s.result_target)}<br>Last collection: ${escapeHtml(sourceLastCollection(s))}<br>Dataset use: ${escapeHtml(sourceLatestDataset(s))}<br>Freshness: ${escapeHtml(sourceLastCollection(s) === "None" ? "Not collected yet" : "Has previous collection")}</div><div class="row" style="margin-top:10px"><button class="secondary" data-source-collect="${escapeHtml(s.source_id)}">Use in Research Plan</button><button class="secondary" onclick="go('jobs')">View history</button></div><details style="margin-top:10px"><summary>Technical details</summary><div class="meta mono" style="margin-top:8px">source_id=${escapeHtml(s.source_id)}<br>source_mode=${escapeHtml(s.source_mode)}</div></details></article>`).join("") : `<div class="empty">No market query sources have been saved.</div>`;
      byId("collectionSource").innerHTML=state.sources.length ? state.sources.map(s=>`<option value="${escapeHtml(s.source_id)}">${escapeHtml(s.label)} (${escapeHtml(s.source_mode)})</option>`).join("") : `<option value="">No sources available</option>`;
      byId("planSource").innerHTML=state.sources.length ? state.sources.map(s=>`<option value="${escapeHtml(s.source_id)}">${escapeHtml(s.label)} (${escapeHtml(s.source_mode)})</option>`).join("") : `<option value="">No sources available</option>`;
      byId("collectButton").disabled=!state.sources.length;
      updatePlanReview();
    }
    function resources(value) {
      return value && Object.keys(value).length ? Object.entries(value).map(([key, item]) => `${escapeHtml(key)}: ${shown(item)}`).join(" | ") : "Unavailable";
    }
    function perChannel(job) {
      const values=Array.isArray(job.per_channel_results) ? job.per_channel_results : [];
      if (!values.length) return `<div class="empty">Per-channel counters: Unavailable for this historical job</div>`;
      return `<div class="job-channel-grid">${values.map(item=>`<div class="job-channel-result"><div class="split"><div><h3>${shown(item.channel_title)}</h3><span class="meta machine">${shown(item.canonical_channel_id)}</span></div>${pill(item.completion_state)}</div><div class="meta" style="margin-top:8px">Candidates: ${shown(item.candidate_videos)}<br>Qualifying: ${shown(item.qualifying_videos)}<br>Filtered: ${shown(item.filtered_below_threshold_videos)}<br>Unavailable: ${shown(item.unavailable_view_counts)}<br>Completion state: ${shown(item.channel_phase)}</div></div>`).join("")}</div>`;
    }
    async function loadJobs() {
      const data=await api("/api/v2/public-data/jobs"); state.jobs=(data.jobs || []).slice();
      const jobs=state.jobs.slice().reverse();
      const completed=state.jobs.filter(j=>j.status === "COMPLETED").length;
      const running=state.jobs.filter(j=>j.status === "RUNNING").length;
      const attention=state.jobs.filter(j=>["PARTIAL","INTERRUPTED","FAILED","CANCELLED"].includes(String(j.status))).length;
      byId("jobSummary").innerHTML = `${renderMetric("Running", running)}${renderMetric("Completed", completed)}${renderMetric("Needs attention", attention)}`;
      byId("jobTable").innerHTML=jobs.length ? jobs.map(j=>`<article class="card"><div class="split"><div><h3>${escapeHtml(j.collection_type === "BULK_PUBLIC_URL_SEED" ? "Four-channel public collection" : j.source_label)}</h3><div class="meta">${escapeHtml(j.source_label)} | ${escapeHtml(j.source_mode || "Unknown source")}</div></div>${pill(j.status)}</div><div class="metric-grid" style="margin-top:10px">${renderMetric("Requests", `${shown(j.official_request_count)} / ${shown(j.request_budget)}`)}${renderMetric("Pages", shown(j.pages))}${renderMetric("Updated", j.updated_at || j.completed_at || "Unavailable")}${renderMetric("Dataset", j.result_dataset_id ? "Published" : "None")}</div><p class="meta" style="margin-top:8px">${j.status === "INTERRUPTED" ? "Historical interruption preserved for audit. It is not presented as an active blocking issue." : j.status === "PARTIAL" ? "Collected results were finalized where possible. Review checkpoint status before resuming." : "Result summary is preserved from canonical job state."}</p>${perChannel(j)}<div class="row" style="margin-top:10px">${j.result_dataset_id ? `<button class="secondary" onclick="go('datasets')">View dataset</button>` : ""}${j.status === "RUNNING" ? `<button class="secondary" data-cancel-job="${escapeHtml(j.job_id)}">Cancel</button>` : j.resumable ? `<button class="secondary" data-resume-job="${escapeHtml(j.job_id)}">Resume</button>` : ""}</div><details style="margin-top:10px"><summary>Technical details</summary><div class="meta mono" style="margin-top:8px">job_id=${escapeHtml(j.job_id)}<br>canonical_status=${escapeHtml(j.status)}<br>phase=${shown(j.phase)}<br>retries=${shown(j.retry_count)}<br>checkpoint=${j.checkpoint_available ? "available" : "none"}<br>quota_units=${shown(j.quota_units)}<br>resource_counts=${resources(j.resource_counts)}<br>failure=${shown(j.failure_summary)}<br>diagnostic=${shown(j.diagnostic_id)}</div></details></article>`).join("") : `<div class="empty">No collection jobs yet. Choose a source and start a bounded collection.</div>`;
    }
    async function loadDatasets() {
      const data=await api("/api/v2/public-data/datasets"); state.datasets=data.datasets || [];
      for (const dataset of state.datasets) {
        if (!state.datasetDetails[dataset.dataset_id]) {
          try { state.datasetDetails[dataset.dataset_id] = await api(`/api/v2/public-data/datasets/${encodeURIComponent(dataset.dataset_id)}`); } catch (_) {}
        }
      }
      byId("datasetList").innerHTML=state.datasets.length ? state.datasets.slice().reverse().map(d=>{
        const counts=datasetCounts(d);
        const detail=state.datasetDetails[d.dataset_id] || {};
        const coverage=detail.coverage || {};
        const purpose=detail.purpose || {};
        const why=purpose.why_this_dataset_exists || {};
        const historical=purpose.provenance_status === "CREATED_BEFORE_RESEARCH_PLAN_REQUIREMENT";
        const purposePanel=purpose.provenance_status === "PLAN_BACKED"
          ? `<div class="notice" style="margin-top:10px"><strong>VÌ SAO DATASET NÀY ĐƯỢC TẠO</strong><br>Mục tiêu nghiên cứu: ${escapeHtml(why.research_objective || "Unavailable")}<br>Câu hỏi nghiên cứu: ${escapeHtml((why.research_questions || []).join(" | ") || "Unavailable")}<br>Chiến lược nguồn: ${escapeHtml(why.source_strategy || "Unavailable")}<br>Mục đích sử dụng: ${escapeHtml((why.intended_use || []).join(", ") || "Unavailable")}<br>Phiên bản kế hoạch đã xác nhận: ${escapeHtml(why.confirmed_plan_revision ? `${why.confirmed_plan_revision.plan_id} / ${why.confirmed_plan_revision.revision}` : "Unavailable")}<br>Công việc tạo nguồn: ${escapeHtml((why.originating_jobs || []).join(", ") || "Unavailable")}</div>`
          : historical
            ? `<div class="notice" style="margin-top:10px"><strong>Được tạo trước khi hệ thống bắt buộc ghi Research Plan</strong><br>Mục đích tại thời điểm tạo: chưa được lưu chính thức.<br>Known facts: owner authorized collection; exact source identities; latest-100 boundary; public viewCount &gt; 1000; request budget 20; later used by Channel Continuation and Market Discovery workspaces.</div>`
            : `<div class="notice" style="margin-top:10px"><strong>Mục đích dataset lịch sử</strong><br>Mục đích tại thời điểm tạo: chưa được lưu chính thức.</div>`;
        return `<article class="card"><div class="split"><div><h3>${d.dataset_id === "public_dataset:611d48bc7b06125b9a6e" ? "Public Research Dataset - Four Channels" : "Public Research Dataset"}</h3><div class="meta">PUBLIC | ${escapeHtml((d.source_classifications || []).join(", ") || "PUBLIC_YOUTUBE_DATA")}</div></div><input class="dataset-select" type="checkbox" aria-label="Select dataset" value="${escapeHtml(d.dataset_id)}"></div>${pill(d.completeness_status)}<div class="metric-grid" style="margin-top:10px">${renderMetric("Channels", counts.channels)}${renderMetric("Candidate videos", counts.candidates)}${renderMetric("Full video records", counts.qualifying)}${renderMetric("Filtered", counts.filtered)}</div>${purposePanel}<div class="notice" style="margin-top:10px"><strong>NÓ CHỨA GÌ</strong><br>Source/channel counts, candidate records, qualifying records, filtered outcomes, coverage, and missing-data declarations.<br><strong>NÓ CÓ THỂ HỖ TRỢ</strong><br>${escapeHtml((purpose.what_it_can_support || []).join(", ") || "Only the intended uses recorded in the plan.")}<br><strong>NÓ KHÔNG THỂ CHỨNG MINH</strong><br>topic demand; niche profitability; factual historical truth; competitor private performance; guaranteed content success.</div><p class="meta" style="margin-top:8px">Ready to use. Strict public viewCount &gt; 1000 is an inclusion filter. Missing public values remain unavailable, not zero. Integrity: ${escapeHtml(d.integrity_status)}. Published ${escapeHtml(d.collected_at)}.</p><div class="row" style="margin-top:10px"><button class="secondary" data-view-dataset="${escapeHtml(d.dataset_id)}">View dataset details</button><button class="secondary" onclick="go('datasets')" aria-describedby="downloadPackHelp">Download Research Data Pack</button><a class="button secondary" href="/research-modes">Open in Research Modes</a><button class="secondary" type="button">Prepare independent source research</button><button class="secondary" onclick="go('jobs')">View collection job</button></div><div class="action-help">View dataset opens immutable coverage. Open in Research Modes uses the dataset as input for a manual external-ChatGPT workspace.</div><div class="meta" data-dataset-detail="${escapeHtml(d.dataset_id)}" style="margin-top:8px">Coverage rows: ${shown(coverage.row_count)} | Collected categories: ${escapeHtml((coverage.collected_data_categories || []).join(", ") || "Unavailable")}</div><details style="margin-top:10px"><summary>Audit details</summary><div class="meta mono" style="margin-top:8px">dataset_id=${escapeHtml(d.dataset_id)}<br>content_sha256=${escapeHtml(d.content_sha256)}<br>schema=${escapeHtml(d.schema_name)} ${escapeHtml(d.schema_version)}<br>file_count=${escapeHtml(d.file_count)}</div></details></article>`;
      }).join("") : `<div class="empty">No public dataset has been published. Complete a collection before exporting.</div>`;
    }
    async function loadExports() {
      const data=await api("/api/v2/public-data/exports"); state.exports=data.exports || [];
      byId("exportList").innerHTML=state.exports.length ? state.exports.slice().reverse().map(e=>`<article class="card"><div class="split"><div><h3>Market Research Data Pack</h3><div class="meta">${escapeHtml(e.dataset_ids.length)} dataset(s) | ${escapeHtml(e.created_at || "created")}</div></div>${pill(e.status)}</div><div class="meta" style="margin-top:8px">Files: ${escapeHtml(e.file_count || "Unavailable")} | ZIP size: ${escapeHtml(e.zip_size_bytes || "Unavailable")} bytes</div><details style="margin-top:10px"><summary>Audit details</summary><div class="meta mono" style="margin-top:8px">export_id=${escapeHtml(e.export_id)}<br>zip_sha256=${escapeHtml(e.zip_sha256 || "Unavailable")}</div></details><a class="button secondary" style="margin-top:10px" href="${escapeHtml(e.download_url)}">Download ZIP</a></article>`).join("") : `<div class="empty">No research pack has been generated yet.</div>`;
    }
    function canonicalBulkRowDetails(batch, row) {
      const sourceType=String(row.canonical_source_type || "");
      const canonicalId=sourceType === "VIDEO" ? row.canonical_video_id : row.canonical_channel_id;
      const resolved=sourceType === "VIDEO" ? batch.resolved_videos?.[row.canonical_video_id] : batch.resolved_channels?.[row.canonical_channel_id];
      const title=resolved?.snippet?.title || row.owner_readable_title || "Title unavailable";
      const officialHandle=sourceType === "CHANNEL" ? (resolved?.snippet?.customUrl || "Handle unavailable") : "Not applicable";
      const duplicateGroup=canonicalId ? `${sourceType.toLowerCase()}:${canonicalId}` : "Unavailable";
      return { canonicalId, title, officialHandle, duplicateGroup };
    }
    function renderBulk(batch) {
      state.bulkBatch=batch; byId("bulkActions").style.display="block";
      const totals=batch.totals || {}; const resolution=batch.resolution || {}; const counters=batch.collection_state?.counters || {};
      const estimated=batch.confirmation?.estimated_request_maximum ?? resolution.estimated_collection_request_maximum ?? "Pending";
      byId("bulkSummary").innerHTML=`<div class="card"><div class="split"><div><h3>${escapeHtml(friendlyStatusLabel(batch.status))}</h3><div class="meta">Input rows: ${escapeHtml(totals.total_rows || 0)} | Valid rows: ${escapeHtml((totals.candidate_channels || 0) + (totals.candidate_videos || 0))} | Invalid rows: ${escapeHtml(totals.invalid_rows || 0)} | Duplicates: ${escapeHtml(totals.duplicates || 0)} | Recognized channels: ${escapeHtml(totals.candidate_channels || 0)} | Direct videos: ${escapeHtml(totals.candidate_videos || 0)} | Resolution required: ${escapeHtml(totals.rows_requiring_official_resolution || 0)}</div></div>${techPill(resolution.status || "NOT_REQUESTED")}</div><div class="meta" style="margin-top:8px">Official resolution requests: ${escapeHtml(resolution.official_request_count || 0)} | Expected catalog boundary: ${escapeHtml(byId("bulkCatalogLimit").value)} | Estimated collection maximum: ${escapeHtml(estimated)}</div><div class="meta" style="margin-top:6px">Candidate videos checked: ${escapeHtml(counters.candidate_videos_resolved ?? "Pending")} | Included: ${escapeHtml(counters.qualifying_videos_collected ?? "Pending")} | Filtered: ${escapeHtml(counters.videos_filtered_below_view_threshold ?? "Pending")} | View count unavailable: ${escapeHtml(counters.videos_with_unavailable_view_count ?? "Pending")}</div></div>`;
      byId("bulkRows").innerHTML=`<div class="table-wrap"><table><thead><tr><th>Row</th><th>Input</th><th>Detected</th><th>Local identity</th><th>Status</th><th>Owner-readable title</th><th>Canonical ID</th><th>Official handle</th><th>Duplicate group</th><th>Resolution required</th><th>Resolution outcome</th><th>Duplicate row</th><th>Collection outcome</th></tr></thead><tbody>${(batch.rows || []).map(row=>{const details=canonicalBulkRowDetails(batch,row);return `<tr><td>${shown(row.input_row_number)}</td><td class="machine">${shown(row.sanitized_original_input)}</td><td>${shown(row.detected_input_type)}</td><td class="machine">${shown(row.locally_normalized_identity)}</td><td>${shown(row.validity_status)}</td><td>${shown(details.title)}</td><td class="machine">${shown(details.canonicalId)}</td><td class="machine">${shown(details.officialHandle)}</td><td class="machine">${shown(details.duplicateGroup)}</td><td>${row.resolution_required ? "YES" : "NO"}</td><td>${shown(row.resolution_status || row.validity_status)}</td><td>${shown(row.duplicate_of_row)}</td><td>${shown(row.collection_status)}${row.missing_or_failure_reason ? `<br><span class="meta">${shown(row.missing_or_failure_reason)}</span>` : ""}</td></tr>`;}).join("")}</tbody></table></div>`;
      byId("bulkResolveButton").disabled=batch.status !== "LOCAL_PREVIEW";
      byId("bulkCollectButton").disabled=batch.status !== "RESOLVED";
      updateBulkConfirmationSummary();
    }
    function updateBulkConfirmationSummary() {
      if (!state.bulkBatch) return;
      const channels=Number(state.bulkBatch?.resolution?.canonical_channel_count || 0);
      const limit=byId("bulkCatalogLimit").value;
      const pages=limit === "ALL" ? Number(byId("bulkMaxPages").value || 1) : Math.ceil(Number(limit) / 50);
      const budget=Number(byId("bulkRequestBudget").value || 0);
      const estimate=Math.min(budget, channels * pages * 2 + (byId("bulkPlaylists").checked ? channels * 2 : 0));
      const threshold=byId("bulkThresholdEnabled").checked ? `public viewCount > ${byId("bulkMinimumViews").value}` : "disabled";
      byId("bulkConfirmationSummary").textContent=`Candidate catalog: ${limit} | Estimated collection requests: up to ${estimate} | Hard budget: ${budget} | Public-view inclusion rule: ${threshold}`;
    }
    async function loadBulkBatches() {
      const data=await api("/api/v2/public-data/bulk"); state.bulkBatches=data.batches || [];
      byId("bulkHistory").innerHTML=state.bulkBatches.length ? state.bulkBatches.slice().reverse().map(batch=>`<article class="card"><div class="split"><div><h3>Bulk seed batch</h3><div class="meta">${escapeHtml(batch.created_at)} | ${escapeHtml((batch.rows || []).length)} row(s)</div></div>${pill(batch.status)}</div><button class="secondary" data-view-bulk="${escapeHtml(batch.batch_id)}" style="margin-top:10px">View technical batch</button></article>`).join("") : "";
    }
    function renderPlanCard(plan) {
      const sources=(plan.selected_sources || []).map(source => source.source_label).join(", ") || "No source";
      const dataset=(plan.resulting_datasets || [])[0] || "None";
      const jobs=(plan.associated_collection_jobs || []).join(", ") || "None";
      return `<article class="card"><div class="split"><div><h3>${escapeHtml(plan.title)}</h3><div class="meta">${escapeHtml(plan.objective_statement)}</div></div>${pill(plan.status)}</div><div class="meta" style="margin-top:8px">Target channel/project: ${escapeHtml(plan.target?.label || plan.target?.channel_id || "Not specified")}<br>Selected sources: ${escapeHtml(sources)}<br>Intended use: ${escapeHtml((plan.intended_downstream_use || []).join(", "))}<br>Created: ${escapeHtml(plan.created_at)} | Confirmed: ${escapeHtml(plan.confirmed_at || "Not confirmed")}<br>Collection job status: ${escapeHtml(jobs)}<br>Resulting dataset: <span class="mono">${escapeHtml(dataset)}</span><br>Next owner action: ${escapeHtml(planNextAction(plan))}</div><div class="row" style="margin-top:10px">${plan.status === "CONFIRMED" ? `<button class="secondary" data-plan-collect="${escapeHtml(plan.plan_id)}">Xác nhận và thu dữ liệu</button>` : ""}${dataset !== "None" ? `<button class="secondary" onclick="go('datasets')">View dataset</button><a class="button secondary" href="/research-modes">Open in Research Modes</a>` : ""}</div><details style="margin-top:10px"><summary>Chi tiết kỹ thuật</summary><div class="meta mono" style="margin-top:8px">plan_id=${escapeHtml(plan.plan_id)}<br>revision=${escapeHtml(plan.revision)}<br>schema=${escapeHtml(plan.schema_name)} ${escapeHtml(plan.schema_version)}<br>candidate_snapshots=${escapeHtml((plan.candidate_source_snapshot_ids || []).join(", ") || "None")}</div></details></article>`;
    }
    async function loadPlans() {
      const data=await api("/api/v2/public-data/research-plans"); state.plans=data.plans || [];
      byId("researchPlanList").innerHTML=state.plans.length ? state.plans.map(renderPlanCard).join("") : `<div class="empty">No Research Plans yet. Start with a purpose, questions, sources, rationale, scope, and confirmation.</div>`;
      const confirmed=state.plans.filter(plan => plan.status === "CONFIRMED");
      byId("confirmedPlanCollectionList").innerHTML=confirmed.length ? confirmed.map(plan=>`<article class="card"><h3>${escapeHtml(plan.title)}</h3><p class="meta">${escapeHtml(plan.objective_statement)}</p><div class="row" style="margin-top:10px"><button class="secondary" data-plan-collect="${escapeHtml(plan.plan_id)}">Xác nhận và thu dữ liệu</button></div><div class="action-help">Calls the API and creates one bounded collection job. Does not perform analysis.</div></article>`).join("") : `<div class="empty">No confirmed plan is ready for collection. Confirm a Research Plan first.</div>`;
    }
    async function refresh() { await Promise.all([loadConnection(), loadJobs()]); await Promise.all([loadPlans(), loadSources(), loadDatasets(), loadExports(), loadBulkBatches()]); renderOverview(); updatePlanReview(); }
    ["planObjectiveType","planTitle","planObjective","planQuestions","planSourceStrategy","planSource","planSourceRole","planSourceRationale","planBudget","planPages","planResults"].forEach(id => byId(id).addEventListener("input", updatePlanReview));
    byId("ownerSourceLinks").addEventListener("input", () => { state.ownerInputs = []; updatePlanReview(); });
    byId("validateOwnerLinksButton").addEventListener("click", previewOwnerLinks);
    document.querySelectorAll("#intendedUseChoices input,.data-category").forEach(node => node.addEventListener("change", updatePlanReview));
    byId("researchPlanForm").addEventListener("submit", async (event)=>{ event.preventDefault(); try { const data=await api("/api/v2/public-data/research-plans",{method:"POST",body:JSON.stringify(buildPlanPayload())}); state.currentPlan=data.plan; message("researchPlanStatus", "Draft Research Plan saved. No API call was made."); await refresh(); } catch(error) { message("researchPlanStatus", error.message, true); } });
    byId("confirmPlanButton").addEventListener("click", async ()=>{ try { if (!state.currentPlan) { const data=await api("/api/v2/public-data/research-plans",{method:"POST",body:JSON.stringify(buildPlanPayload())}); state.currentPlan=data.plan; } if (!byId("planConfirmation").checked) throw new Error("Tick the confirmation box before confirming the plan."); const confirmed=await api(`/api/v2/public-data/research-plans/${encodeURIComponent(state.currentPlan.plan_id)}/confirm`,{method:"POST",body:JSON.stringify({accepted:true})}); state.currentPlan=confirmed.plan; message("researchPlanStatus", "Research Plan confirmed. No API call was made."); await refresh(); } catch(error) { message("researchPlanStatus", error.message, true); } });
    async function collectPlan(planId) { const result=await api(`/api/v2/public-data/research-plans/${encodeURIComponent(planId)}/collect`,{method:"POST",body:"{}"}); message("collectionStatus", `Plan-backed collection ${friendlyStatusLabel(result.job.status).toLowerCase()} with ${result.job.official_request_count} official request(s).`); await refresh(); go("jobs"); }
    document.addEventListener("click", async (event)=>{ const button=event.target.closest("[data-plan-collect]"); if (!button) return; try { await collectPlan(button.dataset.planCollect); } catch(error) { message("collectionStatus", error.message, true); message("researchPlanStatus", error.message, true); } });
    byId("collectPlanButton").addEventListener("click", async ()=>{ try { if (!state.currentPlan || state.currentPlan.status !== "CONFIRMED") { if (!byId("planConfirmation").checked) throw new Error("Tick the confirmation box before collecting."); const data=await api("/api/v2/public-data/research-plans",{method:"POST",body:JSON.stringify(buildPlanPayload())}); const confirmed=await api(`/api/v2/public-data/research-plans/${encodeURIComponent(data.plan.plan_id)}/confirm`,{method:"POST",body:JSON.stringify({accepted:true})}); state.currentPlan=confirmed.plan; } await collectPlan(state.currentPlan.plan_id); } catch(error) { message("researchPlanStatus", error.message, true); } });
    byId("candidateSearchButton").addEventListener("click", async ()=>{ try { const snapshot=await api("/api/v2/public-data/research-plans/candidate-search",{method:"POST",body:JSON.stringify({query:byId("candidateQuery").value,region_code:byId("candidateRegion").value,result_limit:Number(byId("candidateLimit").value),request_budget:Number(byId("candidateBudget").value)})}); byId("candidateResults").innerHTML=(snapshot.items || []).map(item=>`<article class="card"><h3>${escapeHtml(item.title || "Candidate")}</h3><div class="meta">Found as a candidate through API search | ${escapeHtml(item.result_type)} | Position ${escapeHtml(item.result_position)} | Snapshot ${escapeHtml(item.snapshot_at)}</div><div class="meta mono" style="margin-top:8px">canonical_channel_id=${escapeHtml(item.canonical_channel_id || "Unavailable")}<br>canonical_video_id=${escapeHtml(item.canonical_video_id || "Unavailable")}</div><div class="row" style="margin-top:10px"><button class="secondary" type="button">Chọn làm nguồn nghiên cứu</button><button class="secondary" type="button">Bỏ qua</button><button class="secondary" type="button">Xem dữ liệu công khai</button></div><div class="action-help">Selection only updates the draft plan. It does not register a source or collect channel catalogs automatically.</div></article>`).join("") || `<div class="empty">No candidate sources were returned.</div>`; message("researchPlanStatus", "Candidate search snapshot created. No source was registered and no collection started."); } catch(error) { message("researchPlanStatus", error.message, true); } });
    byId("replaceKeyButton").addEventListener("click", () => { const form=byId("connectionForm"); const expanded=form.hidden; form.hidden=!expanded; byId("replaceKeyButton").setAttribute("aria-expanded", String(expanded)); if (expanded) byId("apiKey").focus(); });
    byId("revalidateButton").addEventListener("click", async () => { try { await loadConnection(); message("connectionStatus", "Connection status refreshed. No key was displayed."); } catch(error) { message("connectionStatus", error.message, true); } });
    byId("connectionForm").addEventListener("submit", async (event)=>{ event.preventDefault(); const input=byId("apiKey"); try { await api("/api/v2/public-data/connection", {method:"POST", body:JSON.stringify({api_key:input.value})}); input.value=""; byId("connectionForm").hidden=true; byId("replaceKeyButton").setAttribute("aria-expanded","false"); message("connectionStatus", "Credential saved in the Research secure store."); await loadConnection(); renderOverview(); } catch(error) { input.value=""; message("connectionStatus", error.message, true); } });
    byId("revokeButton").addEventListener("click", async ()=>{ try { await api("/api/v2/public-data/connection/revoke", {method:"POST", body:"{}"}); message("connectionStatus", "Credential revoked."); await loadConnection(); renderOverview(); } catch(error) { message("connectionStatus", error.message, true); } });
    byId("channelSourceForm").addEventListener("submit", async (event)=>{ event.preventDefault(); try { await api("/api/v2/public-data/sources", {method:"POST", body:JSON.stringify({source_mode:"CHANNEL",label:byId("channelLabel").value,channel:byId("channelReference").value})}); event.target.reset(); message("sourceStatus", "Channel source saved. No collection was started."); await loadSources(); renderOverview(); } catch(error) { message("sourceStatus", error.message, true); } });
    byId("querySourceForm").addEventListener("submit", async (event)=>{ event.preventDefault(); try { await api("/api/v2/public-data/sources", {method:"POST", body:JSON.stringify({source_mode:"MARKET_QUERY",label:byId("queryLabel").value,query:byId("marketQuery").value,region_code:byId("regionCode").value,relevance_language:byId("languageCode").value,result_target:Number(byId("resultTarget").value)})}); event.target.reset(); byId("regionCode").value="US"; byId("languageCode").value="en"; byId("resultTarget").value="10"; message("sourceStatus", "Market query saved. No collection was started."); await loadSources(); renderOverview(); } catch(error) { message("sourceStatus", error.message, true); } });
    document.addEventListener("click", event => { const collect=event.target.closest("[data-source-collect]"); if (!collect) return; byId("planSource").value=collect.dataset.sourceCollect; showSection("new-plan"); updatePlanReview(); });
    document.querySelectorAll("input[name='collectionType']").forEach(input => input.addEventListener("change", () => {
      const value=document.querySelector("input[name='collectionType']:checked").value;
      byId("singleCollectionPanel").classList.toggle("active", value !== "bulk");
      byId("bulkCollectionPanel").classList.toggle("active", value === "bulk");
      byId("marketCollectionPanel").classList.toggle("active", value === "market");
    }));
    byId("collectionForm").addEventListener("submit", async (event)=>{ event.preventDefault(); const button=byId("collectButton"); button.disabled=true; message("collectionStatus", "Collecting one bounded public snapshot..."); try { const result=await api("/api/v2/public-data/collections", {method:"POST", body:JSON.stringify({source_id:byId("collectionSource").value,request_budget:Number(byId("requestBudget").value),max_pages:Number(byId("maxPages").value),max_results:Number(byId("maxResults").value)})}); message("collectionStatus", `Collection ${friendlyStatusLabel(result.job.status).toLowerCase()} with ${result.job.official_request_count} official request(s).`); await refresh(); } catch(error) { message("collectionStatus", error.message, true); } finally { button.disabled=!state.sources.length; } });
    byId("bulkPreviewForm").addEventListener("submit", async (event)=>{ event.preventDefault(); try { const file=byId("bulkFile").files[0]; if (file && file.size > 1000000) throw new Error("The selected file exceeds the 1 MB limit."); const text=file ? await file.text() : byId("bulkInput").value; let format=byId("bulkFormat").value; if (file && file.name.toLowerCase().endsWith(".csv")) format="CSV"; else if (file) format="TXT"; const batch=await api("/api/v2/public-data/bulk/preview",{method:"POST",body:JSON.stringify({input_text:text,input_format:format,csv_column:byId("bulkCsvColumn").value})}); renderBulk(batch); message("bulkStatus","URL list checked locally. No official request was made."); await loadBulkBatches(); } catch(error) { message("bulkStatus",error.message,true); } });
    byId("bulkResolveButton").addEventListener("click", async ()=>{ if (!state.bulkBatch) return; try { const batch=await api(`/api/v2/public-data/bulk/${encodeURIComponent(state.bulkBatch.batch_id)}/resolve`,{method:"POST",body:JSON.stringify({request_budget:Number(byId("bulkResolutionBudget").value)})}); renderBulk(batch); message("bulkStatus","Official identities resolved. Collection has not started."); await Promise.all([loadConnection(),loadBulkBatches()]); renderOverview(); } catch(error) { message("bulkStatus",error.message,true); } });
    byId("bulkThresholdEnabled").addEventListener("change", ()=>{ byId("bulkMinimumViews").disabled=!byId("bulkThresholdEnabled").checked; updateBulkConfirmationSummary(); });
    for (const id of ["bulkCatalogLimit","bulkRequestBudget","bulkMaxPages","bulkPlaylists","bulkMinimumViews"]) byId(id).addEventListener("change", updateBulkConfirmationSummary);
    byId("bulkCollectButton").addEventListener("click", async ()=>{ if (!state.bulkBatch) return; try { const result=await api(`/api/v2/public-data/bulk/${encodeURIComponent(state.bulkBatch.batch_id)}/collect`,{method:"POST",body:JSON.stringify({confirmation:byId("bulkConfirmation").value,catalog_limit:byId("bulkCatalogLimit").value,request_budget:Number(byId("bulkRequestBudget").value),max_pages:Number(byId("bulkMaxPages").value),include_playlists:byId("bulkPlaylists").checked,minimum_public_views_enabled:byId("bulkThresholdEnabled").checked,minimum_public_views:Number(byId("bulkMinimumViews").value)})}); renderBulk(result.batch); message("bulkStatus",`Bulk collection ${friendlyStatusLabel(result.job.status).toLowerCase()} with ${result.job.official_request_count} official collection request(s).`); await refresh(); } catch(error) { message("bulkStatus",error.message,true); } });
    byId("bulkHistory").addEventListener("click", async (event)=>{ const button=event.target.closest("[data-view-bulk]"); if (!button) return; try { showSection("collect"); renderBulk(await api(`/api/v2/public-data/bulk/${encodeURIComponent(button.dataset.viewBulk)}`)); } catch(error) { message("bulkStatus",error.message,true); } });
    byId("exportButton").addEventListener("click", async ()=>{ const selected=[...document.querySelectorAll(".dataset-select:checked")].map(node=>node.value); try { const result=await api("/api/v2/public-data/exports", {method:"POST", body:JSON.stringify({dataset_ids:selected})}); message("exportStatus", "Public Data Pack is ready."); await loadExports(); window.location.href=result.download_url; } catch(error) { message("exportStatus", error.message, true); } });
    byId("jobTable").addEventListener("click", async (event)=>{ const cancel=event.target.closest("[data-cancel-job]"); const resume=event.target.closest("[data-resume-job]"); try { if (cancel) await api(`/api/v2/public-data/collections/${encodeURIComponent(cancel.dataset.cancelJob)}/cancel`,{method:"POST",body:"{}"}); if (resume) await api(`/api/v2/public-data/collections/${encodeURIComponent(resume.dataset.resumeJob)}/resume`,{method:"POST",body:"{}"}); await loadJobs(); renderOverview(); } catch(error) { message("collectionStatus",error.message,true); } });
    byId("datasetList").addEventListener("click", async (event)=>{ const button=event.target.closest("[data-view-dataset]"); if (!button) return; const id=button.dataset.viewDataset; const target=document.querySelector(`[data-dataset-detail="${CSS.escape(id)}"]`); try { const detail=await api(`/api/v2/public-data/datasets/${encodeURIComponent(id)}`); const c=detail.coverage; target.innerHTML=`${pill(detail.manifest.completeness_status)}<br>Rows: ${escapeHtml(c.row_count)}<br>Collected: ${escapeHtml((c.collected_data_categories || []).join(", ") || "None")}<br>Unavailable: ${escapeHtml((c.unavailable_data_categories || []).join(", ") || "None")}`; } catch(error) { target.textContent=error.message; } });
    showSection(sectionFromPath(location.pathname), false);
    refresh().catch(error=>message("connectionStatus", error.message, true));
    setInterval(()=>loadJobs().then(renderOverview).catch(()=>{}), 1500);
  </script>
</body>
</html>
"""
