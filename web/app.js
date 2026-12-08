const $ = s => document.querySelector(s);
const publishedSite = Boolean(window.PublishedVoice?.enabled);
const escapeHtml = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let state, selectedProfile=sessionStorage.getItem('voice-profile')||'hero';
let selectedModel=sessionStorage.getItem('voice-model')||JSON.parse(sessionStorage.getItem('voice-models')||'[]')[0]||'voxcpm';
let latestJobId=sessionStorage.getItem('voice-latest-job')||JSON.parse(sessionStorage.getItem('voice-batch')||'[]').at(-1)||'';
let compareIds=new Set(JSON.parse(sessionStorage.getItem('voice-compare')||'[]'));
let dirty=false,pollBusy=false,submitting=false,auditSubmitting=false,serverConnected=false,draftEngineSettings={},draftPronunciation={},draftSpeeds={},renderedEngine=null;
let resultSignature='',librarySignature='',compareSignature='',toastTimer,qualityReport={models:[]};
const archiveSize=()=>innerWidth>=1100&&innerHeight>=650&&innerHeight<721?2:4;
let archivePage=1,archiveBusy=false,archiveRequest='',detailJobId='',detailVersion='';
const archivedJobs=new Map();
let draftWeightVariants={},draftSynthesisModes={};
function lookupJob(id){return state?.jobs.find(j=>j.id===id)||archivedJobs.get(id);}
function weightLabel(j){
  const mode=j.settings?.synthesis_mode||j.profile?.synthesis_mode;
  if(mode==='original')return 'ดั้งเดิม';
  if(mode==='zero-shot')return j.profile?.voice_conversion?'Zero-shot · OpenVoice':'Zero-shot';
  if(mode==='lora')return 'LoRA ล่าสุด';
  const v=j.settings?.weight_variant||j.profile?.weight_variant;
  return v==='finetuned-20261201'?'LoRA (1 ธ.ค. 2569)':v==='voxcpm-20261130'?'LoRA (30 พ.ย. 2569)':'น้ำหนักเดิม';
}
function profileSynthesisMode(p,model){
  if(p.synthesis_modes?.[model])return p.synthesis_modes[model];
  if((p.weight_variants?.[model]||'base')!=='base'||(model==='voxcpm'&&p.voxcpm_adapter&&p.voxcpm_adapter!=='base'))return 'lora';
  return ['wayu','pythai'].includes(model)||(model==='voxcpm'&&!p.reference)?'original':'zero-shot';
}
const labels = {studio:'สตูดิโอเสียง',library:'คลังเสียง',exports:'เสียง Output',models:'โมเดลในเครื่อง'};
const profileDesigns = {
  hero:{index:0,age:'วัยหนุ่ม',voice:'m_young_clear'}, heroine:{index:1,age:'วัยสาว',voice:'f_young_clear'},
  boy:{index:2,age:'วัยเด็ก',voice:'m_teen_bright'}, girl:{index:3,age:'วัยเด็ก',voice:'f_teen_bright'},
  man:{index:4,age:'วัยกลางคน',voice:'m_mid_warm'}, woman:{index:5,age:'วัยกลางคน',voice:'f_mid_warm'},
  grandpa:{index:6,age:'วัยสูงอายุ',voice:'m_elderly_deep'}, grandma:{index:7,age:'วัยสูงอายุ',voice:'f_elderly_soft'}
};
const voiceNames = {
  f_teen_bright:'หญิงวัยรุ่น · สดใส',f_young_bright:'หญิงสาว · สดใส',f_young_clear:'หญิงสาว · ชัดใส',
  f_young_warm:'หญิงสาว · อบอุ่น',f_mid_clear:'หญิงวัยกลางคน · ชัดเจน',f_mid_warm:'หญิงวัยกลางคน · อบอุ่น',
  f_elderly_soft:'หญิงสูงวัย · นุ่มนวล',f_elderly_low:'หญิงสูงวัย · เสียงต่ำ',m_teen_bright:'ชายวัยรุ่น · สดใส',
  m_young_clear:'ชายหนุ่ม · ชัดเจน',m_mid_warm:'ชายวัยกลางคน · อบอุ่น',m_elderly_deep:'ชายสูงวัย · ทุ้มลึก'
};
function portraitStyle(p){const i=profileDesigns[p.id]?.index||0;return `--portrait-x:${i%4*100/3}%;--portrait-y:${i<4?13.8:80}%`;}
const statusText = {queued:'รอคิว',running:'กำลังสร้างเสียง',completed:'สร้างสำเร็จ',failed:'เกิดข้อผิดพลาด'};
const tunableModels=['f5','thonburian','voxcpm'];
const voiceControls=['pitch','brightness','warmth','speed','gain'];
const effectNames={dry:'เสียงต้นฉบับ',narration:'บรรยาย · ปรับระดับความดัง',radio:'วิทยุ',tunnel:'อุโมงค์',hall:'ห้องโถง'};
const effectDesigns={
  dry:{name:'ต้นฉบับ',hint:'ไม่เติมเอฟเฟกต์',path:'M3 12h3m2-5v10m4-14v18m4-14v10m3-5h2'},
  narration:{name:'บรรยาย',hint:'ระดับเสียงสม่ำเสมอ',path:'M12 5v15m0-14C8 3 5 3 2 4v14c4-1 7 0 10 2 3-2 6-3 10-2V4c-3-1-6-1-10 2M5 8l4 1m-4 3 4 1m6-4 4-1m-4 5 4-1'},
  radio:{name:'วิทยุ',hint:'Radio · เสียงย่านแคบ',path:'M4 7l13-5M3 8h18v13H3zM7 12a3 3 0 1 0 0 6 3 3 0 0 0 0-6m7 0h4m-4 4h4'},
  tunnel:{name:'อุโมงค์',hint:'Tunnel · ก้องสะท้อน',path:'M3 21V11a9 9 0 0 1 18 0v10M7 21V11a5 5 0 0 1 10 0v10M10 21v-9a2 2 0 0 1 4 0v9M2 21h20'},
  hall:{name:'ห้องโถง',hint:'Hall · ก้องกว้าง',path:'M2 8l10-6 10 6H2zm2 3v8m5-8v8m6-8v8m5-8v8M2 22h20M3 19h18'}
};
function effectPickerMarkup(value){
  return Object.entries(effectDesigns).map(([key,d])=>`<button type="button" class="effect-tile" role="radio" aria-checked="${key===value}" tabindex="${key===value?0:-1}" data-effect-value="${key}" title="${escapeHtml(effectNames[key])}"><svg class="effect-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d.path}"/></svg><span><strong>${d.name}</strong><small>${d.hint}</small></span></button>`).join('');
}
function syncEffectPicker(container,value){
  container.querySelectorAll('[data-effect-value]').forEach(button=>{
    const chosen=button.dataset.effectValue===value;
    button.setAttribute('aria-checked',chosen);button.tabIndex=chosen?0:-1;
  });
}
function bindEffectPicker(container,select,onChange){
  const buttons=[...container.querySelectorAll('[data-effect-value]')];
  const choose=button=>{
    select.value=button.dataset.effectValue;syncEffectPicker(container,select.value);
    select.dispatchEvent(new Event('input',{bubbles:true}));if(onChange)onChange();
  };
  buttons.forEach(button=>button.onclick=()=>choose(button));
  container.onkeydown=event=>{
    const current=buttons.indexOf(event.target.closest('[data-effect-value]'));
    if(current<0)return;
    let next;
    if(['ArrowRight','ArrowDown'].includes(event.key))next=(current+1)%buttons.length;
    else if(['ArrowLeft','ArrowUp'].includes(event.key))next=(current-1+buttons.length)%buttons.length;
    else if(event.key==='Home')next=0;else if(event.key==='End')next=buttons.length-1;else return;
    event.preventDefault();choose(buttons[next]);buttons[next].focus();
  };
  syncEffectPicker(container,select.value);
}

