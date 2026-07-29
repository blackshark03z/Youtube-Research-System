from __future__ import annotations


MARKET_DISCOVERY_PAGE = r"""<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <link rel="icon" href="data:,">
  <title>Khám phá thị trường hoặc niche mới</title>
  <style>
    :root{color-scheme:light;--ink:#172033;--muted:#5b6678;--line:#d7dde7;--bg:#f4f6f9;--panel:#fff;--accent:#155ec8;--good:#0b6d52;--warn:#8a5a00;--bad:#9d2b2b}
    *{box-sizing:border-box}
    html,body{margin:0;min-width:0;overflow-x:hidden;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,"Segoe UI",sans-serif}
    button,input,select,textarea{font:inherit}
    button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid #82b4ff;outline-offset:2px}
    header{min-height:64px;padding:12px clamp(16px,3vw,40px);display:flex;align-items:center;justify-content:space-between;gap:14px;background:#fff;border-bottom:1px solid var(--line)}
    nav{display:flex;flex-wrap:wrap;gap:8px;min-width:0}
    nav a{padding:7px 10px;color:#31405a;text-decoration:none;border-radius:4px}
    main{width:min(1440px,100%);margin:auto;padding:24px clamp(14px,3vw,40px) 56px;min-width:0}
    h1{margin:0;font-size:clamp(25px,3vw,36px);letter-spacing:0}
    h2{margin:0;font-size:20px;letter-spacing:0}
    h3{margin:0;font-size:17px;letter-spacing:0;overflow-wrap:normal;word-break:normal}
    p{margin:6px 0}
    .muted{color:var(--muted)}
    .hero{display:grid;gap:8px;margin-bottom:18px}
    .steps{display:flex;gap:8px;overflow-x:auto;padding:2px 0 8px;max-width:100%;scrollbar-width:thin}
    .step{flex:0 0 190px;min-width:190px;padding:8px 10px;border:1px solid var(--line);background:#fff;border-radius:5px}
    .step strong{display:block;font-size:12px;color:var(--muted)}
    .panel{margin-top:16px;padding:18px;background:var(--panel);border:1px solid var(--line);border-radius:6px;min-width:0}
    .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px;min-width:0}
    .field{display:grid;gap:5px;min-width:0}
    label{font-weight:700}
    input,select,textarea{width:100%;min-width:0;border:1px solid #aeb7c6;border-radius:5px;padding:9px 10px;background:#fff;color:var(--ink)}
    textarea{min-height:90px;resize:vertical}
    .help{font-size:13px;color:var(--muted)}
    .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;min-width:0}
    button,.button{min-height:42px;padding:8px 14px;border:1px solid #aeb7c6;border-radius:5px;background:#fff;color:#1f2c42;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;text-align:center}
    button.primary{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:700}
    button:disabled{cursor:not-allowed;opacity:.55}
    .notice{padding:10px 12px;border-left:4px solid #6f8eb7;background:#f2f6fb}
    .notice.warn{border-left-color:#c3902f;background:#fff9ea}
    .status{min-height:24px;color:var(--good);font-weight:700}
    .status.error{color:var(--bad)}
    .candidate{display:grid;gap:10px;min-width:0;padding:14px;border:1px solid var(--line);border-radius:6px;background:#fff}
    .candidate.selected{box-shadow:inset 4px 0 0 var(--accent)}
    .candidate-title{overflow-wrap:break-word;word-break:normal}
    .meta{color:var(--muted);overflow-wrap:anywhere}
    .pill{display:inline-flex;max-width:100%;padding:3px 7px;border:1px solid var(--line);border-radius:4px;background:#f8f9fb;font-size:12px;overflow-wrap:anywhere}
    .metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));gap:8px}
    .metric{min-width:0;padding:9px;border:1px solid #e1e6ef;border-radius:5px;background:#f8fafc;overflow-wrap:anywhere}
    .metric strong{display:block;font-size:12px;color:var(--muted)}
    details{min-width:0}
    summary{cursor:pointer;font-weight:700}
    .technical{margin-top:8px;padding:10px;background:#f7f8fa;overflow-wrap:anywhere}
    .tag-list{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
    .tag{display:inline-block;max-width:100%;padding:3px 7px;border:1px solid var(--line);border-radius:4px;overflow-wrap:anywhere}
    .question-choice{display:flex;align-items:flex-start;gap:8px;font-weight:400}
    .question-choice input{width:auto;margin-top:4px}
    [hidden]{display:none!important}
    @media(max-width:700px){
      header{align-items:flex-start;flex-direction:column}
      main{padding-top:18px}
      .grid,.metrics{grid-template-columns:minmax(0,1fr)}
      .row>button,.row>.button{width:100%}
      .panel{padding:14px}
      .step{flex-basis:160px;min-width:160px}
    }
  </style>
</head>
<body>
  <header>
    <strong>Research System</strong>
    <nav aria-label="Điều hướng">
      <a href="/public-data">Dữ liệu công khai</a>
      <a href="/public-data/market-discovery" aria-current="page">Khám phá thị trường</a>
      <a href="/research-modes">Research Modes</a>
      <a href="http://127.0.0.1:8769/content-intelligence">Quay lại Content Intelligence</a>
    </nav>
  </header>
  <main>
    <section class="hero">
      <h1>Khám phá thị trường hoặc niche mới</h1>
      <p class="muted">Research thu quan sát công khai. Research không tự trả lời hoặc kết luận câu hỏi.</p>
      <div class="steps" aria-label="Các bước">
        <div class="step"><strong>1</strong>Câu hỏi thị trường</div>
        <div class="step"><strong>2</strong>Phạm vi và cụm từ</div>
        <div class="step"><strong>3</strong>Snapshot ứng viên</div>
        <div class="step"><strong>4</strong>Chọn nguồn</div>
        <div class="step"><strong>5</strong>Thu dữ liệu công khai</div>
        <div class="step"><strong>6</strong>Pack và workspace</div>
      </div>
    </section>
    <section id="landing" class="panel">
      <div class="row" style="justify-content:space-between">
        <div><h2>Kế hoạch đang có</h2><p class="muted">Mỗi bước có quota đều cần một hành động riêng của owner.</p></div>
        <a class="button" href="/public-data/market-discovery/new">Bắt đầu khám phá thị trường mới</a>
      </div>
      <div id="flowList" class="grid" style="margin-top:12px"></div>
    </section>
    <section id="draftPanel" class="panel" hidden>
      <h2>1. Câu hỏi và phạm vi thị trường</h2>
      <form id="draftForm">
        <div class="grid" style="margin-top:12px">
          <div class="field"><label for="objective">Bạn đang muốn tìm hiểu thị trường hoặc niche nào?</label><textarea id="objective" required minlength="12" maxlength="1000"></textarea></div>
          <div class="field"><label for="questions">Câu hỏi nghiên cứu, mỗi dòng một câu</label><textarea id="questions" required></textarea><span class="help">Cần ít nhất một câu hỏi có ý nghĩa. Research chỉ thu quan sát công khai.</span></div>
          <div class="field"><label for="language">Ngôn ngữ</label><input id="language" value="en" required></div>
          <div class="field"><label for="region">Quốc gia hoặc vùng</label><input id="region" value="US" maxlength="2" required><label class="question-choice"><input id="globalScope" type="checkbox">Phạm vi toàn cầu</label><label for="apiRegionContext">Ngữ cảnh vùng cho API khi phạm vi là toàn cầu</label><input id="apiRegionContext" value="US" maxlength="2"></div>
          <div class="field"><label for="format">Định dạng nội dung</label><select id="format"><option value="DOCUMENTARY">Phim tài liệu</option><option value="EXPLAINER">Giải thích</option><option value="ANIMATION">Hoạt hình</option><option value="FACELESS_NARRATION">Thuyết minh không lộ mặt</option><option value="INTERVIEW">Phỏng vấn</option><option value="NEWS_COMMENTARY">Tin tức hoặc bình luận</option><option value="SHORT_FORM">Video ngắn</option><option value="LONG_FORM">Video dài</option><option value="OTHER">Khác</option></select></div>
          <div class="field"><label>Khoảng thời lượng mục tiêu</label><div class="row"><input id="minDuration" type="number" min="0" value="8" aria-label="Thời lượng tối thiểu, phút"><input id="maxDuration" type="number" min="1" value="30" aria-label="Thời lượng tối đa, phút"></div></div>
          <div class="field"><label for="audience">Ghi chú về khán giả</label><textarea id="audience"></textarea></div>
          <div class="field"><label for="included">Khái niệm đưa vào, mỗi dòng một mục</label><textarea id="included"></textarea></div>
          <div class="field"><label for="excluded">Khái niệm loại trừ, mỗi dòng một mục</label><textarea id="excluded"></textarea></div>
        </div>
        <h2 style="margin-top:18px">2. Cụm từ tìm kiếm</h2>
        <div class="grid" style="margin-top:12px">
          <div class="field"><label for="queries">Cụm từ, mỗi dòng một cụm</label><textarea id="queries" required></textarea><span class="help">Tối đa 5 cụm từ, 10 kết quả mỗi cụm, tối đa 50 ứng viên. Kiểm tra cục bộ không tốn quota.</span></div>
          <div class="field"><label for="candidateTypes">Loại ứng viên</label><select id="candidateTypes"><option value="channel,video">Kênh và video</option><option value="channel">Chỉ kênh</option><option value="video">Chỉ video</option></select><label for="searchBudget">Ngân sách Search Queries</label><input id="searchBudget" type="number" min="1" max="5" value="5"></div>
        </div>
        <div class="row" style="margin-top:14px">
          <button id="localReview" type="button">Xem lại cục bộ</button>
          <button id="saveDraft" class="primary" type="submit">Lưu bản nháp khám phá</button>
        </div>
      </form>
      <div id="localSummary" class="notice" style="margin-top:12px" hidden></div>
    </section>
    <section id="flowPanel" class="panel" hidden>
      <div id="flowSummary"></div>
      <div id="flowActions" class="row" style="margin-top:14px"></div>
      <p id="status" class="status" role="status"></p>
    </section>
    <section id="candidatePanel" class="panel" hidden>
      <h2>Ứng viên trong snapshot tìm kiếm API</h2>
      <p class="muted">Được tìm thấy như một ứng viên trong snapshot tìm kiếm API. Thứ tự trả về không phải điểm số hoặc đề xuất.</p>
      <div id="candidateList" class="grid" style="margin-top:12px"></div>
      <div id="collectionScope" style="margin-top:18px" hidden>
        <h2>Phạm vi thu dữ liệu công khai</h2>
        <div class="grid" style="margin-top:12px">
          <div class="field"><label for="videoLimit">Số video mới nhất mỗi kênh</label><select id="videoLimit"><option>25</option><option>50</option><option>100</option></select></div>
          <div class="field"><label for="pageLimit">Số trang tối đa</label><input id="pageLimit" type="number" min="1" max="50" value="2"></div>
          <div class="field"><label for="standardBudget">Ngân sách standard quota</label><input id="standardBudget" type="number" min="1" max="100" value="20"></div>
          <div class="field"><label class="question-choice"><input id="thresholdEnabled" type="checkbox">Bật bộ lọc public viewCount nghiêm ngặt</label><input id="thresholdValue" type="number" min="0" value="1000" disabled><span class="help">Khi bật, đúng 1000 bị loại; thiếu viewCount không phải zero; bộ lọc không chứng minh thành công hoặc nhu cầu.</span></div>
        </div>
        <div class="row" style="margin-top:12px"><button id="createRevision" class="primary" type="button">Tạo revision thu thập</button></div>
      </div>
    </section>
    <section id="resultPanel" class="panel" hidden><h2>Kết quả và giới hạn</h2><div id="resultSummary"></div><div id="resultActions" class="row" style="margin-top:12px"></div></section>
    <section class="panel">
      <h2>Google Trends CSV thủ công — Chưa triển khai</h2>
      <p class="muted">Google Trends dùng mức quan tâm tương đối đã chuẩn hóa, không phải lượng tìm kiếm tuyệt đối. Phase C không nhập file, không scrape và không gọi endpoint không chính thức.</p>
      <details><summary>Chi tiết kỹ thuật cho Phase D sau này</summary><div class="technical">Bản đặc tả tương lai sẽ lưu hash file gốc, thời điểm nhập, query, geography, time range, category, search type, tuyên bố chuẩn hóa 0–100, ngữ nghĩa missing/low-volume và attribution nguồn.</div></details>
    </section>
  </main>
  <script>
    const byId=id=>document.getElementById(id);
    const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));
    const lines=id=>byId(id).value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
    const api=async(path,options={})=>{const response=await fetch(path,{headers:{"Content-Type":"application/json"},...options});const data=await response.json();if(!response.ok)throw new Error(data.error?.message||data.message||"Yêu cầu thất bại.");return data};
    const message=(text,error=false)=>{byId("status").textContent=text;byId("status").classList.toggle("error",error)};
    const path=location.pathname;
    const match=path.match(/^\/public-data\/market-discovery\/(public_research_plan:[a-f0-9]{20})/);
    let detail=null;
    function draftPayload(){
      const questions=lines("questions"),queries=lines("queries"),types=byId("candidateTypes").value.split(",");
      return {title:byId("objective").value.slice(0,160),objective_statement:byId("objective").value,research_questions:questions,language:byId("language").value,region_code:byId("region").value,global_scope:byId("globalScope").checked,api_region_context:byId("apiRegionContext").value,content_format:byId("format").value,minimum_duration_minutes:Number(byId("minDuration").value),maximum_duration_minutes:Number(byId("maxDuration").value),target_audience_notes:byId("audience").value,included_concepts:lines("included"),excluded_concepts:lines("excluded"),search_queries_budget:Number(byId("searchBudget").value),candidate_limit:Math.min(50,queries.length*10),search_phrases:queries.map(phrase=>({phrase,intended_question:questions[0]||"",resource_types:types,maximum_results:10}))};
    }
    function localReview(){
      const data=draftPayload(),normalized=data.search_phrases.map(x=>x.phrase.trim().toLocaleLowerCase());
      if(data.objective_statement.trim().length<12)throw new Error("Mục tiêu cần ít nhất 12 ký tự.");
      if(!data.research_questions.length||data.research_questions[0].length<8)throw new Error("Cần ít nhất một câu hỏi nghiên cứu có ý nghĩa.");
      if(!data.search_phrases.length||data.search_phrases.length>5)throw new Error("Cần từ 1 đến 5 cụm từ.");
      if(new Set(normalized).size!==normalized.length)throw new Error("Có cụm từ trùng lặp.");
      if(data.search_queries_budget<data.search_phrases.length)throw new Error("Ngân sách Search Queries phải đủ cho mọi cụm từ.");
      byId("localSummary").hidden=false;
      byId("localSummary").innerHTML=`<strong>Kiểm tra cục bộ đạt.</strong><br>Mục tiêu: ${esc(data.objective_statement)}<br>Câu hỏi: ${data.research_questions.map(esc).join(" · ")}<br>Cụm từ: ${data.search_phrases.map(x=>esc(x.phrase)).join(" · ")}<br>Search Queries hard budget: ${esc(data.search_queries_budget)}. API calls: 0. Quota đã dùng: 0. Snapshot/job/dataset: 0.`;
      return data;
    }
    function metrics(items){return `<div class="metrics">${items.map(([label,value])=>`<div class="metric"><strong>${esc(label)}</strong>${esc(value??"Chưa có")}</div>`).join("")}</div>`}
    function stageLabel(value){return ({READY_FOR_DISCOVERY_REVIEW:"Sẵn sàng xem phạm vi",DISCOVERY_CONFIRMED:"Đã xác nhận phạm vi",CANDIDATES_READY:"Ứng viên đã sẵn sàng",READY_FOR_COLLECTION_REVIEW:"Sẵn sàng xem nguồn",COLLECTION_CONFIRMED:"Đã xác nhận thu dữ liệu",RESULTS_READY:"Kết quả đã sẵn sàng",READY_TO_ASSEMBLE:"Pack đã sẵn sàng",COMPLETED:"Hoàn tất"})[value]||value}
    async function loadLanding(){
      byId("landing").hidden=false;
      const data=await api("/api/v2/public-data/market-discovery");
      byId("flowList").innerHTML=(data.flows||[]).map(item=>{const plan=item.plan,m=plan.market_discovery;return `<article class="candidate"><h3>${esc(plan.title)}</h3>${metrics([["Trạng thái",stageLabel(m.derived_stage)],["Ứng viên",item.snapshot?.items?.length||0],["Nguồn đã chọn",plan.selected_sources?.length||0],["Search Queries",m.search_queries_consumed||0],["Standard quota",m.standard_quota_consumed||0]])}<a class="button" href="/public-data/market-discovery/${encodeURIComponent(plan.plan_id)}">Tiếp tục kế hoạch khám phá thị trường</a></article>`}).join("")||`<p class="muted">Chưa có kế hoạch Market Discovery.</p>`;
    }
    function renderSummary(){
      const plan=detail.plan,m=plan.market_discovery,s=detail.snapshot;
      const revisionOne=detail.discovery_revision,queries=revisionOne.market_discovery.search_phrases||[];
      byId("flowSummary").innerHTML=`<h2>${esc(plan.title)}</h2><p>${esc(plan.objective_statement)}</p>${metrics([["Trạng thái",stageLabel(m.derived_stage)],["Revision hiện tại",plan.revision],["Search Queries đã dùng",m.search_queries_consumed],["Standard quota đã dùng",m.standard_quota_consumed],["Ứng viên",s?.items?.length||0],["Nguồn đã chọn",plan.selected_sources.length]])}<h3>Revision 1 đã xác nhận</h3><p><strong>Năm truy vấn trong phạm vi:</strong></p><ol>${queries.map(item=>`<li>${esc(item.phrase)}</li>`).join("")}</ol><h3>Revision 2 đã xác nhận</h3><div class="grid">${(plan.selected_sources||[]).map(source=>`<article class="candidate"><h3 class="candidate-title">${esc(source.source_label)}</h3>${metrics([["Vai trò",source.source_role],["Câu hỏi hỗ trợ",(source.supports_questions||[]).length]])}<p><strong>Lý do lựa chọn:</strong> ${esc(source.owner_rationale)}</p></article>`).join("")}</div><div class="notice warn" style="margin-top:12px">Research thu thập quan sát công khai và không tự động trả lời các câu hỏi. Snapshot không chứng minh search volume, nhu cầu, lợi nhuận, độ bão hòa hoặc khả năng thành công.</div><details><summary>Chi tiết kỹ thuật</summary><div class="technical">Schema: ${esc(plan.schema_name)} / ${esc(plan.schema_version)}<br>Derived stage: ${esc(m.derived_stage)}<br>Plan: ${esc(plan.plan_id)}</div></details>`;
      const actions=[];
      if(plan.revision===1&&plan.status!=="CONFIRMED")actions.push(`<button id="confirmDiscovery" type="button">XÁC NHẬN PHẠM VI TÌM NGUỒN</button>`);
      if(plan.revision===1&&plan.status==="CONFIRMED"&&!s)actions.push(`<button id="dispatchDiscovery" class="primary" type="button">Xác nhận và tìm nguồn ứng viên</button>`);
      if(s)actions.push(`<a class="button" href="/public-data/market-discovery/${encodeURIComponent(plan.plan_id)}/candidates">Xem nguồn ứng viên</a>`);
      if(plan.revision===2&&!["CONFIRMED","COMPLETED"].includes(plan.status))actions.push(`<button id="confirmCollection" type="button">XÁC NHẬN NGUỒN VÀ PHẠM VI THU</button>`);
      if(plan.revision===2&&plan.status==="CONFIRMED"&&!plan.associated_collection_jobs.length)actions.push(`<button id="dispatchCollection" class="primary" type="button">Xác nhận và thu dữ liệu công khai</button>`);
      if(plan.resulting_datasets.length)actions.push(`<a class="button" href="/public-data/market-discovery/${encodeURIComponent(plan.plan_id)}/results">Xem kết quả</a>`);
      byId("flowActions").innerHTML=actions.join("");
      byId("confirmDiscovery")?.addEventListener("click",()=>mutate("confirm-discovery",{confirmation:"XAC_NHAN_PHAM_VI_TIM_NGUON"}));
      byId("dispatchDiscovery")?.addEventListener("click",()=>mutate("discover",{}));
      byId("confirmCollection")?.addEventListener("click",()=>mutate("confirm-collection",{confirmation:"XAC_NHAN_NGUON_VA_PHAM_VI_THU"}));
      byId("dispatchCollection")?.addEventListener("click",()=>mutate("collect",{}));
    }
    async function mutate(action,body){try{message("Đang xử lý…");await api(`/api/v2/public-data/market-discovery/${encodeURIComponent(detail.plan.plan_id)}/${action}`,{method:"POST",body:JSON.stringify(body)});location.reload()}catch(error){message(error.message,true)}}
    function renderCandidates(){
      const questions=detail.discovery_revision.research_questions,plan=detail.plan,completed=plan.revision>=2;
      byId("candidatePanel").hidden=false;
      if(completed){
        const decisions=new Map((plan.market_discovery.selection_decisions||[]).map(item=>[item.candidate_identity,item]));
        const selected=new Map((plan.selected_sources||[]).map(item=>[item.source_identity,item]));
        byId("candidateList").innerHTML=detail.snapshot.items.map((item,index)=>{const decision=decisions.get(item.candidate_identity)||{},source=selected.get(item.candidate_identity);return `<article class="candidate" data-index="${index}"><div class="row"><strong>Quyết định đã ghi</strong><span class="pill">${esc(decision.decision||"CHƯA GHI")}</span></div><h3 class="candidate-title">${esc(item.public_title||"Ứng viên công khai")}</h3><p class="meta">${item.provenance.map(p=>`${esc(p.originating_query)} · vị trí ${esc(p.result_position)} · ${esc(p.returned_resource_type||item.result_type)}`).join("<br>")}</p>${source?`${metrics([["Vai trò",source.source_role],["Câu hỏi hỗ trợ",(source.supports_questions||[]).length]])}<p><strong>Lý do lựa chọn:</strong> ${esc(source.owner_rationale)}</p>`:`<p><strong>Ghi chú review:</strong> ${esc(decision.owner_note||"Không có ghi chú bổ sung.")}</p>`}<details><summary>Chi tiết kỹ thuật</summary><div class="technical">Canonical identity: ${esc(item.candidate_identity)}<br>Snapshot lineage: ${esc(detail.snapshot.snapshot_id)}</div></details></article>`}).join("");
        byId("collectionScope").hidden=true;
        return;
      }
      byId("candidateList").innerHTML=detail.snapshot.items.map((item,index)=>`<article class="candidate" data-index="${index}"><div class="row"><label class="question-choice"><input class="candidate-select" type="checkbox" data-index="${index}">Chọn làm nguồn nghiên cứu</label><span class="pill">${esc(item.result_type)}</span></div><h3 class="candidate-title">${esc(item.public_title||"Ứng viên công khai")}</h3><p class="meta">Được tìm thấy như một ứng viên trong snapshot tìm kiếm API.<br>${item.provenance.map(p=>`${esc(p.originating_query)} · vị trí ${esc(p.result_position)} · ${esc(p.returned_resource_type||item.result_type)}`).join("<br>")}</p>${metrics([["Nguồn đã lưu",item.existing_saved_source?"Có":"Không"],["Plan khác đã dùng",item.used_by_another_plan?"Có":"Không"],["Trùng trong snapshot",item.duplicate_candidate?"Có":"Không"]])}<div class="field"><label>Quyết định cho ứng viên</label><select class="candidate-decision"><option value="SKIPPED_SCOPE_LIMIT">Bỏ qua do giới hạn phạm vi</option><option value="SKIPPED_NOT_RELEVANT">Bỏ qua vì không liên quan</option><option value="SKIPPED_DUPLICATE">Bỏ qua vì trùng canonical identity</option><option value="SKIPPED_EXISTING_SOURCE">Bỏ qua vì đã là nguồn hiện có</option><option value="SKIPPED_FORMAT_MISMATCH">Bỏ qua vì không phù hợp format</option><option value="SKIPPED_INSUFFICIENT_PUBLIC_CONTEXT">Bỏ qua vì thiếu ngữ cảnh công khai</option></select></div><div class="selection-fields" hidden><div class="field"><label>Vai trò nguồn</label><select class="source-role"><option value="MARKET_REFERENCE">Tham chiếu thị trường</option><option value="TOPIC_REFERENCE">Tham chiếu chủ đề</option><option value="PACKAGING_REFERENCE">Tham chiếu cách đóng gói</option><option value="COMPARISON_CHANNEL">Kênh so sánh</option><option value="DIRECT_VIDEO_REFERENCE">Video tham chiếu trực tiếp</option><option value="OWNER_SPECIFIED_OTHER">Khác do owner chỉ định</option></select></div><div class="field"><label>Lý do owner chọn nguồn</label><textarea class="rationale"></textarea></div><div class="field"><label>Câu hỏi được nguồn này hỗ trợ</label>${questions.map((q,qIndex)=>`<label class="question-choice"><input class="supported-question" type="checkbox" value="${esc(q)}" ${qIndex===0?"checked":""}>${esc(q)}</label>`).join("")}</div></div><details><summary>Chi tiết kỹ thuật</summary><div class="technical">Canonical identity: ${esc(item.candidate_identity)}<br>Snapshot lineage: ${esc(detail.snapshot.snapshot_id)}</div></details></article>`).join("");
      document.querySelectorAll(".candidate-select").forEach(box=>box.addEventListener("change",event=>{const card=event.target.closest(".candidate");card.classList.toggle("selected",event.target.checked);card.querySelector(".selection-fields").hidden=!event.target.checked;card.querySelector(".candidate-decision").disabled=event.target.checked;byId("collectionScope").hidden=!document.querySelector(".candidate-select:checked")}));
      byId("thresholdEnabled").addEventListener("change",event=>byId("thresholdValue").disabled=!event.target.checked);
      byId("createRevision").addEventListener("click",async()=>{try{const selected=[...document.querySelectorAll(".candidate-select:checked")].map(box=>{const card=box.closest(".candidate"),item=detail.snapshot.items[Number(box.dataset.index)];return {candidate_identity:item.candidate_identity,source_role:card.querySelector(".source-role").value,rationale:card.querySelector(".rationale").value,supports_questions:[...card.querySelectorAll(".supported-question:checked")].map(x=>x.value)}});const selectedIds=new Set(selected.map(x=>x.candidate_identity));const decisions=detail.snapshot.items.map((item,index)=>{const card=document.querySelector(`.candidate[data-index="${index}"]`);return {candidate_identity:item.candidate_identity,decision:selectedIds.has(item.candidate_identity)?"SELECTED":card.querySelector(".candidate-decision").value}});await mutate("collection-revision",{selected_sources:selected,candidate_decisions:decisions,latest_video_limit:Number(byId("videoLimit").value),max_pages:Number(byId("pageLimit").value),maximum_candidate_videos:Number(byId("videoLimit").value)*selected.length,standard_quota_budget:Number(byId("standardBudget").value),minimum_public_views_enabled:byId("thresholdEnabled").checked,minimum_public_views:Number(byId("thresholdValue").value)})}catch(error){message(error.message,true)}});
    }
    function renderResults(){
      const plan=detail.plan,m=plan.market_discovery,historical=detail.collection_review||{},review=detail.corrected_collection_review||historical,channels=review.per_channel||[],correction=detail.correction,coverage=review.metadata_coverage||{},quota=correction?.quota_presentation;
      const metadata=(review.video_metadata||[]).map(video=>`<details><summary>${esc(video.title||"Video công khai")}</summary><div class="technical"><strong>categoryId:</strong> ${video.category_state==="PRESENT"?esc(video.category_id):esc(video.category_state)}${video.category_title?` · ${esc(video.category_title)}`:""}<br><strong>Tags:</strong> ${video.tags_state==="NOT_RETURNED"?"API không trả về":video.tags_state==="NOT_REQUESTED_HISTORICALLY"?"Không được giữ trong dataset lịch sử":video.tags_state!=="PRESENT"?esc(video.tags_state):`${video.tags.length} tag`}</div>${video.tags_state==="PRESENT"?`<div class="tag-list">${video.tags.map(tag=>`<span class="tag">${esc(tag)}</span>`).join("")}</div>`:""}<details><summary>Định danh kỹ thuật</summary><div class="technical">${esc(video.video_id)}</div></details></details>`).join("");
      byId("resultPanel").hidden=false;
      byId("resultSummary").innerHTML=`${correction?`<div class="notice"><strong>Đã sửa lưu giữ metadata từ bằng chứng local</strong><br>Không có request YouTube mới. Dataset, Pack và workspace lịch sử vẫn bất biến và khả dụng.</div>`:""}${metrics([["Nguồn đã chọn",plan.selected_sources.length],["Nguồn đã thu thành công",review.successfully_resolved_sources??0],["Nguồn không khả dụng",review.unavailable_sources??0],["Video ứng viên",review.candidate_video_count??0],["Bản ghi công khai hoàn chỉnh",review.complete_public_records??0],["Bản ghi thiếu trường",review.records_with_missing_fields??0],["Video có categoryId",coverage.videos_with_category_id??0],["Video có tags",coverage.videos_with_tags??0],["API không trả tags",coverage.videos_where_tags_not_returned??0],["Tổng tags giữ nguyên",coverage.total_tags_retained??0],["Retry",review.retry_count??0],["Trạng thái thu thập",review.collection_status||stageLabel(m.derived_stage)],["Toàn vẹn",review.integrity_status||"Chưa ghi nhận"]])}${quota?`<h3>Chi phí lần chạy này</h3>${metrics([["Search Queries requests",quota.this_run.search_queries_requests],["Search Queries units",quota.this_run.search_queries_units],["Standard requests",quota.this_run.standard_requests],["Standard units",quota.this_run.standard_units]])}<h3>Bộ đếm vòng đời connection</h3>${metrics([["Requests",quota.connection_lifetime.requests],["Legacy/cumulative quota units",quota.connection_lifetime.legacy_or_cumulative_quota_units]])}<p class="meta">${esc(quota.connection_lifetime.limitation)}</p>`:""}<h3>Phạm vi theo kênh</h3><div class="grid">${channels.map(channel=>`<article class="candidate"><h3 class="candidate-title">${esc(channel.channel_title)}</h3>${metrics([["Video ứng viên",channel.candidate_videos],["Bản ghi hoàn chỉnh",channel.complete_public_records],["Có categoryId",channel.videos_with_category_id??0],["Có tags",channel.videos_with_tags??0],["API không trả tags",channel.videos_where_tags_not_returned??0],["Trạng thái",channel.collection_status]])}</article>`).join("")}</div><h3>Metadata kỹ thuật theo video</h3>${metadata}${detail.corrected_pack?`<h3>Market Discovery Pack đã sửa</h3>${metrics([["Trạng thái",detail.corrected_pack.status],["Dataset trong Pack",detail.corrected_pack.selected_dataset_ids.length]])}<p>Pack bất biến đã sửa sẵn sàng để tải xuống và nằm trong workspace revision mới.</p>`:detail.pack?`<h3>Market Discovery Pack</h3>${metrics([["Trạng thái",detail.pack.status],["Dataset trong pack",detail.pack.selected_dataset_ids.length]])}`:""}<p><strong>Giới hạn:</strong> ${(review.known_limitations||m.explicit_limitations).map(esc).join(" · ")}</p><details><summary>Chi tiết kỹ thuật</summary><div class="technical">Dataset hiện tại: ${esc(correction?.corrected_dataset_id||plan.resulting_datasets[0])}<br>Thời điểm quan sát gốc: ${esc(review.collected_at||"Chưa ghi nhận")}${correction?`<br>Dataset lịch sử: ${esc(correction.original_dataset_id)}<br>Pack lịch sử: ${esc(correction.original_pack_id)}<br>Workspace lịch sử: ${esc(correction.original_workspace_id)}`:""}</div></details>`;
      const actions=[];
      if(correction)actions.push(`<a class="button" href="/api/v2/public-data/market-discovery-packs/${encodeURIComponent(correction.corrected_pack_id)}/download">Tải Pack đã sửa</a><a class="button" href="/research-modes">Mở workspace revision đã sửa</a><a class="button" href="/api/v2/research-modes/workspaces/${encodeURIComponent(correction.corrected_workspace_id)}/download">Tải ZIP workspace đã sửa</a>`);
      else if(!detail.pack)actions.push(`<button id="createPack" class="primary" type="button">Tạo Market Discovery Pack</button>`);
      else if(!detail.workspace_id)actions.push(`<button id="createWorkspace" class="primary" type="button">Tạo Market Discovery Workspace</button>`);
      else actions.push(`<a class="button" href="/research-modes">Mở Market Discovery workspace trong Research Modes</a><a class="button" href="/api/v2/research-modes/workspaces/${encodeURIComponent(detail.workspace_id)}/download">Tải ZIP workspace</a>`);
      byId("resultActions").innerHTML=actions.join("");
      byId("createPack")?.addEventListener("click",()=>mutate("pack",{}));
      byId("createWorkspace")?.addEventListener("click",()=>mutate("workspace",{}));
    }
    async function init(){
      if(path==="/public-data/market-discovery/new"){
        byId("draftPanel").hidden=false;
        byId("localReview").addEventListener("click",()=>{try{localReview()}catch(error){byId("localSummary").hidden=false;byId("localSummary").textContent=error.message}});
        byId("draftForm").addEventListener("submit",async event=>{event.preventDefault();try{const payload=localReview();const data=await api("/api/v2/public-data/market-discovery",{method:"POST",body:JSON.stringify(payload)});location.href=`/public-data/market-discovery/${encodeURIComponent(data.plan.plan_id)}`}catch(error){byId("localSummary").hidden=false;byId("localSummary").textContent=error.message}});
        return;
      }
      if(!match){await loadLanding();return}
      detail=await api(`/api/v2/public-data/market-discovery/${encodeURIComponent(match[1])}`);
      byId("flowPanel").hidden=false;renderSummary();
      if(path.endsWith("/candidates"))renderCandidates();
      if(path.endsWith("/results"))renderResults();
    }
    init().catch(error=>{byId("flowPanel").hidden=false;message(error.message,true)});
  </script>
</body>
</html>
"""
