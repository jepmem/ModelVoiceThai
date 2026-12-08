/* One model, eight character rows, all three export modes side by side. */
(() => {
  const el=id=>document.getElementById(id),player=el('output-player');
  let catalog=null,busy=false,selected=sessionStorage.getItem('output-model')||'wayu',activeKey='';
  let selectedASR=['turbo','thai-large-v3'].includes(sessionStorage.getItem('output-asr'))?sessionStorage.getItem('output-asr'):'';
  const asrQuery=()=>selectedASR?'?asr='+encodeURIComponent(selectedASR):'';
  const key=r=>[r.model,r.mode,r.profile_id].join(':');
  const playIcon='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 5 11 7-11 7z" fill="currentColor"/></svg>';
  const downloadIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M5 16v4h14v-4"/></svg>';
  function syncPlaying(){
    el('output-matrix').querySelectorAll('[data-output-key]').forEach(button=>{
      const chosen=button.dataset.outputKey===activeKey,playing=chosen&&!player.paused&&!player.ended;
      button.setAttribute('aria-pressed',playing);
      button.classList.toggle('selected',chosen);
      button.querySelector('span').textContent=playing?'กำลังเล่น':'ฟังเสียง';
      button.querySelector('svg').style.opacity=playing?'.45':'1';
    });
  }
  async function play(row){
    const selectedKey=key(row);
    if(activeKey===selectedKey&&!player.paused){player.pause();return;}
    const model=catalog.models.find(m=>m.id===row.model),mode=catalog.modes.find(m=>m.id===row.mode);
    if(activeKey!==selectedKey){
      player.pause();activeKey=selectedKey;player.src=row.audio;
      el('output-now-title').textContent=`${row.character} · ${mode.name}`;
      el('output-now-status').textContent=`${model.name} · ${Number(row.duration||0).toFixed(1)} วิ · ${row.loudness_lufs==null?'MP3':Number(row.loudness_lufs).toFixed(1)+' LUFS'}`;
    }
    document.querySelectorAll('audio').forEach(audio=>{if(audio!==player)audio.pause();});
    try{await player.play();}catch(error){
      if(error.name!=='AbortError')el('output-now-status').textContent='เล่นเสียงไม่ได้ ลองกดโหลดไฟล์ใหม่';
    }
    syncPlaying();
  }
  function render(){
    const model=catalog.models.find(m=>m.id===selected);
    el('output-models').innerHTML=catalog.models.map(m=>`<button type="button" role="tab" id="output-tab-${m.id}" aria-selected="${m.id===selected}" tabindex="${m.id===selected?0:-1}" data-output-model="${m.id}"><strong>${escapeHtml(m.name)}</strong><span>${m.count} ไฟล์</span></button>`).join('');
    el('output-total').textContent=`${catalog.total} เสียง`;
    el('output-count').textContent=catalog.total;
    el('output-asr').innerHTML=(catalog.asr_choices||[]).map(a=>`<option value="${a.id}" ${a.id===catalog.selected_asr?'selected':''} ${a.ready?'':'disabled'}>${escapeHtml(a.name)}${a.ready?'':' · ยังไม่ครบชุด'}</option>`).join('');
    el('output-model-note').textContent=model.note;
    el('output-script').textContent='บททดสอบ: '+catalog.text;
    el('output-script').title=catalog.text;
    const files=catalog.files.filter(r=>r.model===selected),head=`<div class="output-row output-table-head" role="row"><div role="columnheader">ตัวละคร</div>${catalog.modes.map(m=>`<div role="columnheader"><strong>${m.name}</strong><span>${escapeHtml(m.description)}</span></div>`).join('')}</div>`;
    el('output-matrix').innerHTML=head+catalog.characters.map(character=>{
      const design=profileDesigns[character.id];
      return `<div class="output-row" role="row"><div class="output-character" role="rowheader"><span class="output-portrait" style="${portraitStyle(character)}" aria-hidden="true"></span><span><strong>${escapeHtml(character.name)}</strong><small>${escapeHtml(design?.age||'')}</small></span></div>${catalog.modes.map(mode=>{
        const row=files.find(r=>r.profile_id===character.id&&r.mode===mode.id);
        if(!row)return '<div class="output-cell output-missing" role="cell">ยังไม่มีไฟล์</div>';
        const label=`${character.name} ${model.name} ${mode.name}`;
        const w=row.wer,werLabel=w?`WER ${Number(w.wer_percent).toFixed(2)}%`:'ยังไม่ตรวจ WER';
        const grade=!w?'pending':w.wer_percent===0?'good':w.wer_percent>20?'high':'some';
        return `<div class="output-cell" role="cell"><button type="button" class="output-play" data-output-key="${key(row)}" aria-label="ฟัง ${escapeHtml(label)}" title="ฟัง ${escapeHtml(label)}" aria-pressed="false">${playIcon}<span class="sr-only">ฟังเสียง</span></button><button type="button" class="output-wer ${grade}" data-output-wer="${key(row)}" ${w?'':'disabled'} aria-label="ดูคำผิด ${escapeHtml(label)} ${werLabel}" title="${w?.reviewed?'คำนวณจากข้อความที่แก้ไข':'คำนวณจากข้อความที่ ASR ถอดได้'}"><strong>${werLabel}</strong><small>${w?`${w.reviewed?'แก้ไข':'ASR'} ${w.errors}/${w.reference_words} คำ`:'รอผลตรวจจากเสียงจริง'}</small></button><span class="output-file-info"><strong>${Number(row.duration||0).toFixed(1)} วิ</strong><small>${row.loudness_lufs==null?'MP3':Number(row.loudness_lufs).toFixed(1)+' LUFS'}</small></span><a class="output-download" href="${row.audio}" download="${escapeHtml(row.filename)}" title="ดาวน์โหลด ${escapeHtml(label)}" aria-label="ดาวน์โหลด ${escapeHtml(label)}">${downloadIcon}</a></div>`;
      }).join('')}</div>`;
    }).join('');
    el('output-models').querySelectorAll('[data-output-model]').forEach(button=>button.onclick=()=>selectModel(button.dataset.outputModel));
    el('output-matrix').querySelectorAll('[data-output-key]').forEach(button=>button.onclick=()=>{
      const row=files.find(r=>key(r)===button.dataset.outputKey);if(row)play(row);
    });
    el('output-matrix').querySelectorAll('[data-output-wer]').forEach(button=>button.onclick=()=>showWer(files.find(r=>key(r)===button.dataset.outputWer)));
    syncPlaying();
  }
  async function showWer(row){
    if(!row?.wer)return;
    const mode=catalog.modes.find(m=>m.id===row.mode),model=catalog.models.find(m=>m.id===row.model);
    el('output-wer-title').textContent=`${row.character} · ${model.name} · ${mode.name}`;
    el('output-wer-body').textContent='กำลังโหลดรายละเอียดคำผิด…';if(!el('output-wer-dialog').open)el('output-wer-dialog').showModal();
    try{
      const w=await api(`/api/render-outputs/wer/${row.model}/${row.mode}/${row.profile_id}${asrQuery()}`);
      const errors=w.result.word.alignment.filter(a=>a.type!=='equal');
      const label={substitute:'อ่านแทน',delete:'คำขาด',insert:'คำเกิน'};
      el('output-wer-body').innerHTML=`<div class="output-wer-metrics"><div><strong>${Number(w.wer_percent).toFixed(2)}%</strong><span>WER (${w.reviewed?'ข้อความแก้ไข':'ASR'})</span></div><div><strong>${w.errors} / ${w.reference_words}</strong><span>คำคลาดเคลื่อน / ต้นฉบับ</span></div><div><strong>${w.substitutions}</strong><span>คำแทนที่</span></div><div><strong>${w.deletions}</strong><span>คำขาด</span></div><div><strong>${w.insertions}</strong><span>คำเกิน</span></div></div><h3>ข้อความต้นฉบับ</h3><p>${escapeHtml(w.expected)}</p><h3>ข้อความที่ Whisper ถอดได้</h3><p>${escapeHtml(w.asr_transcript)||'ไม่พบคำพูด'}</p><p class="hint">WER จาก ASR เดิม ${Number(w.asr_wer_percent).toFixed(2)}% · ${w.asr_errors}/${w.reference_words} คำ</p><details class="output-review-editor" ${w.reviewed?'open':''}><summary>แก้ข้อความถอดเสียงหลังฟัง</summary><label for="output-review-text">แก้ให้ตรงกับเสียงที่ได้ยิน แล้วคำนวณ WER ใหม่</label><textarea id="output-review-text" rows="3" maxlength="2000">${escapeHtml(w.transcript)}</textarea><div class="output-review-actions"><button id="output-review-save" class="secondary" type="button">บันทึกและคำนวณใหม่</button><button id="output-review-reset" class="text-button" type="button" ${w.reviewed?'':'hidden'}>กลับไปใช้ผล ASR เดิม</button></div><p id="output-review-status" role="status"></p></details><h3>คำที่คลาดเคลื่อน${w.reviewed?'ตามข้อความแก้ไข':''}</h3><div class="output-word-errors">${errors.length?errors.map(a=>`<div><span>${label[a.type]}</span><strong>${escapeHtml(a.expected)||'∅'} <span aria-label="เป็น">→</span> ${escapeHtml(a.heard)||'∅'}</strong></div>`).join(''):'<p>ไม่พบคำคลาดเคลื่อนจากข้อความนี้</p>'}</div><p class="hint">WER = (คำแทนที่ + คำขาด + คำเกิน) ÷ ${w.reference_words} คำ × 100 · ตัดคำไทยด้วย PyThaiNLP/newmm<br>ASR: ${escapeHtml(w.asr_model||catalog.wer_asr_model)} · ไม่ใส่บทต้นฉบับเป็น prompt</p>`;
      const save=async transcript=>{
        el('output-review-save').disabled=true;el('output-review-status').textContent='กำลังคำนวณ…';
        try{
          await api(`/api/render-outputs/wer/${row.model}/${row.mode}/${row.profile_id}${asrQuery()}`,{method:'PATCH',body:JSON.stringify({transcript,mp3_sha256:w.mp3_sha256})});
          catalog=await api('/api/render-outputs'+asrQuery());render();await showWer(row);
        }catch(error){el('output-review-status').textContent=error.message;el('output-review-save').disabled=false;}
      };
      el('output-review-save').onclick=()=>save(el('output-review-text').value);
      el('output-review-reset').onclick=()=>save(null);
    }catch(error){el('output-wer-body').textContent=error.message;}
  }
  function selectModel(id){
    if(selected===id)return;
    player.pause();selected=id;sessionStorage.setItem('output-model',id);render();
    el('output-tab-'+id).focus({preventScroll:true});
  }
  async function load(force=false,preserveAudio=false){
    if(busy||catalog&&!force)return;
    busy=true;el('output-refresh').disabled=true;
    try{
      const next=await api('/api/render-outputs'+asrQuery());selectedASR=next.selected_asr;
      catalog=next;if(!catalog.models.some(m=>m.id===selected))selected=catalog.models[0].id;
      if(force&&!preserveAudio){player.pause();activeKey='';player.removeAttribute('src');player.load();
        el('output-now-title').textContent='เลือกเสียงที่ต้องการฟัง';el('output-now-status').textContent='โหลดรายการไฟล์ล่าสุดแล้ว';}
      render();
      if(!catalog.total)el('output-now-status').textContent='ยังไม่พบไฟล์เสียงใน output_render';
    }catch(error){
      el('output-matrix').textContent=error.message;
      el('output-now-status').textContent=publishedSite?'ลองกดโหลดไฟล์ใหม่':'เปิด start.bat แล้วกดโหลดไฟล์ใหม่';
    }finally{busy=false;el('output-refresh').disabled=false;}
  }
  el('output-models').addEventListener('keydown',event=>{
    const ids=catalog?.models.map(m=>m.id)||[],index=ids.indexOf(selected);let next;
    if(event.key==='ArrowRight')next=(index+1)%ids.length;
    if(event.key==='ArrowLeft')next=(index+ids.length-1)%ids.length;
    if(event.key==='Home')next=0;if(event.key==='End')next=ids.length-1;
    if(next!==undefined&&ids.length){event.preventDefault();selectModel(ids[next]);}
  });
  player.addEventListener('play',syncPlaying);player.addEventListener('pause',syncPlaying);player.addEventListener('ended',syncPlaying);
  player.addEventListener('error',()=>{if(activeKey)el('output-now-status').textContent='ไฟล์เสียงไม่พร้อม ลองกดโหลดไฟล์ใหม่';});
  el('output-refresh').onclick=()=>load(true);
  el('output-asr').onchange=()=>{selectedASR=el('output-asr').value;sessionStorage.setItem('output-asr',selectedASR);load(true,true);};
  api('/api/library?size=1').then(result=>{el('library-count').textContent=result.completed;}).catch(()=>{});
  window.addEventListener('voice:viewchange',event=>{if(event.detail==='exports')load();else player.pause();});
  if(location.hash==='#exports')load();
})();