function toast(text, error=false) {
  $('#toast').textContent=text; $('#toast').style.background=error?'#e5b3a1':'#d7ef9d';
  $('#toast').classList.add('show'); clearTimeout(toastTimer); toastTimer=setTimeout(()=>$('#toast').classList.remove('show'),5000);
}
async function api(path, options={}) {
  if(publishedSite)return window.PublishedVoice.api(path,options);
  let response;
  try{response=await fetch(path,options);}catch(e){
    setConnection(false);
    throw new Error('เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ กรุณาเปิด start.bat แล้วใช้งานผ่าน http://127.0.0.1:7860 โดยเปิดหน้าต่างเซิร์ฟเวอร์ค้างไว้');
  }
  if (!response.ok) {
    const data = await response.json().catch(()=>({detail:'เชื่อมต่อเซิร์ฟเวอร์ไม่สำเร็จ'}));
    throw new Error(Array.isArray(data.detail)?data.detail.map(d=>`${d.loc.at(-1)}: ${d.msg}`).join('\n'):data.detail || 'เกิดข้อผิดพลาด');
  }
  return response.json();
}
function setConnection(connected){
  const wasConnected=serverConnected;serverConnected=connected;
  $('#connection').textContent=connected?'เชื่อมต่อเซิร์ฟเวอร์แล้ว':'ยังไม่ได้เชื่อมต่อเซิร์ฟเวอร์';
  $('#connection').parentElement.classList.toggle('offline',!connected);
  if(state){
    updateSelection();
    if(connected&&!wasConnected){
      const player=$('#reference-listen');
      if(player.error&&player.getAttribute('src'))player.load();
    }
  }
}
function currentProfile(){return state.profiles.find(p=>p.id===selectedProfile);}
function selectTuningTab(id){
  if(!['voice','effects','model'].includes(id))id='voice';
  document.querySelectorAll('[data-tuning-tab]').forEach(button=>{
    const selected=button.dataset.tuningTab===id;
    button.setAttribute('aria-selected',selected);button.tabIndex=selected?0:-1;
    $('#pane-'+button.dataset.tuningTab).hidden=!selected;
  });
  sessionStorage.setItem('voice-tuning-tab',id);
}
function updateAdapterNote(){
  const choice=state.synthesis_catalog?.[selectedModel]?.find(a=>a.id===$('#weight-variant').value);
  $('#adapter-note').hidden=!choice;
  $('#adapter-note').textContent=choice?.note||'';
  updateCapabilityNote();
}
function modelName(id){return state.models.find(m=>m.id===id)?.name || id;}
function markDirty(){dirty=true;$('#save-status').textContent='ยังไม่บันทึก';}
function updateSliders(){
  syncEffectPicker($('#effect-options'),$('#effect').value);
  for(const id of ['pitch','brightness','warmth','gain']){
    const value=Number($('#'+id).value);
    $('#'+id+'-out').textContent=(value>0?'+':'')+value+(id==='pitch'?' st':' dB');
  }
  $('#speed-out').textContent=Number($('#speed').value).toFixed(2)+'×';
  $('#effect-strength-out').textContent=Math.round(Number($('#effect_strength').value)*100)+'%';
  const dry=$('#effect').value==='dry';
  $('#effect_strength').disabled=dry;
  $('#effect-note').textContent=dry?'เสียงต้นฉบับไม่ใช้เอฟเฟกต์':'ปรับบรรยากาศหลังสร้างเสียง';
}
function engineValues(p,model){
  const defaults=state.model_defaults?.[model]||{cfg:2,steps:model==='voxcpm'?16:48};
  const legacy=p.quality_mode==='custom'?{cfg:p.cfg,steps:p.steps}:{};
  return {...defaults,...legacy,...p.model_settings?.[model]};
}
function stashEngineDraft(){
  if(renderedEngine){draftPronunciation[renderedEngine]=$('#pronunciation').value;draftSpeeds[renderedEngine]=Number($('#speed').value);draftSynthesisModes[renderedEngine]=$('#weight-variant').value||'original';}
  for(const model of tunableModels){
    const cfg=$('#cfg-'+model),steps=$('#steps-'+model);
    if(!cfg||!steps)continue;
    if(!cfg.reportValidity()||!steps.reportValidity())return false;
    draftEngineSettings[model]={cfg:Number(cfg.value),steps:Number(steps.value)};
  }
  return true;
}
function renderEngineControls(){
  renderedEngine=selectedModel;
  $('#speed').value=draftSpeeds[selectedModel]??currentProfile().speed;
  $('#pronunciation').value=draftPronunciation[selectedModel]||'';
  $('#pronunciation-model').textContent='คำอ่านเฉพาะ '+modelName(selectedModel)+' · คำเดิม=คำอ่าน';
  $('#weight-model-label').textContent='โหมดสร้างเสียง · '+modelName(selectedModel);
  $('#weight-variant').innerHTML=(state.synthesis_catalog?.[selectedModel]||[]).map(a=>`<option value="${escapeHtml(a.id)}" ${a.ready?'':'disabled'}>${escapeHtml(a.name)}${a.ready?'':' · ยังไม่พร้อม'}</option>`).join('');
  $('#weight-variant').value=draftSynthesisModes[selectedModel]||profileSynthesisMode(currentProfile(),selectedModel);updateAdapterNote();
  const supported=tunableModels.includes(selectedModel);
  $('#engine-header').hidden=!supported;
  $('#engine-controls').hidden=!supported;
  $('#engine-note').textContent=supported?'บันทึก CFG / Steps แยกสำหรับตัวละครและโมเดลนี้':`${modelName(selectedModel)} รุ่นที่ติดตั้งไม่มี CFG / Steps ใช้ Pitch ความใส เนื้อเสียง ความเร็ว ความดัง และเอฟเฟกต์ด้านบนได้`;
  if(!supported){$('#engine-controls').innerHTML='';return;}
  const model=selectedModel,values=draftEngineSettings[model];
  $('#engine-controls').innerHTML=`<div class="engine-control engine-active"><div class="engine-control-name"><strong>${escapeHtml(modelName(model))}</strong><span class="engine-selection">โมเดลที่เลือก</span></div><label class="field"><span class="sr-only">CFG</span><input required id="cfg-${model}" aria-label="CFG ${escapeHtml(modelName(model))}" type="number" min="0.5" max="5" step="0.1" value="${values.cfg}"></label><label class="field"><span class="sr-only">Steps</span><input required id="steps-${model}" aria-label="Steps ${escapeHtml(modelName(model))}" type="number" min="4" max="64" step="1" value="${values.steps}"></label></div>`;
  $('#engine-controls').querySelectorAll('input').forEach(input=>input.addEventListener('input',markDirty));
}
function renderProfiles(){
  $('#profiles').innerHTML=state.profiles.map(p=>`<button class="profile ${p.id===selectedProfile?'selected':''}" data-profile="${p.id}" aria-pressed="${p.id===selectedProfile}"><span class="avatar" style="${portraitStyle(p)}" role="img" aria-label="หน้าการ์ตูน${escapeHtml(p.name)}"></span><strong>${escapeHtml(p.name)}</strong><span class="age-label">${profileDesigns[p.id]?.age||''}</span><small>${escapeHtml(p.subtitle)}</small></button>`).join('');
  document.querySelectorAll('[data-profile]').forEach(b=>b.onclick=async()=>{
    try{if(dirty)await saveProfile(false);selectedProfile=b.dataset.profile;sessionStorage.setItem('voice-profile',selectedProfile);renderProfiles();fillProfile();}catch(e){toast(e.message,true);}
  });
}
function fillProfile(){
  const p=currentProfile();
  $('#tuning-name').textContent=p.name;
  $('#tuning-avatar').style.cssText=portraitStyle(p);
  $('#reference-filename').textContent=p.reference_metadata?.source_label||p.reference_metadata?.source_filename||p.reference_source||'ยังไม่มีไฟล์เสียงต้นแบบ';
  $('#reference-filename').title=p.reference_metadata?.source_filename||p.reference_source||'';
  const player=$('#reference-listen');player.hidden=!p.reference;
  $('#reference-status').textContent=p.reference?'กำลังโหลดเสียงต้นแบบ…':'ยังไม่มีไฟล์เสียงต้นแบบ';
  $('#retry-reference').hidden=true;
  if(p.reference)player.src='/references/'+encodeURIComponent(p.reference);else player.removeAttribute('src');
  $('#effect').value=p.effect??state.speech_defaults?.effect??'dry';
  $('#effect_strength').value=p.effect_strength??.5;
  $('#delivery').value=p.delivery||'neutral';
  draftWeightVariants={...p.weight_variants};
  draftSynthesisModes=Object.fromEntries(state.models.map(m=>[m.id,profileSynthesisMode(p,m.id)]));
  if(!draftWeightVariants.voxcpm&&p.voxcpm_adapter&&p.voxcpm_adapter!=='base')draftWeightVariants.voxcpm='voxcpm-20261130';
  draftPronunciation={...p.model_pronunciation};
  draftSpeeds=Object.fromEntries(state.models.map(m=>[m.id,p.model_speeds?.[m.id]??p.speed]));
  draftEngineSettings=Object.fromEntries(tunableModels.map(m=>[m,engineValues(p,m)]));
  for(const id of voiceControls)$('#'+id).value=p[id]??(id==='speed'?1:0);
  renderEngineControls();
  dirty=false;$('#save-status').textContent='บันทึกแล้ว';updateSliders();updateModelTuning();
}
async function saveProfile(showToast=true){
  if(!stashEngineDraft())throw new Error('กรอก CFG และ Steps ให้อยู่ในช่วงที่รองรับ');
  const body={...state.speech_defaults,...currentProfile(),name:currentProfile().name,
    quality_mode:'studio',effect:$('#effect').value,effect_strength:Number($('#effect_strength').value),model_settings:{...draftEngineSettings},
    delivery:$('#delivery').value,synthesis_modes:{...draftSynthesisModes},weight_variants:Object.fromEntries(state.models.map(m=>[m.id,draftSynthesisModes[m.id]==='lora'?'finetuned-20261201':'base'])),voxcpm_adapter:'base',model_speeds:{...draftSpeeds},model_pronunciation:Object.fromEntries(Object.entries(draftPronunciation).filter(([,value])=>value.trim()))};
  for(const id of voiceControls)if(id!=='speed')body[id]=Number($('#'+id).value);
  $('#save-profile').disabled=true;
  try{
    const p=await api('/api/profiles/'+selectedProfile,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    state.profiles[state.profiles.findIndex(v=>v.id===selectedProfile)]=p;dirty=false;
    $('#save-status').textContent='บันทึกแล้ว';$('#tuning-name').textContent=p.name;renderProfiles();
    if(typeof refreshCloneLibrary==='function')refreshCloneLibrary();
    if(showToast)toast('บันทึกค่าของ '+p.name+' แล้ว');
  }finally{$('#save-profile').disabled=false;}
}
function comparisonMarkup(id){
  const row=qualityReport.models?.find(m=>m.model===id);
  if(!row)return '';
  const tempo=id==='voxcpm'&&qualityReport.tempo_comparison?`<details class="tempo-comparison"><summary>เทียบอาการพร่าจากการปรับความเร็ว</summary><p>ทั้งสามไฟล์มาจากเสียงโมเดลไฟล์เดียวกัน · วิธีเดิมและใหม่ช้า 0.74× เท่ากัน ลองฟังว่าส่วนใดเป็นเสียงก้องจากต้นแบบหรือจากการปรับ</p>${qualityReport.tempo_comparison.clips.map(clip=>`<label>${escapeHtml(clip.label)}<audio controls preload="none" src="${escapeHtml(clip.audio)}"></audio></label>`).join('')}</details>`:'';
  return `<div class="quality-comparison"><div class="quality-audio-pair"><label>ไฟล์เดิมของคุณ<audio controls preload="metadata" src="${row.before.audio}"></audio></label><label>${row.changed?'ตัวอย่างปรับใหม่':'ค่าที่คงไว้'}<audio controls preload="metadata" src="${row.after.audio}"></audio></label></div><p class="quality-explanation">${escapeHtml(row.note)}</p><details><summary>ดูผลเทียบคำอ่านอัตโนมัติ</summary><p class="quality-explanation">บทเดียวกัน: ${escapeHtml(row.expected)}<br>ค่าความคลาดเคลื่อน ASR เดิม ${(row.before.cer*100).toFixed(1)}% → ใหม่ ${(row.after.cer*100).toFixed(1)}%<br>ASR อาจสะกดคำพ้องเสียงผิด ตัวเลขนี้ไม่ได้วัดความไพเราะหรือรับรองว่าพากย์ถูกทั้งหมด</p><p class="quality-explanation">ถอดเสียงเดิม: ${escapeHtml(row.before.predicted)}<br>ถอดเสียงใหม่: ${escapeHtml(row.after.predicted)}</p></details>${tempo}</div>`;
}
function renderModels(){
  const symbols={wayu:'W',f5:'F',thonburian:'T',pythai:'P',voxcpm:'V'};
  if(!state.models.some(m=>m.id===selectedModel&&m.downloaded))selectedModel=state.models.find(m=>m.downloaded)?.id||'';
  $('#model-options').innerHTML=state.models.map(m=>`<label class="model-row ${m.id===selectedModel?'model-selected':''}"><input type="radio" name="voice-model" value="${m.id}" ${m.id===selectedModel?'checked':''} ${!m.downloaded?'disabled':''}><span class="model-symbol">${symbols[m.id]}</span><span><span class="name">${escapeHtml(m.name)}</span><small>${escapeHtml(m.kind)}${['wayu','pythai'].includes(m.id)?' · OpenVoice cloning':' · รับเสียงอ้างอิง'}</small></span><span class="badge ${m.downloaded?'':'warn'}">${publishedSite?'เสียงตัวอย่าง':m.downloaded?'พร้อมใช้งาน':'ยังไม่ดาวน์โหลด'}</span></label>`).join('');
  document.querySelectorAll('#model-options input').forEach(input=>input.onchange=()=>{
    if(!stashEngineDraft()){renderModels();return;}
    selectedModel=input.value;sessionStorage.setItem('voice-model',selectedModel);renderModels();
  });
  $('#model-catalog').innerHTML=state.models.map(m=>`<article class="catalog-card"><div class="catalog-title"><h2>${escapeHtml(m.name)}</h2><span class="badge">${publishedSite?'เสียงตัวอย่าง':m.downloaded?'พร้อมใช้งาน':'ยังไม่ดาวน์โหลด'}</span></div><p class="catalog-kind">${escapeHtml(m.kind)}</p><p class="catalog-note">${escapeHtml(m.note)}</p><p class="license">${escapeHtml(m.license)}</p><div class="catalog-actions"><button type="button" class="secondary" data-model-detail="${m.id}">รายละเอียด / ผลทดสอบ</button><a href="${escapeHtml(m.url)}" target="_blank" rel="noreferrer">ต้นทาง</a></div></article>`).join('');
  document.querySelectorAll('[data-model-detail]').forEach(button=>button.onclick=()=>{
    const model=state.models.find(m=>m.id===button.dataset.modelDetail);
    const trained=state.weight_catalog?.[model.id]?.some(v=>v.id==='finetuned-20261201');
    $('#model-dialog-body').innerHTML=`<h2>${escapeHtml(model.name)}</h2><p>${escapeHtml(model.note)}</p><p>${escapeHtml(model.license)}</p>${trained?'<p>มีน้ำหนักฝึกเพิ่ม 8 ตัวละครแบบทดลอง เลือกได้ในแท็บโมเดลของสตูดิโอ <a href="/finetuning.html" target="_blank">ดูขั้นตอนและผลฝึกจริง</a></p>':''}${comparisonMarkup(model.id)}`;
    $('#model-dialog').showModal();
  });
  $('#quality-report-note').innerHTML=qualityReport.subject?`${escapeHtml(qualityReport.subject)}<br><button class="text-button" id="jump-quality">ฟังไฟล์เดิม / ชุดปรับใหม่</button>`:'';
  $('#quality-report-note').hidden=!qualityReport.subject;
  if($('#jump-quality'))$('#jump-quality').onclick=()=>$('#model-catalog').scrollIntoView({behavior:'smooth',block:'start'});
  updateSelection();
}
function activeGeneration(){return state?.jobs.some(j=>['queued','running'].includes(j.status));}
function activeWordAudit(){return state?.jobs.some(j=>['queued','running'].includes(j.word_audit?.status));}
function updateSelection(){
  sessionStorage.setItem('voice-model',selectedModel);
  const busy=activeGeneration();
  $('#selection-summary').textContent=selectedModel?modelName(selectedModel):'ยังไม่มีโมเดลพร้อมใช้งาน';
  $('#generate').disabled=!serverConnected||!selectedModel||submitting||busy||auditSubmitting||activeWordAudit();
  $('#generate-label').textContent=!serverConnected?(publishedSite?'สร้างเสียง':'เปิดเซิร์ฟเวอร์ก่อน'):submitting?'กำลังส่งงาน…':busy?'กำลังสร้างเสียง…':activeWordAudit()?'กำลังตรวจคำ…':'สร้างเสียง';
  $('#generation-hint').textContent=!serverConnected?(publishedSite?'ฟังเสียงที่บันทึกไว้ได้ในคลังเสียงและเสียง Output':'เปิด start.bat แล้วเปิดหน้าต่างนั้นค้างไว้'):busy||activeWordAudit()?'รอการสร้างเสียงหรือตรวจคำปัจจุบันเสร็จก่อน':'สร้างครั้งละหนึ่งไฟล์ แล้วฟังเทียบในคลังเสียง';
  updateModelTuning();
}
function updateModelTuning(){
  if(renderedEngine!==selectedModel){renderEngineControls();updateSliders();}
  $('#performance-controls').hidden=selectedModel!=='voxcpm';
  $('#fixed-model-note').hidden=['voxcpm','f5','thonburian'].includes(selectedModel);
  updateCapabilityNote();
}
function updateCapabilityNote(){
  const mode=$('#weight-variant').value||draftSynthesisModes[selectedModel];
  const fixed=['wayu','pythai'].includes(selectedModel),original=mode==='original';
  const choice=state.synthesis_catalog?.[selectedModel]?.find(a=>a.id===mode);
  $('#model-capability-note').textContent=original?'น้ำหนักเดิม · เลือกเสียงมาตรฐานตามตัวละคร':mode==='zero-shot'?(fixed?'Zero-shot ผ่าน OpenVoice V2':'Zero-shot จากเสียงต้นแบบ'):'LoRA ล่าสุด · 8 ตัวละคร';
  $('#fixed-model-note').textContent=choice?.note||'';
  $('#fixed-model-note').hidden=true; // The same explanation is shown beside the mode selector.
  const p=currentProfile(),stock=original?choice?.references?.[p.id]:null,demo=stock?.filename;
  const reference=original?demo:p.reference,player=$('#reference-listen');
  player.closest('.character-base').hidden=!reference;
  if(reference){
    const url='/references/'+encodeURIComponent(reference);player.hidden=false;
    if(player.getAttribute('src')!==url)player.src=url;
    $('#reference-filename').textContent=demo?stock.label:p.reference_metadata?.source_label||p.reference_metadata?.source_filename||p.reference_source||reference;
  }

  for(const id of [...voiceControls,'delivery','effect_strength','pronunciation'])$('#'+id).disabled=original;
  document.querySelectorAll('#effect-options button').forEach(b=>b.disabled=original);
  $('#edit-pronunciation').disabled=original;
  document.querySelectorAll('#engine-controls input').forEach(e=>e.disabled=original);
}
function emptyResults(library=false){return `<div class="empty"><div class="empty-icon">〰</div><h3>${library?'ยังไม่พบเสียงในคลัง':'ยังไม่มีเสียงที่สร้างในรอบนี้'}</h3><p>${library?'สร้างเสียงในสตูดิโอ หรือเปลี่ยนคำค้นหา':'เลือกตัวละครและหนึ่งโมเดล สร้างแล้วเก็บไว้ฟังเทียบในคลังเสียง'}</p></div>`;}
function resultCard(j,library=false,detail=false){
  const m=j.metrics, s=j.settings||{}, chars=j.char_count??Array.from(j.text).length;
  const seconds=m?.generation_seconds??(j.finished&&j.started?j.finished-j.started:m?.elapsed);
  const metricTime=seconds!=null?Number(seconds).toFixed(1):j.status==='running'?`<span class="sr-only">เวลาที่ผ่านไป</span><strong data-started="${j.started}">${Math.max(0,Date.now()/1000-j.started).toFixed(1)}</strong>`:'—';
  const timeValue=j.status==='running'&&!m?metricTime:`<strong>${metricTime}</strong>`;
  const metrics=`<div class="result-metrics"><div><span>${j.status==='running'?'กำลังสร้าง · ผ่านไป':'ใช้เวลาสร้าง'}</span>${timeValue}<small>วินาที</small></div><div><span>ความยาวบทพูด</span><strong>${chars.toLocaleString()}</strong><small>ตัวอักษร</small></div><div><span>ความยาวเสียง</span><strong>${m?m.duration.toFixed(1):'—'}</strong><small>วินาที</small></div></div>`;
  let content='';
  if(j.status==='completed')content=`<audio controls preload="metadata" src="${j.audio}"></audio>${metrics}<div class="result-stats"><span>${m.sample_rate/1000} kHz · ${escapeHtml(m.device.toUpperCase())}</span><span class="timing-note">${(m.timing_basis==='warm'||j.evaluation?.includes('shared model'))?'ประมวลผลหลังโหลดโมเดลไว้แล้ว':'เวลารวมโหลดโมเดล'} · ไม่รวมรอคิว</span><a href="${j.audio}" download="${j.profile.id}-${j.model}.${j.audio_format||'wav'}">ดาวน์โหลด ${(j.audio_format||'wav').toUpperCase()} ↓</a></div>`;
  else if(j.status==='failed')content=`${metrics}<p class="error">${escapeHtml(j.error)}</p><button class="text-button retry" data-id="${j.id}">สร้างใหม่ ↻</button>`;
  else content=`${metrics}<div class="pending-visual" aria-label="กำลังรอเสียง">${'<span></span>'.repeat(22)}</div><small class="hint">${j.status==='running'?'กำลังโหลดและประมวลผลบนเครื่องคุณ…':'รอโมเดลก่อนหน้าทำงานเสร็จ · ยังไม่เริ่มจับเวลาสร้าง'}</small>`;
  const chunks=j.metrics?.chunks||j.chunks;
  const scriptDetails=chunks?`<h4 class="setting-section">ข้อความที่ส่งโมเดล · ${chunks.length} ท่อน</h4><pre>${escapeHtml(chunks.map((t,i)=>`${i+1}. ${t}`).join('\n\n'))}</pre>`:'';
  const effects=j.status==='completed'&&!publishedSite?effectControls(j):'';
  const compare=library&&j.status==='completed'?`<button class="secondary compare-toggle" data-compare-id="${j.id}" aria-pressed="${compareIds.has(j.id)}">${compareIds.has(j.id)?'เลือกฟังเทียบแล้ว':'เลือกฟังเทียบ'}</button>`:'';
  if(library&&!detail){
    const score=j.word_audit?.status==='completed'?`<span class="archive-score">WER ${auditScore(j.word_audit.result.wer)}</span>`:'';
    return `<article class="result archive-card" data-card-id="${j.id}"><div class="result-top"><h3>${escapeHtml(modelName(j.model))} <small class="weight-tag">${weightLabel(j)}</small></h3><span class="badge ${j.status==='failed'?'warn':''}">${statusText[j.status]}</span></div><div class="character">${escapeHtml(j.profile.name)} <span>· ${new Date(j.created*1000).toLocaleString('th-TH',{dateStyle:'short',timeStyle:'short'})}</span></div><p class="quote">${escapeHtml(j.text)}</p>${j.status==='completed'?`<audio controls preload="metadata" src="${escapeHtml(j.audio)}"></audio><div class="archive-metrics"><span>สร้าง <b>${Number(seconds).toFixed(1)}</b> วินาที</span><span><b>${chars}</b> ตัวอักษร</span><span>เสียง <b>${m.duration.toFixed(1)}</b> วินาที</span>${score}</div>`:`<p class="archive-message">${escapeHtml(j.error||statusText[j.status])}</p>`}<div class="archive-actions">${compare}<button type="button" class="secondary job-details" data-detail-id="${j.id}">รายละเอียด</button>${j.status==='completed'?`<a href="${escapeHtml(j.audio)}" download="${j.profile.id}-${j.model}.${j.audio_format||'wav'}">${(j.audio_format||'wav').toUpperCase()}</a>`:''}</div></article>`;
  }
  if(!library){
    const brief=j.status==='completed'?`<audio controls preload="metadata" aria-label="เสียงที่สร้างล่าสุด" src="${escapeHtml(j.audio)}"></audio><div class="latest-stats"><span>สร้าง ${Number(seconds).toFixed(1)} วินาที</span><span>${chars} ตัวอักษร</span><span>เสียง ${m.duration.toFixed(1)} วินาที</span></div>`:j.status==='failed'?`<p class="error">${escapeHtml(j.error)}</p><button class="text-button retry" data-id="${j.id}">สร้างใหม่</button>`:`<p class="latest-progress">${statusText[j.status]}${j.started?` · <strong data-started="${j.started}">0</strong> วินาที`:''}</p>`;
    return `<article class="result latest-result" data-card-id="${j.id}"><div class="result-top"><h3>${escapeHtml(modelName(j.model))} <span>${escapeHtml(j.profile.name)} · ${weightLabel(j)}</span></h3><span class="badge ${j.status==='failed'?'warn':''}">${statusText[j.status]}</span></div>${brief}</article>`;
  }
  return `<article class="result" data-card-id="${j.id}"><div class="result-top"><h3>${escapeHtml(modelName(j.model))} <small class="weight-tag">${weightLabel(j)}</small></h3><span class="badge ${j.status==='failed'?'warn':''}">${statusText[j.status]}</span></div><div class="character">${escapeHtml(j.profile.name)} <span>· ${new Date(j.created*1000).toLocaleString('th-TH',{dateStyle:'short',timeStyle:'short'})}</span></div><p class="quote">“${escapeHtml(j.text)}”</p>${content}${compare}${j.status==='completed'?wordAuditMarkup(j):''}${effects}<details><summary>ค่าที่โมเดลนี้ใช้จริง</summary>${settingsMarkup(s)}${scriptDetails}<button class="text-button log-button" data-id="${j.id}">ดูบันทึกการรัน</button><pre class="job-log"></pre></details></article>`;
}
function auditScore(value){return Number.isFinite(value)?(value*100).toFixed(1)+'%':'—';}
function wordAuditMarkup(j){
  const audit=j.word_audit||{},r=audit.result,busy=['queued','running'].includes(audit.status);
  if(audit.status==='completed'&&r){
    const w=r.word;
    const differences=[];let block=null;
    for(const item of w.alignment){
      if(item.type==='equal'){block=null;continue;}
      if(!block){block={expected:'',heard:''};differences.push(block);}
      block.expected+=item.expected;block.heard+=item.heard;
    }
    const kindName=d=>d.expected&&d.heard?'ข้อความต่าง':d.expected?'ไม่พบใน ASR':'ASR พบเพิ่ม';
    return `<section class="word-audit" aria-label="ผลตรวจคำ WER"><div class="audit-scores"><strong>WER ${auditScore(r.wer)}</strong><span>CER ${auditScore(r.cer)}</span><span>ยิ่งต่ำยิ่งตรงบท</span></div><p class="audit-counts">ต่าง ${w.substitutions} · ไม่พบ ${w.deletions} · เพิ่ม ${w.insertions} / บทอ้างอิง ${w.reference_count} คำ</p><details><summary>ดูข้อความและจุดที่ต่างกัน (${differences.length})</summary><p><strong>บทที่ใช้ตรวจ</strong><br>${escapeHtml(r.expected)}</p><p><strong>ข้อความที่ ASR ได้ยิน</strong><br>${escapeHtml(r.transcript)||'ไม่พบข้อความพูด'}</p><div class="audit-differences">${differences.length?differences.map(d=>`<div class="audit-diff"><span>${kindName(d)}</span><del>${escapeHtml(d.expected)||'∅'}</del><span>→</span><ins>${escapeHtml(d.heard)||'∅'}</ins></div>`).join(''):'<p>ไม่พบความต่างหลังปรับรูปแบบข้อความ</p>'}</div><p class="hint">ตรวจไฟล์ที่บันทึกด้วย ${escapeHtml(r.asr_model||r.model||'Whisper local')} · ${escapeHtml((r.device||'local').toUpperCase())} · ${Number.isFinite(r.elapsed_seconds)?Number(r.elapsed_seconds).toFixed(1)+' วินาที':'—'}<br>ตัดคำ ${escapeHtml(r.tokenizer)} ${escapeHtml(r.tokenizer_version)} · แปลงตัวเลขและละเครื่องหมายวรรคตอน · เทียบกับบทที่ส่งโมเดล ไม่ส่งบทไปใบ้ให้ ASR</p></details><p class="audit-caveat">สะกดผิดตัวเดียวอาจทำให้ตัดคำต่างกันหลายคำ ดู CER ประกอบ · ASR อาจฟังชื่อเฉพาะ/คำพ้องเสียงผิด คะแนนนี้ไม่วัดความไพเราะหรือความเหมือนเสียงต้นแบบ</p></section>`;
  }
  return `<section class="word-audit" aria-label="ตรวจคำ WER"><button class="secondary audit-button" data-audit-id="${j.id}" ${busy?'disabled':''}>${busy?(audit.status==='running'?'กำลังถอดเสียงและตรวจคำ…':'รอคิวตรวจคำ…'):'ตรวจคำด้วย WER'}</button><p class="hint">ถอดเสียงด้วย Whisper local แล้วเทียบกับบทพูด · ใช้ได้กับทั้ง 5 โมเดล</p>${audit.status==='failed'?`<p class="error">${escapeHtml(audit.error)}</p>`:''}${!state.word_audit?.ready?'<p class="hint">ยังไม่มี Whisper local · ดูวิธีติดตั้งใน README</p>':''}</section>`;
}
function effectControls(j){
  const p=j.settings?.postprocess||{};
  return `<details class="effect-controls"><summary>ลองเอฟเฟกต์จากเสียงนี้ <span>ไม่ต้องรันโมเดลใหม่</span></summary><p class="hint">ไฟล์ที่บันทึก: ${escapeHtml(effectNames[p.effect]||effectNames.dry)} · เอฟเฟกต์ไม่แก้คำอ่านผิด</p><select class="effect-choice" hidden aria-hidden="true" tabindex="-1">${Object.entries(effectNames).map(([value,label])=>`<option value="${value}">${label}</option>`).join('')}</select><div class="effect-options" data-preview-effect-picker role="radiogroup" aria-label="เอฟเฟกต์ตัวอย่างเสียง">${effectPickerMarkup('dry')}</div><label>ระดับเอฟเฟกต์ <output class="effect-output">50%</output><input class="preview-strength" type="range" min="0" max="1" step="0.05" value="0.5"></label><div class="effect-actions"><button class="secondary preview-effect" data-id="${j.id}">เตรียมเสียงตัวอย่าง</button><a class="effect-download" hidden download="voice-effect.wav">ดาวน์โหลดตัวอย่าง ↓</a></div><p class="hint effect-status" role="status"></p><audio class="effect-preview-player" controls hidden preload="metadata"></audio></details>`;
}
function settingsMarkup(s){
  const labels={tempo_method:'วิธีปรับความเร็วหลังสร้าง',quality_mode:'รูปแบบการปรับ',architecture:'โครงสร้างโมเดล',speaker:'ผู้พูดของโมเดล',checkpoint:'โมเดลเสียง',mode:'วิธีสร้างเสียง',description:'คำบรรยายเสียง',reference:'ไฟล์เสียงอ้างอิง',reference_source:'ที่มาของเสียงอ้างอิง',reference_text:'ข้อความเสียงอ้างอิง',reference_reviewed:'ตรวจข้อความอ้างอิงแล้ว',speed:'ความเร็ว',cfg:'CFG',steps:'จำนวน Steps',seed:'Seed',sway:'Sway sampling',target_rms:'RMS อ้างอิง',crossfade:'Crossfade (วินาที)',delivery:'แนวการพากย์',retry_badcase:'ลองใหม่อัตโนมัติ',max_attempts:'จำนวนครั้งสูงสุด',use_reference_transcript:'ใช้ข้อความอ้างอิง',pronunciation:'คำอ่านที่แทน',normalize_numbers:'อ่านตัวเลขเป็นไทย',split_sentences:'แบ่งเป็นท่อน',chunk_chars:'ตัวอักษรต่อท่อน',pause_ms:'พักระหว่างท่อน (ms)'};
  const row=(key,value)=>`<dt>${escapeHtml(labels[key]||key)}</dt><dd>${escapeHtml(typeof value==='boolean'?(value?'เปิด':'ปิด'):key==='quality_mode'?({studio:'ปรับ CFG / Steps แยกโมเดล',recommended:'สูตรแนะนำเดิม',custom:'ค่าปรับเองเดิม'}[value]||value):key==='speaker'?voiceNames[value]||value:key==='mode'?(value==='clone'?'โคลนจากไฟล์อ้างอิง':'ออกแบบจากคำบรรยาย'):key==='speed'?value+'×':value===''?'—':value??'—')}</dd>`;
  const modelRows=Object.entries(s).filter(([key])=>!['postprocess','text_processing'].includes(key)).map(([key,value])=>row(key,value)).join('');
  const p=s.postprocess||{};
  const textRows=s.text_processing?`<h4 class="setting-section">เตรียมข้อความ</h4><dl class="setting-list">${Object.entries(s.text_processing).map(([k,v])=>row(k,v)).join('')}</dl>`:'';
  return `<dl class="setting-list">${modelRows}</dl>${textRows}<h4 class="setting-section">ปรับหลังโมเดลสร้างเสียง</h4><dl class="setting-list"><dt>ทุ้ม–แหลม</dt><dd>${escapeHtml(p.pitch??0)} semitones</dd><dt>ความใสของเสียง</dt><dd>${escapeHtml(p.brightness??0)} dB</dd><dt>เนื้อเสียง</dt><dd>${escapeHtml(p.warmth??0)} dB</dd><dt>ความดังของไฟล์</dt><dd>${escapeHtml(p.gain??0)} dB</dd>${p.speed!=null?row('speed',p.speed):''}${p.tempo_method?row('tempo_method',p.tempo_method):''}<dt>เอฟเฟกต์</dt><dd>${escapeHtml(effectNames[p.effect]||effectNames.dry)}${p.effect&&p.effect!=='dry'?' · '+Math.round(p.effect_strength*100)+'%':''}</dd></dl>`;
}
function wireResults(){
  document.querySelectorAll('[data-detail-id]').forEach(button=>button.onclick=()=>{
    detailJobId=button.dataset.detailId;detailVersion='';refreshJobDetail();$('#job-dialog').showModal();
  });
  document.querySelectorAll('[data-preview-effect-picker]').forEach(picker=>{
    const panel=picker.closest('.effect-controls');
    bindEffectPicker(picker,panel.querySelector('.effect-choice'),()=>{
      panel.querySelector('.effect-preview-player').pause();panel.querySelector('.effect-preview-player').hidden=true;
      panel.querySelector('.effect-download').hidden=true;
      panel.querySelector('.effect-status').textContent='เลือกเอฟเฟกต์แล้ว กดเตรียมเสียงตัวอย่างเพื่อฟัง';
    });
  });
  document.querySelectorAll('[data-audit-id]').forEach(button=>{
    button.disabled=!serverConnected||auditSubmitting||submitting||activeGeneration()||activeWordAudit()||!state.word_audit?.ready;
    button.onclick=async()=>{
      if(auditSubmitting||submitting||activeGeneration()||activeWordAudit())return;
      auditSubmitting=true;button.disabled=true;updateSelection();
      try{
        const audit=await api('/api/jobs/'+button.dataset.auditId+'/word-audit',{method:'POST'});
        const j=lookupJob(button.dataset.auditId);if(j)j.word_audit=audit;
        renderResults();toast('เริ่มตรวจคำบนเครื่องแล้ว · ผลจะแสดงบนไฟล์นี้');await refresh();
      }catch(e){toast(e.message,true);}finally{auditSubmitting=false;wireResults();updateSelection();}
    };
  });
  document.querySelectorAll('.preview-strength').forEach(el=>el.oninput=()=>{el.parentElement.querySelector('output').textContent=Math.round(Number(el.value)*100)+'%';});
  document.querySelectorAll('.preview-effect').forEach(button=>button.onclick=async()=>{
    const panel=button.closest('.effect-controls');button.disabled=true;
    try{
      const effect=panel.querySelector('.effect-choice').value,strength=Number(panel.querySelector('.preview-strength').value);
      const result=await api('/api/jobs/'+button.dataset.id+'/effects',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({effect,strength})});
      const player=panel.querySelector('.effect-preview-player');player.src=result.audio;player.hidden=false;
      const link=panel.querySelector('.effect-download');link.href=result.audio;link.hidden=false;
      panel.querySelector('.effect-status').textContent=`พร้อมฟัง ${effectNames[effect]} · ${result.duration.toFixed(1)} วินาที · ไฟล์ที่บันทึกไว้ด้านบนยังคงเดิม`;
    }catch(e){toast(e.message,true);}finally{button.disabled=false;}
  });
  document.querySelectorAll('.log-button').forEach(b=>b.onclick=async()=>{try{const d=await api('/api/jobs/'+b.dataset.id+'/log');b.nextElementSibling.textContent=d.log||'ยังไม่มี log';}catch(e){toast(e.message,true);}});
  document.querySelectorAll('.retry').forEach(b=>b.onclick=async()=>{
    if(submitting||auditSubmitting||activeGeneration()||activeWordAudit()){toast('รอการสร้างเสียงหรือตรวจคำปัจจุบันเสร็จก่อนครับ');return;}
    const j=lookupJob(b.dataset.id);if(!j)return;
    submitting=true;updateSelection();
    try{
      const d=await api('/api/generate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile_id:j.profile.id,text:j.text,models:[j.model],device:j.device})});
      latestJobId=d[0].id;sessionStorage.setItem('voice-latest-job',latestJobId);state.jobs=[d[0],...state.jobs];renderResults();await refresh();toast('เริ่มสร้างใหม่ 1 ไฟล์ด้วยค่าปัจจุบันของตัวละคร');
    }catch(e){toast(e.message,true);}finally{submitting=false;updateSelection();}
  });
  document.querySelectorAll('[data-compare-id]').forEach(button=>button.onclick=()=>toggleCompare(button.dataset.compareId));
  document.querySelectorAll('audio').forEach(a=>a.onplay=()=>document.querySelectorAll('audio').forEach(b=>{if(b!==a)b.pause();}));
}
function toggleCompare(id){
  if(compareIds.has(id))compareIds.delete(id);
  else if(compareIds.size<5)compareIds.add(id);
  else{toast('เลือกฟังเทียบได้สูงสุด 5 ไฟล์',true);return;}
  sessionStorage.setItem('voice-compare',JSON.stringify([...compareIds]));
  renderCompareTray();
  document.querySelectorAll('[data-compare-id]').forEach(button=>{
    const chosen=compareIds.has(button.dataset.compareId);
    button.setAttribute('aria-pressed',chosen);button.textContent=chosen?'เลือกฟังเทียบแล้ว':'เลือกฟังเทียบ';
  });
}
function renderCompareTray(){
  const items=[...compareIds].map(lookupJob).filter(j=>j?.status==='completed');
  const signature=JSON.stringify(items);
  const panel=$('#library-compare');panel.hidden=!items.length;
  $('#open-compare').disabled=!items.length;$('#open-compare').textContent=`ฟังเทียบ ${items.length}/5 ไฟล์`;
  if(!items.length&&$('#compare-dialog').open)$('#compare-dialog').close();
  if(signature===compareSignature)return;
  compareSignature=signature;
  panel.innerHTML=`<div class="compare-tray-head"><h2>ไฟล์ที่เลือกฟังเทียบ · ${items.length}/5</h2><button id="clear-compare" class="text-button">ล้างรายการ</button></div><p>กดเล่นทีละไฟล์เพื่อฟังสลับกัน · การเลือกนี้ไม่สร้างเสียงใหม่</p><div class="compare-audio-grid">${items.map(j=>`<article><strong>${escapeHtml(modelName(j.model))}</strong><p>${escapeHtml(j.profile.name)} · ${weightLabel(j)}</p><p>Pitch ${escapeHtml(j.settings?.postprocess?.pitch??0)} st · ใส ${escapeHtml(j.settings?.postprocess?.brightness??0)} dB · เนื้อ ${escapeHtml(j.settings?.postprocess?.warmth??0)} dB<br>เร็ว ${escapeHtml(j.settings?.speed??j.settings?.postprocess?.speed??1)}× · ดัง ${escapeHtml(j.settings?.postprocess?.gain??0)} dB</p>${j.word_audit?.status==='completed'?`<p class="compare-word-score">WER ${auditScore(j.word_audit.result.wer)} · CER ${auditScore(j.word_audit.result.cer)}</p>`:''}<p class="compare-text">${escapeHtml(j.text)}</p><audio controls preload="metadata" aria-label="ฟังเทียบ ${escapeHtml(modelName(j.model))} ${escapeHtml(j.profile.name)}" src="${escapeHtml(j.audio)}"></audio><button class="text-button" data-remove-compare="${j.id}">เอาออกจากรายการ</button></article>`).join('')}</div>`;
  $('#clear-compare').onclick=()=>{compareIds.clear();sessionStorage.setItem('voice-compare','[]');compareSignature='';renderCompareTray();document.querySelectorAll('[data-compare-id]').forEach(b=>{b.setAttribute('aria-pressed','false');b.textContent='เลือกฟังเทียบ';});};
  panel.querySelectorAll('[data-remove-compare]').forEach(b=>b.onclick=()=>toggleCompare(b.dataset.removeCompare));
  wireResults();
}
function renderResults(){
  const results=latestJobId?state.jobs.filter(j=>j.id===latestJobId):[];
  const signature=JSON.stringify(results);
  if(signature!==resultSignature){reconcileResults($('#results'),results);resultSignature=signature;}
  if($('#library').classList.contains('active'))refreshLibraryPage();
  renderCompareTray();refreshJobDetail();wireResults();updateSelection();
}
function refreshJobDetail(){
  if(!detailJobId)return;
  const job=lookupJob(detailJobId);if(!job)return;
  const version=JSON.stringify(job);if(detailVersion===version)return;
  detailVersion=version;$('#job-dialog-body').innerHTML=resultCard(job,true,true);wireResults();
}
async function refreshLibraryPage(){
  if(!state||archiveBusy)return;
  const query=new URLSearchParams({page:archivePage,size:archiveSize(),q:$('#search').value,profile:$('#library-profile').value,model:$('#library-model').value});
  const key=query.toString();archiveRequest=key;archiveBusy=true;
  try{
    const result=await api('/api/library?'+key);
    const current=new URLSearchParams({page:archivePage,size:archiveSize(),q:$('#search').value,profile:$('#library-profile').value,model:$('#library-model').value}).toString();
    if(key!==current)return;
    archivePage=result.page;result.jobs.forEach(j=>archivedJobs.set(j.id,j));
    const sig=JSON.stringify(result.jobs);if(sig!==librarySignature){reconcileResults($('#library-results'),result.jobs,true);librarySignature=sig;}
    $('#library-page-label').textContent=`หน้า ${result.page} / ${result.pages} · ${result.total} ไฟล์`;
    $('#library-prev').disabled=result.page<=1;$('#library-next').disabled=result.page>=result.pages;
    $('#library-count').textContent=result.completed;
    refreshJobDetail();wireResults();
  }catch(e){$('#library-page-label').textContent=e.message;}
  finally{archiveBusy=false;}
}
function reconcileResults(container, items, library=false){
  if(!items.length){container.innerHTML=emptyResults(library);return;}
  container.querySelector('.empty')?.remove();
  const keep=new Set(items.map(j=>j.id));
  [...container.children].forEach(el=>{if(!keep.has(el.dataset.cardId))el.remove();});
  items.forEach((j,index)=>{
    let existing=container.querySelector(`[data-card-id="${j.id}"]`);
    const version=JSON.stringify(j);
    if(!existing || existing.dataset.version!==version){
      const template=document.createElement('template');template.innerHTML=resultCard(j,library);
      const fresh=template.content.firstElementChild;fresh.dataset.version=version;
      if(existing)existing.replaceWith(fresh);else container.append(fresh);
      existing=fresh;
    }
    if(container.children[index]!==existing)container.insertBefore(existing,container.children[index]||null);
  });
}
async function refresh(){
  if(pollBusy)return;pollBusy=true;
  try{
    const next=await api('/api/state');
    setConnection(!publishedSite);
    if(!state){state=next;renderProfiles();fillProfile();renderModels();$('#library-profile').innerHTML='<option value="">ทุกตัวละคร</option>'+state.profiles.map(p=>`<option value="${p.id}">${escapeHtml(p.name)}</option>`).join('');$('#library-model').innerHTML='<option value="">ทุกโมเดล</option>'+state.models.map(m=>`<option value="${m.id}">${escapeHtml(m.name)}</option>`).join('');if(!publishedSite&&typeof refreshCloneLibrary==='function')refreshCloneLibrary();api('/api/quality-report').then(report=>{qualityReport=report;renderModels();}).catch(()=>{});}
    else{const changed=JSON.stringify(state.models)!==JSON.stringify(next.models);state.jobs=next.jobs;state.models=next.models;state.word_audit=next.word_audit;state.weight_catalog=next.weight_catalog;state.synthesis_catalog=next.synthesis_catalog;if(changed)renderModels();}
    for(const id of compareIds){if(!lookupJob(id)){try{archivedJobs.set(id,await api('/api/library/'+id));}catch(e){compareIds.delete(id);}}}
    renderResults();
  }catch(e){setConnection(false);}
  finally{pollBusy=false;}
}
function changeView(view){
  if(!labels[view])view='studio';
  document.body.classList.toggle('studio-active',view==='studio');
  document.body.classList.toggle('archive-active',view==='library'||view==='models');
  document.body.classList.toggle('exports-active',view==='exports');
  document.querySelectorAll('.view').forEach(el=>el.classList.toggle('active',el.id===view));
  document.querySelectorAll('.nav').forEach(el=>el.classList.toggle('active',el.dataset.view===view));
  $('#view-title').textContent=labels[view];location.hash=view;
  if(view==='library'&&state)refreshLibraryPage();
  window.dispatchEvent(new CustomEvent('voice:viewchange',{detail:view}));
}
document.querySelectorAll('.nav').forEach(b=>b.onclick=()=>changeView(b.dataset.view));
document.querySelectorAll('[data-tuning-tab]').forEach((button,index,buttons)=>{
  button.onclick=()=>selectTuningTab(button.dataset.tuningTab);
  button.onkeydown=event=>{
    let next;
    if(event.key==='ArrowRight')next=(index+1)%buttons.length;
    else if(event.key==='ArrowLeft')next=(index+buttons.length-1)%buttons.length;
    else if(event.key==='Home')next=0;else if(event.key==='End')next=buttons.length-1;else return;
    event.preventDefault();selectTuningTab(buttons[next].dataset.tuningTab);buttons[next].focus();
  };
});
selectTuningTab(sessionStorage.getItem('voice-tuning-tab')||'voice');
$('#edit-pronunciation').onclick=()=>$('#pronunciation-dialog').showModal();
window.addEventListener('hashchange',()=>changeView(location.hash.slice(1)));
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
for(const id of ['effect','effect_strength','delivery','weight-variant','pronunciation',...voiceControls])$('#'+id).addEventListener('input',()=>{markDirty();updateSliders();updateAdapterNote();});
$('#save-profile').onclick=()=>saveProfile().catch(e=>toast(e.message,true));
$('#generate').onclick=async()=>{
  if(submitting||auditSubmitting||activeGeneration()||activeWordAudit()){toast('รอการสร้างเสียงหรือตรวจคำปัจจุบันเสร็จก่อนครับ');return;}
  if(!$('#script').value.trim()){toast('กรุณาใส่บทพูดภาษาไทยก่อน',true);return;}
  submitting=true;updateSelection();
  try{
    await saveProfile(false);
    const data=await api('/api/generate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile_id:selectedProfile,text:$('#script').value,models:[selectedModel],device:'auto'})});
    latestJobId=data[0].id;sessionStorage.setItem('voice-latest-job',latestJobId);
    state.jobs=[data[0],...state.jobs.filter(j=>j.id!==latestJobId)];renderResults();
    await refresh();if(!matchMedia('(min-width:1100px) and (min-height:650px)').matches)$('#results').scrollIntoView({behavior:'smooth',block:'center'});toast('เริ่มสร้าง 1 ไฟล์แล้ว · ฟังเทียบภายหลังได้ในคลังเสียง');
  }catch(e){toast(e.message,true);}finally{submitting=false;updateSelection();}
};
function updateCount(){$('#char-count').textContent=Array.from($('#script').value).length.toLocaleString()+' / 1,600 ตัวอักษร';sessionStorage.setItem('voice-script',$('#script').value);}
$('#script').oninput=updateCount;
const samples=['ไม่ว่าหนทางข้างหน้าจะยากเพียงใด ฉันจะไม่ทิ้งเธอไว้ข้างหลัง เราจะผ่านเรื่องนี้ไปด้วยกัน','ใต้แสงจันทร์อันเงียบงัน เสียงฝีเท้าของใครบางคนค่อย ๆ ใกล้เข้ามา เธอหันกลับไป แล้วพบกับคนที่รอคอยมาตลอด','คุณตาครับ เล่าเรื่องดวงดาวให้ฟังอีกได้ไหมครับ คืนนี้ผมยังไม่อยากนอนเลย'];let sampleIndex=0;
$('#sample').onclick=()=>{$('#script').value=samples[++sampleIndex%samples.length];updateCount();};
function resetArchivePage(){archivePage=1;refreshLibraryPage();}
$('#search').oninput=resetArchivePage;
$('#library-profile').onchange=resetArchivePage;
$('#library-model').onchange=resetArchivePage;
$('#library-prev').onclick=()=>{archivePage=Math.max(1,archivePage-1);refreshLibraryPage();};
$('#library-next').onclick=()=>{archivePage++;refreshLibraryPage();};
$('#open-compare').onclick=()=>$('#compare-dialog').showModal();
$('#open-reference-library').onclick=()=>$('#reference-library-dialog').showModal();
document.querySelectorAll('[data-close-dialog]').forEach(button=>button.onclick=()=>$('#'+button.dataset.closeDialog).close());
$('#job-dialog').onclose=()=>{detailJobId='';detailVersion='';};
$('#reset-natural').onclick=()=>{
  for(const id of voiceControls)$('#'+id).value=id==='speed'?1:0;
  $('#effect').value='dry';markDirty();updateSliders();
  toast('คืนความเร็ว 1× และโทนเสียงเดิมแล้ว · กดบันทึกหรือสร้างเสียงเพื่อใช้ค่าใหม่');
};
$('#reference-listen').addEventListener('loadedmetadata',()=>{
  const duration=$('#reference-listen').duration;
  $('#reference-status').textContent=Number.isFinite(duration)?`เสียงต้นแบบพร้อมเล่น · ${duration.toFixed(1)} วินาที`:'เสียงต้นแบบพร้อมเล่น';
  $('#retry-reference').hidden=true;
});
$('#reference-listen').addEventListener('error',()=>{
  $('#reference-status').textContent=serverConnected?'โหลดเสียงต้นแบบไม่สำเร็จ ลองโหลดอีกครั้ง หรือเลือกไฟล์ใหม่ในจัดการเสียงต้นแบบ':'เล่นเสียงไม่ได้เพราะเซิร์ฟเวอร์ไม่พร้อม กรุณาเปิด start.bat';
  $('#retry-reference').hidden=false;
});
$('#retry-reference').onclick=()=>{
  $('#reference-status').textContent='กำลังโหลดเสียงต้นแบบ…';$('#reference-listen').load();
};
$('#effect-options').innerHTML=effectPickerMarkup('dry');bindEffectPicker($('#effect-options'),$('#effect'));
if(sessionStorage.getItem('voice-script')!==null)$('#script').value=sessionStorage.getItem('voice-script');
changeView(location.hash.slice(1));updateCount();refresh();if(!publishedSite)setInterval(refresh,2500);
setInterval(()=>document.querySelectorAll('[data-started]').forEach(el=>{el.textContent=Math.max(0,Date.now()/1000-Number(el.dataset.started)).toFixed(1);}),1000);
