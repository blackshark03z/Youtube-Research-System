RESEARCH_MODES_PAGE = r"""<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="icon" href="data:,">
  <title>Research Modes</title>
  <style>
    :root { color-scheme: light; font-family: Inter, ui-sans-serif, system-ui, sans-serif; background:#f4f6f9; color:#172033; }
    * { box-sizing:border-box; }
    html, body { margin:0; max-width:100%; overflow-x:hidden; }
    body { min-width:0; }
    a { color:#075bb5; }
    button, input, select, textarea { font:inherit; }
    button, .button { border:1px solid #0a67c7; background:#0a67c7; color:white; min-height:42px; padding:9px 14px; border-radius:6px; cursor:pointer; text-decoration:none; display:inline-flex; align-items:center; justify-content:center; gap:8px; max-width:100%; }
    button.secondary, .button.secondary { background:white; color:#075bb5; }
    button.ghost { background:#f7f9fc; color:#17324f; border-color:#c7d1de; }
    button:disabled, .button[aria-disabled="true"] { opacity:.55; cursor:not-allowed; }
    button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, summary:focus-visible, a:focus-visible { outline:3px solid #f4b400; outline-offset:2px; }
    header { background:white; border-bottom:1px solid #d8dee8; padding:14px clamp(16px,4vw,48px); display:flex; gap:20px; align-items:center; flex-wrap:wrap; min-width:0; }
    header strong { font-size:20px; }
    nav { display:flex; gap:8px; overflow-x:auto; max-width:100%; min-width:0; }
    nav a { white-space:nowrap; padding:8px 10px; }
    main { width:min(1360px,100%); margin:auto; padding:24px clamp(16px,4vw,48px) 56px; min-width:0; display:grid; gap:18px; }
    h1 { font-size:clamp(28px,4vw,42px); margin:0 0 8px; letter-spacing:0; }
    h2 { font-size:21px; margin:0 0 8px; letter-spacing:0; }
    h3 { font-size:17px; margin:0 0 6px; letter-spacing:0; overflow-wrap:break-word; word-break:normal; }
    p { line-height:1.55; margin:0; overflow-wrap:break-word; word-break:normal; }
    ol { margin:0 0 0 20px; padding:0; line-height:1.55; }
    summary { cursor:pointer; font-weight:750; }
    .muted { color:#5f6b7c; }
    .hero { display:grid; gap:8px; }
    .panel { background:white; border:1px solid #d8dee8; border-radius:8px; padding:18px; min-width:0; display:grid; gap:14px; }
    .step-grid, .cards, .summary-grid, .details-grid { display:grid; gap:14px; min-width:0; }
    .step-grid { grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); align-items:start; }
    .cards { grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); }
    .summary-grid, .details-grid { grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); }
    .goal-card { width:100%; min-width:0; border:1px solid #cbd6e2; background:#fbfcfe; color:#172033; border-radius:8px; padding:16px; display:grid; gap:12px; text-align:left; box-shadow:none; }
    .goal-card[aria-pressed="true"] { border-color:#0a67c7; box-shadow:0 0 0 3px rgba(10,103,199,.14); background:#f5f9ff; }
    .goal-card strong { font-size:18px; overflow-wrap:break-word; word-break:normal; }
    .goal-top { display:flex; justify-content:space-between; gap:10px; align-items:flex-start; min-width:0; }
    .goal-copy { display:grid; gap:4px; min-width:0; }
    .kv { min-width:0; display:grid; gap:3px; }
    .kv .label { color:#5f6b7c; font-size:13px; font-weight:650; }
    .kv .value { font-weight:760; overflow-wrap:break-word; word-break:normal; }
    .actions { display:flex; gap:8px; flex-wrap:wrap; align-items:center; min-width:0; }
    .badges { display:flex; gap:7px; flex-wrap:wrap; min-width:0; }
    .badge { border:1px solid #c8d2df; background:#eef2f7; padding:4px 8px; border-radius:999px; font-size:12px; font-weight:760; line-height:1.35; white-space:normal; overflow-wrap:break-word; word-break:normal; }
    .badge.good { background:#edf8f1; border-color:#b8dcc6; color:#205234; }
    .badge.warn { background:#fff7df; border-color:#e3c56e; color:#604200; }
    .badge.bad { background:#fff0f0; border-color:#dda8a8; color:#7c2020; }
    .warning { border-left:4px solid #d59b00; padding-left:12px; color:#463600; display:grid; gap:4px; }
    .refresh-notice { border-left:4px solid #0a67c7; padding:14px; background:#f5f9ff; display:grid; gap:8px; }
    .data-in-use { border:1px solid #d8dee8; border-radius:8px; padding:12px; background:#f8fafc; display:grid; gap:10px; min-width:0; }
    .download-explain { color:#4b5b6d; font-size:13px; display:grid; gap:2px; }
    .status { min-height:24px; color:#28533f; }
    .error { color:#a11616; }
    .field { display:grid; gap:6px; min-width:0; }
    label, legend { font-weight:700; }
    fieldset { border:1px solid #d8dee8; border-radius:8px; padding:14px; display:grid; gap:12px; min-width:0; }
    input, select, textarea { width:100%; min-width:0; padding:10px; border:1px solid #aeb8c7; border-radius:5px; background:white; color:#172033; }
    textarea { min-height:154px; resize:vertical; line-height:1.45; }
    .machine, code { font-family:ui-monospace,SFMono-Regular,Consolas,monospace; overflow-wrap:anywhere; word-break:break-word; }
    .history-item, .analysis-card, .analysis-item { border-top:1px solid #e3e7ed; padding-top:14px; min-width:0; display:grid; gap:12px; }
    .history-item.selected { border-left:4px solid #0a67c7; padding-left:14px; background:#fbfdff; }
    .analysis-item select { max-width:420px; }
    .section-label { color:#4c586a; font-size:13px; font-weight:760; text-transform:capitalize; }
    .technical-details { border:1px solid #e3e7ed; border-radius:8px; padding:11px 12px; background:#f8fafc; min-width:0; }
    .technical-details > summary { color:#405168; }
    .technical-body { margin-top:12px; display:grid; gap:10px; }
    .technical-details .details-grid { grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr)); }
    .technical-details .machine { display:block; min-width:0; max-width:100%; white-space:pre-wrap; overflow-wrap:anywhere; word-break:break-all; }
    .advanced-body { margin-top:14px; display:grid; gap:14px; }
    .owner-note { background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:12px; display:grid; gap:8px; min-width:0; }
    @media(max-width:720px) {
      header { align-items:flex-start; }
      nav { width:100%; }
      main { padding-top:18px; }
      .panel { padding:14px; }
      .step-grid, .cards, .summary-grid, .details-grid { grid-template-columns:1fr; }
      .actions > button, .actions > .button { width:100%; }
      .goal-top { display:grid; }
    }
  </style>
</head>
<body>
<header>
  <strong>Research System</strong>
  <nav aria-label="Research navigation">
    <a href="/">Research Briefs</a>
    <a href="/public-data">Public Data</a>
    <a href="/research-modes" aria-current="page"><strong>Research Modes</strong></a>
    <a href="http://127.0.0.1:8769/content-intelligence">Content Intelligence (Studio)</a>
  </nav>
</header>
<main>
  <section class="hero" aria-labelledby="pageTitle">
    <h1 id="pageTitle">Research Modes</h1>
    <div class="refresh-notice">
      <p><strong>Research Modes dùng bộ dữ liệu đã được chuẩn bị để gửi sang ChatGPT.</strong></p>
      <p>Trang này không thu hoặc cập nhật dữ liệu.</p>
      <p>Để xem độ mới hoặc lập kế hoạch cập nhật, mở Content Intelligence.</p>
      <div class="actions"><a class="button" href="http://127.0.0.1:8769/content-intelligence">Mở Content Intelligence</a></div>
    </div>
  </section>

  <section class="panel priority-data" aria-labelledby="dataHeading">
    <h2 id="dataHeading">1. Dữ liệu đang dùng và cách cập nhật</h2>
    <div id="selectedSummary" class="owner-note"><p>Đang tải bộ dữ liệu...</p></div>
  </section>

  <section class="panel" aria-labelledby="goalHeading">
    <h2 id="goalHeading">2. Tôi muốn nghiên cứu điều gì?</h2>
    <p class="muted">Chọn một thẻ mục tiêu có sẵn. Việc chọn thẻ chỉ đổi ngữ cảnh trên màn hình, không tạo workspace mới.</p>
    <div id="goalCards" class="cards" aria-live="polite"><p>Đang tải mục tiêu...</p></div>
  </section>

  <div class="step-grid">
    <section class="panel" aria-labelledby="sendHeading">
      <h2 id="sendHeading">3. Gửi dữ liệu đã chuẩn bị sang ChatGPT như thế nào?</h2>
      <ol>
        <li>Tải file ZIP của mục tiêu đang chọn.</li>
        <li>Mở một cuộc chat mới trong ChatGPT.</li>
        <li>Upload ZIP và yêu cầu ChatGPT đọc <code>CHATGPT_TASK.md</code> cùng <code>MODE_GUIDE.md</code>.</li>
        <li>Lưu câu trả lời cuối cùng thành file <code>.md</code> hoặc <code>.txt</code>.</li>
      </ol>
      <div class="actions">
        <a id="downloadLink" class="button" href="#" aria-disabled="true">Tải ZIP</a>
        <button id="sentButton" type="button" class="secondary">Đánh dấu đã gửi cho ChatGPT</button>
      </div>
      <div class="download-explain">
        <span>Tải lại workspace hiện tại.</span>
        <span>Không thu hoặc cập nhật dữ liệu.</span>
      </div>
      <p class="muted">Nút đánh dấu chỉ ghi lại trạng thái trong Research System, không gửi nội dung ra ngoài.</p>
      <div class="field">
        <label for="ownerPrompt">Lời nhắc có thể sao chép cho ChatGPT</label>
        <textarea id="ownerPrompt" readonly></textarea>
      </div>
      <div class="actions"><button id="copyPrompt" type="button" class="ghost">Sao chép lời nhắc</button></div>
    </section>

    <section id="importPanel" class="panel" aria-labelledby="importHeading">
      <h2 id="importHeading">4. Đưa câu trả lời của ChatGPT quay lại ở đâu?</h2>
      <div id="importScope" class="owner-note"><p>Đang tải mục tiêu nhập...</p></div>
      <div class="field">
        <label for="importFile">Chọn file kết quả</label>
        <input id="importFile" type="file" accept=".md,.txt,.json">
        <p class="muted">Chấp nhận Markdown, text UTF-8, hoặc strict JSON theo template hiện có.</p>
      </div>
      <div class="field">
        <label for="importNote">Ghi chú phiên phân tích</label>
        <input id="importNote" placeholder="Ví dụ: ChatGPT trả lời sau vòng kiểm tra đầu tiên">
      </div>
      <div class="warning">
        <p><strong>Kết quả nhập vẫn là phân tích bên ngoài.</strong></p>
        <p>Research System lưu dưới trạng thái <code>EXTERNAL_ANALYSIS</code> / <code>UNVERIFIED</code> / <code>PENDING</code>. Nó không tự trở thành evidence, brief, script, job, hoặc Production Package.</p>
      </div>
      <div class="actions"><button id="importButton" type="button">Nhập để xem xét</button></div>
      <div id="selectedImports"></div>
    </section>
  </div>

  <section class="panel" aria-labelledby="historyHeading">
    <h2 id="historyHeading">Các bộ dữ liệu đã chuẩn bị</h2>
    <p class="muted">Danh sách này giữ thông tin dễ đọc trước; mã định danh, checksum và schema nằm trong phần chi tiết kỹ thuật.</p>
    <div id="workspaceHistory"><p>Đang tải lịch sử...</p></div>
  </section>

  <section class="panel" aria-labelledby="sourceHeading">
    <h2 id="sourceHeading">Nguồn đã chấp nhận</h2>
    <div id="sourceSummary"><p>Đang tải nguồn đã chấp nhận...</p></div>
  </section>

  <details class="panel" aria-labelledby="advancedHeading">
    <summary id="advancedHeading">Tạo bộ dữ liệu khác — Nâng cao</summary>
    <div class="advanced-body">
      <p class="muted">Chỉ dùng khi owner thật sự muốn tạo workspace mới từ nguồn đã chấp nhận. Các thẻ mục tiêu phía trên luôn dùng workspace hiện có.</p>
      <form id="workspaceForm">
        <fieldset>
          <legend>Mục tiêu</legend>
          <div class="field">
            <label for="mode">Chế độ</label>
            <select id="mode" required>
              <option value="">Chọn chế độ</option>
              <option value="CHANNEL_CONTINUATION">Tiếp tục kênh sở hữu</option>
              <option value="MARKET_DISCOVERY">Khám phá thị trường công khai</option>
            </select>
          </div>
          <div class="field">
            <label for="title">Tiêu đề owner đọc được</label>
            <input id="title" maxlength="160" required>
          </div>
        </fieldset>
        <fieldset id="channelFields">
          <legend>Kênh sở hữu</legend>
          <div class="field"><label for="channelLabel">Tên kênh</label><input id="channelLabel" value="Mist of Ages"></div>
          <div class="field"><label for="channelId">Channel ID</label><input id="channelId" value="UCYVuamt3HabLFAicDxcsMdg"></div>
        </fieldset>
        <fieldset>
          <legend>Nguồn dữ liệu</legend>
          <div class="field"><label for="datasets">Source datasets</label><select id="datasets" multiple size="3" required></select></div>
          <div class="field"><label for="publicSources">Nguồn công khai</label><input id="publicSources" value="Kokishin, Deep Epoch, Venn Stories, 경제초고수"></div>
        </fieldset>
        <div class="warning"><p>Workspace mới vẫn không gọi AI, không phân tích và không tự phê duyệt.</p></div>
        <div class="field"><label for="workspaceConfirmation">Confirmation</label><input id="workspaceConfirmation" placeholder="CONFIRM_RESEARCH_MODE_WORKSPACE"></div>
        <div class="actions"><button type="submit">Tạo workspace nâng cao</button></div>
      </form>
    </div>
  </details>
  <p id="workspaceStatus" class="status" role="status"></p>
</main>
<script>
const $=id=>document.getElementById(id);
const state={source:null,sources:[],workspaces:[],selectedWorkspaceId:null};
const CONTENT_INTELLIGENCE_URL="http://127.0.0.1:8769/content-intelligence";
const STATUS_LABELS={
  READY:"Sẵn sàng",
  SENT_EXTERNALLY:"Đã gửi ra ngoài",
  RESPONSE_IMPORTED:"Đã nhập phản hồi",
  NOT_STARTED:"Chưa gửi",
  PENDING:"Chờ xem xét",
  IN_REVIEW:"Đang xem xét",
  EXTERNAL_ANALYSIS:"Phân tích bên ngoài",
  UNVERIFIED:"Chưa kiểm chứng",
  KEEP_FOR_REVIEW:"Giữ lại để xem xét",
  REJECT:"Loại bỏ",
  NEEDS_SOURCE_VERIFICATION:"Cần kiểm chứng nguồn",
  READY_FOR_MANUAL_RESEARCH_INTAKE:"Sẵn sàng đưa vào bước nghiên cứu thủ công"
};
const MODE_LABELS={
  CHANNEL_CONTINUATION:"Tiếp tục kênh Mist of Ages",
  MARKET_DISCOVERY:"Khám phá thị trường và xu hướng công khai"
};
const esc=value=>String(value??"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const human=value=>STATUS_LABELS[value]||MODE_LABELS[value]||String(value??"");
async function api(path,options={}){
  const response=await fetch("/api/v2/research-modes/"+path,{headers:{"Content-Type":"application/json"},...options});
  const data=await response.json();
  if(!response.ok)throw new Error(data.error?.message||"Request failed.");
  return data;
}
function message(text,error=false){$("workspaceStatus").textContent=text;$("workspaceStatus").classList.toggle("error",error);}
function modeChanged(){const channel=$("mode").value==="CHANNEL_CONTINUATION";$("channelFields").hidden=!channel;}
function safeDate(value){return value?String(value):"Chưa xác định";}
function ownerDate(value,withTime=false){
  if(!value)return "Chưa xác định";
  const date=new Date(value);
  if(Number.isNaN(date.getTime()))return String(value);
  const iso=date.toISOString();
  return withTime?`${iso.slice(0,10)} ${iso.slice(11,16)} UTC`:iso.slice(0,10);
}
function dateRange(item){
  const range=item?.data_date_range||item?.date_range||item?.collection_period||{};
  return {start:range.start_date||range.start||null,end:range.end_date||range.end||null};
}
function sourceDatasetsFor(workspace){
  const selected=new Set(workspace?.selected_dataset_ids||[]);
  return ((state.source?.selected_datasets)||[]).filter(item=>selected.has(item.dataset_id));
}
function newestDate(values){
  const dates=values.filter(Boolean).map(value=>new Date(value)).filter(date=>!Number.isNaN(date.getTime()));
  if(!dates.length)return null;
  return new Date(Math.max(...dates.map(date=>date.getTime()))).toISOString();
}
function ageDays(value){
  if(!value)return null;
  const date=new Date(value);
  if(Number.isNaN(date.getTime()))return null;
  return Math.max(0,Math.floor((Date.now()-date.getTime())/86400000));
}
function sourceRevisions(){
  return Object.fromEntries(((state.source?.source_revisions)||[]).map(item=>[item.dataset_id,item.source_manifest_sha256]));
}
function workspaceHasNewerSource(workspace){
  if(!workspace||!state.source)return false;
  if(workspace.selected_combined_export_id!==state.source.export_id)return true;
  const latest=sourceRevisions();
  const checks=workspace.source_manifest_checksums||{};
  return (workspace.selected_dataset_ids||[]).some(id=>latest[id]&&checks[id]&&latest[id]!==checks[id]);
}
function missingCategoriesFor(workspace){
  const selected=new Set(workspace?.selected_dataset_ids||[]);
  const labels=((state.source?.known_missing_data)||[])
    .filter(item=>!item.dataset_id||selected.has(item.dataset_id)||selected.size===0)
    .map(item=>ownerMissingCategory(item.category||item.status||"Chưa xác định"));
  return [...new Set(labels)];
}
function ownerMissingCategory(value){
  const key=String(value||"").toLowerCase();
  const labels={
    retention:"khả năng giữ chân người xem",
    daily_metrics:"chỉ số hằng ngày",
    subscriber_status:"trạng thái người đăng ký",
    comments:"bình luận",
    media:"media gốc",
    captions:"caption/phụ đề từ media",
    media_captions:"caption/phụ đề từ media",
    transcripts:"bản chép lời",
    private_analytics:"chỉ số phân tích riêng tư",
    threshold_filtered_video_records:"video bị lọc bởi ngưỡng xem công khai",
    reporting_channel_basic_a3:"gói reporting cơ bản",
    search_queries:"truy vấn tìm kiếm",
    google_trends:"Google Trends"
  };
  return labels[key]||String(value||"Chưa xác định").replaceAll("_"," ");
}
function workspacePreparedLabel(status){
  if(status==="READY")return "Đã chuẩn bị để tải ZIP";
  if(status==="SENT_EXTERNALLY")return "Đã đánh dấu gửi cho ChatGPT";
  return human(status);
}
function readinessFor(workspace){
  const datasets=sourceDatasetsFor(workspace);
  const missing=missingCategoriesFor(workspace);
  const newestObservation=newestDate(datasets.map(item=>dateRange(item).end||item.collected_at));
  const days=ageDays(newestObservation);
  if(missing.length)return {label:"Dữ liệu chưa đầy đủ",tone:"warn"};
  if(workspaceHasNewerSource(workspace))return {label:"Có dữ liệu nguồn mới hơn",tone:"warn"};
  if(days!==null&&days>=30)return {label:"Dữ liệu cần làm mới",tone:"bad"};
  if(days!==null&&days>=8)return {label:"Dữ liệu đang cũ dần",tone:"warn"};
  return {label:"Hiện hành",tone:"good"};
}
function contentIntelligenceHref(workspace){
  const params=new URLSearchParams();
  if(workspace?.mode==="CHANNEL_CONTINUATION")params.set("workflow","CHANNEL_DIRECTION");
  if(workspace?.mode==="MARKET_DISCOVERY")params.set("workflow","MARKET_NICHE_DISCOVERY");
  if(workspace?.workspace_id)params.set("research_workspace",workspace.workspace_id);
  return `${CONTENT_INTELLIGENCE_URL}${params.toString()?`?${params.toString()}`:""}`;
}
function dataInUseSummary(workspace){
  if(!workspace)return "";
  const datasets=sourceDatasetsFor(workspace);
  const owned=datasets.filter(item=>item.domain==="OWNED_CHANNEL");
  const pub=datasets.filter(item=>item.domain==="PUBLIC_RESEARCH");
  const ownedEnd=newestDate(owned.map(item=>dateRange(item).end));
  const publicSnapshot=newestDate(pub.map(item=>dateRange(item).end||item.collected_at));
  const combinedCreated=state.source?.created_at||null;
  const missing=missingCategoriesFor(workspace);
  const readiness=readinessFor(workspace);
  return `<section class="data-in-use" aria-label="Dữ liệu đang dùng">
    <div class="goal-top"><h3>DỮ LIỆU ĐANG DÙNG</h3>${badge(readiness.label,readiness.tone)}</div>
    <div class="summary-grid">
      <div class="kv"><span class="label">Dữ liệu kênh sở hữu mới đến ngày nào</span><span class="value">${esc(ownerDate(ownedEnd))}</span></div>
      <div class="kv"><span class="label">Snapshot dữ liệu công khai ngày nào</span><span class="value">${esc(ownerDate(publicSnapshot))}</span></div>
      <div class="kv"><span class="label">Combined Export được tạo khi nào</span><span class="value">${esc(ownerDate(combinedCreated,true))}</span></div>
      <div class="kv"><span class="label">Workspace được tạo khi nào</span><span class="value">${esc(ownerDate(workspace.created_at,true))}</span></div>
      <div class="kv"><span class="label">Nguồn công khai đang dùng</span><span class="value">${esc((workspace.selected_public_sources||[]).join(", ")||"Không có")}</span></div>
      <div class="kv"><span class="label">Các nhóm dữ liệu còn thiếu</span><span class="value">${esc(missing.length?missing.join(", "):"Không ghi nhận")}</span></div>
      <div class="kv"><span class="label">Trạng thái sẵn sàng</span><span class="value">${esc(readiness.label)}</span></div>
      <div class="kv"><span class="label">Có dữ liệu nguồn mới hơn hay không</span><span class="value">${workspaceHasNewerSource(workspace)?"Có":"Không"}</span></div>
    </div>
  </section>`;
}
function purposeFor(workspace){
  if(!workspace)return "";
  const contexts=workspace.dataset_purpose_context?.contexts||{};
  const datasetIds=workspace.selected_dataset_ids||[];
  const recorded=datasetIds.map(id=>contexts[id]).find(Boolean);
  if(recorded){
    if(recorded.provenance_status==="PLAN_BACKED"){
      const questions=(recorded.research_questions||[]).join(" · ");
      return `Mục đích dataset đã ghi: ${recorded.research_objective||"chưa có mục tiêu đọc được"}${questions?` Câu hỏi: ${questions}`:""}`;
    }
    if(recorded.provenance_status==="CREATED_BEFORE_RESEARCH_PLAN_REQUIREMENT"){
      return "Mục đích tại thời điểm tạo: chưa được lưu chính thức. Dataset này được tạo trước yêu cầu Research Plan.";
    }
  }
  if(workspace.mode==="CHANNEL_CONTINUATION"){
    const channel=workspace.target_owned_channel?.label||"kênh sở hữu";
    return `Tiếp tục nghiên cứu cho ${channel}, giữ riêng dữ liệu kênh sở hữu và quan sát công khai.`;
  }
  return "Khám phá chủ đề, cụm nội dung và khoảng trống thị trường từ dữ liệu công khai đã chọn.";
}
function selectedWorkspace(){return state.workspaces.find(item=>item.workspace_id===state.selectedWorkspaceId)||null;}
function sourceForWorkspace(workspace){
  return state.sources.find(item=>item.export_id===workspace?.selected_combined_export_id)||state.sources[0]||null;
}
function syncSourceToSelection(){state.source=sourceForWorkspace(selectedWorkspace());}
function formatTime(value){return value?new Date(value).toLocaleString("vi-VN",{hour12:false}):"Chưa có";}
function ownerPrompt(workspace){
  if(!workspace)return "";
  return [
    `Tôi đã upload một ZIP Research Modes cho mục tiêu: ${workspace.title}.`,
    "Hãy đọc CHATGPT_TASK.md và MODE_GUIDE.md trước khi phân tích.",
    "Chỉ dùng dữ liệu trong ZIP và tôn trọng SOURCE_BOUNDARIES.md.",
    "Giữ riêng quan sát, giả thuyết, đề xuất, câu hỏi chưa rõ và các tuyên bố cần kiểm chứng.",
    "Không biến nội dung thành evidence, Research Brief, script, job, hoặc Production Package.",
    "Trả lời bằng tiếng Việt và giúp tôi lưu phần trả lời cuối cùng thành file .md hoặc .txt để nhập lại vào Research System."
  ].join("\n");
}
function badge(value,extra=""){return `<span class="badge ${extra}">${esc(human(value))}</span>`;}
function technicalPairs(pairs){
  return `<div class="details-grid">${pairs.map(([label,value])=>`<div class="kv"><span class="label">${esc(label)}</span><span class="value machine">${esc(value)}</span></div>`).join("")}</div>`;
}
function renderSourceSummary(){
  const source=state.source;
  if(!source){$("sourceSummary").innerHTML="<p>Đang tải nguồn đã chấp nhận...</p>";return;}
  const datasets=source.selected_datasets||[];
  const coverage=source.coverage||{};
  const owned=datasets.filter(item=>item.domain==="OWNED_CHANNEL").length;
  const pub=datasets.filter(item=>item.domain==="PUBLIC_RESEARCH").length;
  const missing=(source.known_missing_data||[]).length;
  $("sourceSummary").innerHTML=`
    <div class="summary-grid">
      <div class="kv"><span class="label">Trạng thái nguồn</span><span class="value">Đã chuẩn bị để tải ZIP</span></div>
      <div class="kv"><span class="label">Dữ liệu sở hữu</span><span class="value">${owned} bộ</span></div>
      <div class="kv"><span class="label">Dữ liệu công khai</span><span class="value">${pub} bộ</span></div>
      <div class="kv"><span class="label">Thiếu dữ liệu đã ghi nhận</span><span class="value">${missing}</span></div>
    </div>
    <p class="muted">Nguồn đã chấp nhận chỉ chuẩn bị dữ liệu cho owner tải xuống. Trang này không gọi ChatGPT hoặc provider.</p>
    <details class="technical-details">
      <summary>Chi tiết kỹ thuật</summary>
      <div class="technical-body">
        ${technicalPairs([
          ["combined export",source.export_id],
          ["zip sha256",source.zip_sha256],
          ["coverage",JSON.stringify(coverage)],
          ["selected datasets",datasets.map(item=>`${item.domain}:${item.dataset_id}`).join(", ")],
          ["known missing data",JSON.stringify(source.known_missing_data||[])]
        ])}
      </div>
    </details>`;
  $("datasets").innerHTML=datasets.map(item=>{
    const label=item.domain==="OWNED_CHANNEL"?"Kênh sở hữu":"Nghiên cứu công khai";
    return `<option value="${esc(item.dataset_id)}" selected>${esc(label)} · ${esc(item.dataset_id)}</option>`;
  }).join("");
}
function renderGoalCards(){
  const workspaces=state.workspaces;
  if(!workspaces.length){
    $("goalCards").innerHTML="<div class=\"owner-note\"><p>Chưa có bộ dữ liệu sẵn. Mở phần nâng cao ở cuối trang nếu owner muốn tạo workspace mới.</p></div>";
    return;
  }
  const ordered=[
    ...workspaces.filter(item=>item.mode==="CHANNEL_CONTINUATION"),
    ...workspaces.filter(item=>item.mode==="MARKET_DISCOVERY"),
    ...workspaces.filter(item=>!["CHANNEL_CONTINUATION","MARKET_DISCOVERY"].includes(item.mode))
  ];
  $("goalCards").innerHTML=ordered.map(item=>{
    const selected=item.workspace_id===state.selectedWorkspaceId;
    const readiness=readinessFor(item);
    return `<button type="button" class="goal-card" data-select-workspace="${esc(item.workspace_id)}" aria-pressed="${selected?"true":"false"}">
      <span class="goal-top">
        <span class="goal-copy"><strong>${esc(item.title)}</strong><span class="muted">${esc(MODE_LABELS[item.mode]||item.mode)}</span></span>
        ${selected?badge("Đang chọn","good"):badge(readiness.label,readiness.tone)}
      </span>
      <span>${esc(purposeFor(item))}</span>
      <span class="badges">${badge(readiness.label,readiness.tone)}${badge(workspacePreparedLabel(item.workspace_status),"good")}${badge(item.owner_review_status)}<span class="badge">Phản hồi đã nhập: ${esc(item.external_analysis_import_count)}</span></span>
    </button>`;
  }).join("");
}
function renderSelectedSummary(){
  const workspace=selectedWorkspace();
  if(!workspace){
    $("selectedSummary").innerHTML="<p>Chưa có mục tiêu được chọn.</p>";
    $("importScope").innerHTML="<p>Chưa có mục tiêu nhập.</p>";
    $("downloadLink").setAttribute("aria-disabled","true");
    $("downloadLink").href="#";
    $("sentButton").disabled=true;
    $("importButton").disabled=true;
    $("ownerPrompt").value="";
    return;
  }
  $("downloadLink").removeAttribute("aria-disabled");
  $("downloadLink").href=`/api/v2/research-modes/workspaces/${encodeURIComponent(workspace.workspace_id)}/download`;
  $("sentButton").disabled=false;
  $("importButton").disabled=false;
  $("ownerPrompt").value=ownerPrompt(workspace);
  $("selectedSummary").innerHTML=`
    <div class="summary-grid">
      <div class="kv"><span class="label">Đang chọn</span><span class="value">${esc(workspace.title)}</span></div>
      <div class="kv"><span class="label">Mục tiêu</span><span class="value">${esc(MODE_LABELS[workspace.mode]||workspace.mode)}</span></div>
      <div class="kv"><span class="label">Trạng thái workspace</span><span class="value">${esc(workspacePreparedLabel(workspace.workspace_status))}</span></div>
      <div class="kv"><span class="label">Phản hồi đã nhập</span><span class="value">${esc(workspace.external_analysis_import_count)}</span></div>
    </div>
    <div class="actions">
      <a class="button" href="${esc(contentIntelligenceHref(workspace))}">Cập nhật dữ liệu cho mục tiêu này</a>
      <a class="button secondary" href="${esc(CONTENT_INTELLIGENCE_URL)}">Xem chi tiết dữ liệu đang dùng</a>
    </div>
    ${dataInUseSummary(workspace)}
    <p class="muted">${esc(purposeFor(workspace))}</p>`;
  $("importScope").innerHTML=`
    <div class="summary-grid">
      <div class="kv"><span class="label">File sẽ nhập vào</span><span class="value">${esc(workspace.title)}</span></div>
      <div class="kv"><span class="label">Trạng thái sau nhập</span><span class="value">Phân tích bên ngoài · Chưa kiểm chứng · Chờ xem xét</span></div>
    </div>`;
}
function dispositionOptions(value){
  const options=["","KEEP_FOR_REVIEW","REJECT","NEEDS_SOURCE_VERIFICATION","READY_FOR_MANUAL_RESEARCH_INTAKE"];
  return options.map(item=>`<option value="${item}" ${item===value?"selected":""}>${item?esc(human(item)):"Chọn trạng thái xem xét"}</option>`).join("");
}
function renderImportCard(workspace,analysis){
  const originalHref=`/api/v2/research-modes/workspaces/${encodeURIComponent(workspace.workspace_id)}/imports/${encodeURIComponent(analysis.analysis_id)}/download-original`;
  const items=(analysis.items||[]).map(item=>`<div class="analysis-item">
    <span class="section-label">${esc(item.section.replaceAll("_"," "))}</span>
    <p>${esc(item.content)}</p>
    <div class="field">
      <label>Trạng thái xem xét</label>
      <select aria-label="Trạng thái xem xét" data-review="${esc(workspace.workspace_id)}|${esc(analysis.analysis_id)}|${esc(item.item_id)}">${dispositionOptions(item.disposition)}</select>
    </div>
  </div>`).join("")||"<p class=\"muted\">File đã nhập nhưng không tạo item xem xét.</p>";
  return `<article class="analysis-card">
    <div class="goal-top">
      <div class="goal-copy">
        <h3>${esc(analysis.original_filename)}</h3>
        <p class="muted">${analysis.model_session_label?esc(analysis.model_session_label):"Không có ghi chú phiên phân tích"}</p>
      </div>
      <div class="badges">${badge(analysis.artifact_class,"warn")}${badge(analysis.verification)}${badge(analysis.approval)}</div>
    </div>
    <div class="actions"><a class="button secondary" href="${originalHref}">Tải bản gốc</a></div>
    ${items}
    <div class="field">
      <label>Confirmation để chuẩn bị bản nháp</label>
      <input data-intake-confirm="${esc(analysis.analysis_id)}" placeholder="CONFIRM_DRAFT_RESEARCH_INTAKE">
    </div>
    <div class="actions"><button class="secondary" type="button" data-intake="${esc(workspace.workspace_id)}|${esc(analysis.analysis_id)}">Chuẩn bị bản nháp nghiên cứu thủ công</button></div>
    <details class="technical-details">
      <summary>Chi tiết kỹ thuật của phản hồi</summary>
      <div class="technical-body">
        ${technicalPairs([
          ["analysis_id",analysis.analysis_id],
          ["content_sha256",analysis.content_sha256],
          ["artifact_class",analysis.artifact_class],
          ["verification",analysis.verification],
          ["approval",analysis.approval],
          ["source_export_ids",(analysis.source_export_ids||[]).join(", ")],
          ["source_dataset_ids",(analysis.source_dataset_ids||[]).join(", ")],
          ["parsing_result",JSON.stringify(analysis.parsing_result||{})],
          ["draft_research_intake_id",analysis.draft_research_intake_id||""]
        ])}
      </div>
    </details>
  </article>`;
}
function renderSelectedImports(){
  const workspace=selectedWorkspace();
  if(!workspace){$("selectedImports").innerHTML="";return;}
  const imports=workspace.imports||[];
  $("selectedImports").innerHTML=imports.length
    ? `<div class="owner-note"><strong>Phản hồi đã nhập cho mục tiêu này</strong></div>${imports.map(item=>renderImportCard(workspace,item)).join("")}`
    : "<div class=\"owner-note\"><p>Chưa có kết quả ChatGPT nào được nhập cho mục tiêu này.</p></div>";
}
function displayLabelEncodingStatus(workspace){
  if((workspace.refresh_lineage||{}).correction_reason==="NON_ASCII_SOURCE_LABEL_ENCODING_FIX"){
    return "CORRECTED_NON_ASCII_SOURCE_LABEL";
  }
  const sources=workspace.selected_public_sources||[];
  return sources.some(value=>String(value).includes("?????")||String(value).includes("\ufffd"))
    ? "HISTORICAL_KNOWN_DISPLAY_LABEL_ENCODING_DEFECT"
    : "NO_KNOWN_DEFECT";
}
function renderHistory(){
  if(!state.workspaces.length){
    $("workspaceHistory").innerHTML="<div class=\"owner-note\"><p>Chưa có bộ dữ liệu nào. Không có workspace nào được tạo tự động.</p></div>";
    return;
  }
  $("workspaceHistory").innerHTML=state.workspaces.map(item=>{
    const selected=item.workspace_id===state.selectedWorkspaceId;
    const readiness=readinessFor(item);
    return `<article class="history-item ${selected?"selected":""}">
      <div class="goal-top">
        <div class="goal-copy">
          <h3>${esc(item.title)}</h3>
          <p>${esc(purposeFor(item))}</p>
          <p class="muted">Tạo lúc: ${esc(formatTime(item.created_at))}</p>
        </div>
        <div class="badges">${badge(readiness.label,readiness.tone)}${badge(workspacePreparedLabel(item.workspace_status),"good")}${badge(item.owner_review_status)}<span class="badge">Phản hồi: ${esc(item.external_analysis_import_count)}</span></div>
      </div>
      ${dataInUseSummary(item)}
      <div class="actions">
        <a class="button" href="/api/v2/research-modes/workspaces/${encodeURIComponent(item.workspace_id)}/download">Tải ZIP</a>
        <a class="button" href="${esc(contentIntelligenceHref(item))}">Cập nhật dữ liệu cho mục tiêu này</a>
        <a class="button secondary" href="${esc(CONTENT_INTELLIGENCE_URL)}">Xem chi tiết dữ liệu đang dùng</a>
        <button class="secondary" type="button" data-sent="${esc(item.workspace_id)}">Đánh dấu đã gửi cho ChatGPT</button>
        <button class="secondary" type="button" data-select-import="${esc(item.workspace_id)}">Nhập phản hồi</button>
      </div>
      <div class="download-explain">
        <span>Tải lại workspace hiện tại.</span>
        <span>Không thu hoặc cập nhật dữ liệu.</span>
      </div>
      <details class="technical-details">
        <summary>Chi tiết kỹ thuật</summary>
        <div class="technical-body">
          ${technicalPairs([
            ["schema",`${item.schema_name} / ${item.schema_version}`],
            ["workspace_id",item.workspace_id],
            ["mode",item.mode],
            ["workspace_status",item.workspace_status],
            ["owner_review_status",item.owner_review_status],
            ["selected_combined_export_id",item.selected_combined_export_id],
            ["selected_dataset_ids",(item.selected_dataset_ids||[]).join(", ")],
            ["target_owned_channel",JSON.stringify(item.target_owned_channel||{})],
            ["selected_public_sources",(item.selected_public_sources||[]).join(", ")],
            ["display_label_encoding",displayLabelEncodingStatus(item)],
            ["refresh_lineage",JSON.stringify(item.refresh_lineage||{})],
            ["source_manifest_checksums",JSON.stringify(item.source_manifest_checksums||{})],
            ["pack_sha256",item.pack_sha256]
          ])}
        </div>
      </details>
    </article>`;
  }).join("");
}
function render(){
  renderSourceSummary();
  renderGoalCards();
  renderSelectedSummary();
  renderSelectedImports();
  renderHistory();
}
async function loadSources(){
  const data=await api("sources");
  state.sources=data.combined_exports||[];
  syncSourceToSelection();
  render();
}
async function loadWorkspaces(){
  const list=await api("workspaces");
  const details=await Promise.all((list.workspaces||[]).map(item=>api("workspaces/"+encodeURIComponent(item.workspace_id))));
  state.workspaces=details;
  if(!state.selectedWorkspaceId||!details.some(item=>item.workspace_id===state.selectedWorkspaceId)){
    const preferred=details.find(item=>item.mode==="CHANNEL_CONTINUATION")||details[0]||null;
    state.selectedWorkspaceId=preferred?preferred.workspace_id:null;
  }
  syncSourceToSelection();
  render();
}
function selectWorkspace(id,focusImport=false){
  state.selectedWorkspaceId=id;
  syncSourceToSelection();
  render();
  if(focusImport){
    $("importPanel").scrollIntoView({block:"start",behavior:"smooth"});
    $("importFile").focus();
  }
}
$("goalCards").addEventListener("click",event=>{
  const target=event.target.closest("[data-select-workspace]");
  if(target)selectWorkspace(target.dataset.selectWorkspace);
});
$("workspaceHistory").addEventListener("click",async event=>{
  const sent=event.target.closest("[data-sent]");
  const importer=event.target.closest("[data-select-import]");
  try{
    if(sent){await api(`workspaces/${encodeURIComponent(sent.dataset.sent)}/sent`,{method:"POST",body:"{}"});message("Đã ghi lại trạng thái gửi ngoài.");await loadWorkspaces();return;}
    if(importer){selectWorkspace(importer.dataset.selectImport,true);return;}
  }catch(error){message(error.message,true);}
});
$("sentButton").addEventListener("click",async()=>{
  const workspace=selectedWorkspace();
  if(!workspace)return;
  try{await api(`workspaces/${encodeURIComponent(workspace.workspace_id)}/sent`,{method:"POST",body:"{}"});message("Đã ghi lại trạng thái đã gửi cho ChatGPT.");await loadWorkspaces();}catch(error){message(error.message,true);}
});
$("copyPrompt").addEventListener("click",async()=>{
  try{await navigator.clipboard.writeText($("ownerPrompt").value);message("Đã sao chép lời nhắc.");}catch(error){message("Không thể sao chép tự động. Có thể chọn và sao chép thủ công.",true);}
});
$("importButton").addEventListener("click",async()=>{
  const workspace=selectedWorkspace();
  try{
    if(!workspace)throw new Error("Chọn một mục tiêu trước khi nhập.");
    const file=$("importFile").files[0];
    if(!file)throw new Error("Chọn file Markdown, text, hoặc JSON trước khi nhập.");
    const bytes=new Uint8Array(await file.arrayBuffer());
    let binary="";
    bytes.forEach(value=>binary+=String.fromCharCode(value));
    await api(`workspaces/${encodeURIComponent(workspace.workspace_id)}/imports`,{
      method:"POST",
      body:JSON.stringify({filename:file.name,content_base64:btoa(binary),model_session_label:$("importNote").value})
    });
    $("importFile").value="";
    $("importNote").value="";
    message("Đã nhập kết quả để owner xem xét.");
    await loadWorkspaces();
  }catch(error){message(error.message,true);}
});
$("selectedImports").addEventListener("click",async event=>{
  const intake=event.target.closest("[data-intake]");
  if(!intake)return;
  const [workspaceId,analysisId]=intake.dataset.intake.split("|");
  const confirmation=document.querySelector(`[data-intake-confirm="${CSS.escape(analysisId)}"]`).value;
  try{
    await api(`workspaces/${encodeURIComponent(workspaceId)}/imports/${encodeURIComponent(analysisId)}/draft-intake`,{method:"POST",body:JSON.stringify({confirmation})});
    message("Đã chuẩn bị bản nháp nghiên cứu thủ công.");
    await loadWorkspaces();
  }catch(error){message(error.message,true);}
});
$("selectedImports").addEventListener("change",async event=>{
  const select=event.target.closest("[data-review]");
  if(!select||!select.value)return;
  const [workspaceId,analysisId,itemId]=select.dataset.review.split("|");
  try{
    await api(`workspaces/${encodeURIComponent(workspaceId)}/imports/${encodeURIComponent(analysisId)}/items/${encodeURIComponent(itemId)}/review`,{method:"POST",body:JSON.stringify({disposition:select.value})});
    message("Đã lưu trạng thái xem xét.");
    await loadWorkspaces();
  }catch(error){message(error.message,true);}
});
$("mode").addEventListener("change",modeChanged);
$("workspaceForm").addEventListener("submit",async event=>{
  event.preventDefault();
  const mode=$("mode").value;
  const body={
    mode,
    title:$("title").value,
    selected_dataset_ids:[...$("datasets").selectedOptions].map(item=>item.value),
    selected_public_sources:$("publicSources").value.split(",").map(item=>item.trim()).filter(Boolean),
    target_owned_channel:mode==="CHANNEL_CONTINUATION"?{label:$("channelLabel").value,channel_id:$("channelId").value}:null,
    confirmation:$("workspaceConfirmation").value
  };
  try{
    const data=await api("workspaces",{method:"POST",body:JSON.stringify(body)});
    message(data.created?"Đã tạo workspace nâng cao.":"Workspace giống hệt đã tồn tại.");
    $("workspaceConfirmation").value="";
    state.selectedWorkspaceId=data.workspace.workspace_id;
    await loadWorkspaces();
  }catch(error){message(error.message,true);}
});
modeChanged();
Promise.all([loadSources(),loadWorkspaces()]).catch(error=>message(error.message,true));
</script>
</body>
</html>
"""
