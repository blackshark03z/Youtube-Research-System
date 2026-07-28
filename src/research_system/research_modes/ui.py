RESEARCH_MODES_PAGE = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Research Modes</title>
  <style>
    :root { color-scheme: light; font-family: Inter, ui-sans-serif, system-ui, sans-serif; background:#f5f7fa; color:#172033; }
    * { box-sizing:border-box; }
    body { margin:0; min-width:0; }
    a { color:#075bb5; }
    button, input, select { font:inherit; }
    button, .button { border:1px solid #0a67c7; background:#0a67c7; color:white; min-height:42px; padding:9px 14px; border-radius:6px; cursor:pointer; text-decoration:none; display:inline-flex; align-items:center; justify-content:center; }
    button.secondary, .button.secondary { background:white; color:#075bb5; }
    button:focus-visible, input:focus-visible, select:focus-visible { outline:3px solid #f4b400; outline-offset:2px; }
    header { background:white; border-bottom:1px solid #d8dee8; padding:14px clamp(16px,4vw,48px); display:flex; gap:20px; align-items:center; flex-wrap:wrap; }
    header strong { font-size:20px; }
    nav { display:flex; gap:8px; overflow-x:auto; max-width:100%; }
    nav a { white-space:nowrap; padding:8px 10px; }
    main { width:min(1440px,100%); margin:auto; padding:24px clamp(16px,4vw,48px) 56px; min-width:0; }
    h1 { font-size:clamp(26px,4vw,40px); margin:0 0 8px; letter-spacing:0; }
    h2 { font-size:20px; margin:0 0 14px; }
    h3 { font-size:16px; margin:0 0 8px; }
    p { line-height:1.55; }
    .muted { color:#5f6b7c; }
    .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr)); gap:16px; align-items:start; }
    .panel { background:white; border:1px solid #d8dee8; border-radius:8px; padding:18px; min-width:0; overflow-wrap:break-word; }
    .field { display:grid; gap:6px; margin-bottom:14px; min-width:0; }
    label { font-weight:650; }
    input, select { width:100%; min-width:0; padding:10px; border:1px solid #aeb8c7; border-radius:5px; background:white; }
    .actions { display:flex; gap:8px; flex-wrap:wrap; }
    .badges { display:flex; gap:7px; flex-wrap:wrap; margin:8px 0; }
    .badge { border:1px solid #aeb8c7; background:#eef2f7; padding:4px 8px; border-radius:999px; font-size:12px; font-weight:700; }
    .warning { border-left:4px solid #d59b00; padding-left:12px; }
    .status { min-height:24px; color:#28533f; }
    .error { color:#a11616; }
    .workspace, .analysis-item { border-top:1px solid #e3e7ed; padding:14px 0; min-width:0; }
    .machine { font-family:ui-monospace,SFMono-Regular,Consolas,monospace; overflow-wrap:anywhere; }
    .analysis-item select { max-width:360px; }
    .section-label { text-transform:capitalize; color:#4c586a; font-size:13px; font-weight:700; }
    @media(max-width:720px) {
      header { align-items:flex-start; }
      nav { width:100%; }
      main { padding-top:18px; }
      .panel { padding:14px; }
      .actions > * { width:100%; }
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
  </nav>
</header>
<main>
  <h1>Research Modes</h1>
  <p class="muted">Prepare a portable workspace for manual external analysis, then import the response as unverified material for owner review.</p>
  <div class="grid">
    <section class="panel" aria-labelledby="createHeading">
      <h2 id="createHeading">Create workspace</h2>
      <form id="workspaceForm">
        <div class="field"><label for="mode">Mode</label><select id="mode" required><option value="">Choose a mode</option><option value="CHANNEL_CONTINUATION">Channel Continuation Research</option><option value="MARKET_DISCOVERY">Market and Trend Discovery</option></select></div>
        <div class="field"><label for="title">Owner-readable title</label><input id="title" maxlength="160" required></div>
        <div class="field" id="channelFields"><label for="channelLabel">Owned channel</label><input id="channelLabel" value="Mist of Ages"><label for="channelId">Channel ID</label><input id="channelId" value="UCYVuamt3HabLFAicDxcsMdg"></div>
        <div class="field"><label for="datasets">Source datasets</label><select id="datasets" multiple size="3" required></select></div>
        <div class="field"><label for="publicSources">Public source labels</label><input id="publicSources" value="Kokishin, Deep Epoch, Venn Stories, 경제초고수"></div>
        <div class="warning"><p><strong>No analysis is performed here.</strong> External output remains EXTERNAL_ANALYSIS, UNVERIFIED, and PENDING.</p></div>
        <div class="field"><label for="workspaceConfirmation">Confirmation</label><input id="workspaceConfirmation" placeholder="CONFIRM_RESEARCH_MODE_WORKSPACE"></div>
        <button type="submit">Generate workspace pack</button>
      </form>
      <p id="workspaceStatus" class="status" role="status"></p>
    </section>
    <section class="panel" aria-labelledby="sourceHeading">
      <h2 id="sourceHeading">Accepted source</h2>
      <div id="sourceSummary"><p>Loading accepted Studio export...</p></div>
      <div class="badges"><span class="badge">OWNED ≠ PUBLIC</span><span class="badge">NO EMBEDDED AI</span><span class="badge">NO AUTO-APPROVAL</span></div>
      <p class="muted">Missing and hidden values are not zero. Public-view threshold is an inclusion filter only.</p>
    </section>
  </div>
  <section class="panel" style="margin-top:16px" aria-labelledby="historyHeading">
    <h2 id="historyHeading">Workspace history</h2>
    <div id="workspaceList"><p>No workspaces yet.</p></div>
  </section>
</main>
<script>
const $=id=>document.getElementById(id);
const esc=value=>String(value??"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
async function api(path,options={}){const response=await fetch("/api/v2/research-modes/"+path,{headers:{"Content-Type":"application/json"},...options});const data=await response.json();if(!response.ok)throw new Error(data.error?.message||"Request failed.");return data;}
function message(id,text,error=false){$(id).textContent=text;$(id).classList.toggle("error",error);}
function modeChanged(){const channel=$("mode").value==="CHANNEL_CONTINUATION";$("channelFields").hidden=!channel;}
async function loadSources(){const data=await api("sources");const source=data.combined_exports[0];$("sourceSummary").innerHTML=`<p><strong>${esc(source.export_id)}</strong></p><p>Status: ${esc(source.status)}</p><p>Pack checksum: <span class="machine">${esc(source.zip_sha256)}</span></p>`;$("datasets").innerHTML=source.selected_datasets.map(item=>`<option value="${esc(item.dataset_id)}" selected>${esc(item.domain)} · ${esc(item.dataset_id)}</option>`).join("");}
function dispositionOptions(value){return ["","KEEP_FOR_REVIEW","REJECT","NEEDS_SOURCE_VERIFICATION","READY_FOR_MANUAL_RESEARCH_INTAKE"].map(item=>`<option value="${item}" ${item===value?"selected":""}>${item||"Choose disposition"}</option>`).join("");}
function renderImport(workspaceId,analysis){return `<div class="workspace"><div class="badges"><span class="badge">${esc(analysis.artifact_class)}</span><span class="badge">${esc(analysis.verification)}</span><span class="badge">${esc(analysis.approval)}</span></div><p><strong>${esc(analysis.original_filename)}</strong><br><span class="machine">${esc(analysis.content_sha256)}</span></p>${analysis.items.map(item=>`<div class="analysis-item"><span class="section-label">${esc(item.section.replaceAll("_"," "))}</span><p>${esc(item.content)}</p><select aria-label="Review disposition" data-review="${esc(workspaceId)}|${esc(analysis.analysis_id)}|${esc(item.item_id)}">${dispositionOptions(item.disposition)}</select></div>`).join("")}<div class="field"><label>Draft intake confirmation</label><input data-intake-confirm="${esc(analysis.analysis_id)}" placeholder="CONFIRM_DRAFT_RESEARCH_INTAKE"></div><button class="secondary" data-intake="${esc(workspaceId)}|${esc(analysis.analysis_id)}">Prepare unverified draft intake</button></div>`;}
function renderWorkspace(item){return `<article class="workspace"><h3>${esc(item.title)}</h3><div class="badges"><span class="badge">${esc(item.mode)}</span><span class="badge">${esc(item.workspace_status)}</span><span class="badge">${esc(item.owner_review_status)}</span></div><p class="machine">${esc(item.workspace_id)}</p><p>Datasets: ${esc(item.selected_dataset_ids.join(", "))}</p><div class="actions"><a class="button" href="/api/v2/research-modes/workspaces/${encodeURIComponent(item.workspace_id)}/download">Download ZIP</a><button class="secondary" data-sent="${esc(item.workspace_id)}">Register sent externally</button></div><div class="field"><label>Import external response</label><input type="file" accept=".md,.txt,.json" data-file="${esc(item.workspace_id)}"><label>Optional model/session label</label><input data-label="${esc(item.workspace_id)}"><button type="button" data-import="${esc(item.workspace_id)}">Import as unverified</button></div>${(item.imports||[]).map(x=>renderImport(item.workspace_id,x)).join("")}</article>`;}
async function loadWorkspaces(){const list=await api("workspaces");const details=await Promise.all((list.workspaces||[]).map(x=>api("workspaces/"+encodeURIComponent(x.workspace_id))));$("workspaceList").innerHTML=details.map(renderWorkspace).join("")||"<p>No workspaces yet.</p>";}
$("mode").addEventListener("change",modeChanged);
$("workspaceForm").addEventListener("submit",async event=>{event.preventDefault();const mode=$("mode").value;const body={mode,title:$("title").value,selected_dataset_ids:[...$("datasets").selectedOptions].map(x=>x.value),selected_public_sources:$("publicSources").value.split(",").map(x=>x.trim()).filter(Boolean),target_owned_channel:mode==="CHANNEL_CONTINUATION"?{label:$("channelLabel").value,channel_id:$("channelId").value}:null,confirmation:$("workspaceConfirmation").value};try{const data=await api("workspaces",{method:"POST",body:JSON.stringify(body)});message("workspaceStatus",data.created?"Workspace pack created.":"Existing identical workspace returned.");$("workspaceConfirmation").value="";await loadWorkspaces();}catch(error){message("workspaceStatus",error.message,true);}});
$("workspaceList").addEventListener("click",async event=>{const sent=event.target.closest("[data-sent]");const importer=event.target.closest("[data-import]");const intake=event.target.closest("[data-intake]");try{if(sent)await api(`workspaces/${encodeURIComponent(sent.dataset.sent)}/sent`,{method:"POST",body:"{}"});if(importer){const id=importer.dataset.import;const file=document.querySelector(`[data-file="${CSS.escape(id)}"]`).files[0];if(!file)throw new Error("Choose a Markdown, text, or JSON response file.");const bytes=new Uint8Array(await file.arrayBuffer());let binary="";bytes.forEach(value=>binary+=String.fromCharCode(value));await api(`workspaces/${encodeURIComponent(id)}/imports`,{method:"POST",body:JSON.stringify({filename:file.name,content_base64:btoa(binary),model_session_label:document.querySelector(`[data-label="${CSS.escape(id)}"]`).value})});}if(intake){const [workspaceId,analysisId]=intake.dataset.intake.split("|");const confirmation=document.querySelector(`[data-intake-confirm="${CSS.escape(analysisId)}"]`).value;await api(`workspaces/${encodeURIComponent(workspaceId)}/imports/${encodeURIComponent(analysisId)}/draft-intake`,{method:"POST",body:JSON.stringify({confirmation})});}await loadWorkspaces();}catch(error){message("workspaceStatus",error.message,true);}});
$("workspaceList").addEventListener("change",async event=>{const select=event.target.closest("[data-review]");if(!select||!select.value)return;const [workspaceId,analysisId,itemId]=select.dataset.review.split("|");try{await api(`workspaces/${encodeURIComponent(workspaceId)}/imports/${encodeURIComponent(analysisId)}/items/${encodeURIComponent(itemId)}/review`,{method:"POST",body:JSON.stringify({disposition:select.value})});await loadWorkspaces();}catch(error){message("workspaceStatus",error.message,true);}});
modeChanged();Promise.all([loadSources(),loadWorkspaces()]).catch(error=>message("workspaceStatus",error.message,true));
</script>
</body>
</html>
"""
