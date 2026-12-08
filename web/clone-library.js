// Eight user recordings, separate from the previous synthetic-reference benchmark.
let cloneLibrarySignature='';
let selectedCloneProfile='hero';
async function refreshCloneLibrary(){
  if(window.PublishedVoice?.enabled)return;
  try{
    const report=await api('/api/clone-library');
    const signature=JSON.stringify(report);
    if(signature===cloneLibrarySignature)return;
    cloneLibrarySignature=signature;
    let section=document.querySelector('#clone-voice-library');
    if(!section){
      section=document.createElement('section');section.id='clone-voice-library';
      document.querySelector('#reference-library-body').append(section);
    }
    if(!report.voices.length){section.hidden=true;return;}
    section.hidden=false;
    const results=report.comparison.results||[];
    section.innerHTML=`<div class="clone-heading"><label class="field">เลือกตัวละคร<select id="clone-profile-choice">${report.voices.map(p=>`<option value="${escapeHtml(p.id)}" ${p.id===selectedCloneProfile?'selected':''}>${escapeHtml(p.name)}</option>`).join('')}</select></label><a href="/cloning-guide" target="_blank">คู่มือโคลนและต่อบทเสียง</a></div><div class="clone-grid">${report.voices.filter(p=>p.id===selectedCloneProfile).map(p=>{
      const matching=results.filter(r=>r.profile_id===p.id&&r.reference===p.reference);
      return `<article class="clone-card"><h3>${escapeHtml(p.name)}</h3><p>${escapeHtml(p.metadata.source_filename)} · ${p.metadata.duration!=null?Number(p.metadata.duration).toFixed(2):'—'} วินาที</p><audio aria-label="เสียงต้นแบบ ${escapeHtml(p.name)}" controls preload="none" src="/references/${encodeURIComponent(p.reference)}"></audio><details class="base-editor" data-profile-id="${escapeHtml(p.id)}"><summary>จัดการเสียงต้นแบบ</summary><label class="field">ข้อความตรงตามเสียงอ้างอิง<textarea class="reference-transcript" rows="4" maxlength="1500">${escapeHtml(p.reference_text)}</textarea></label><label class="check-field"><input type="checkbox" class="reference-reviewed" ${p.reference_reviewed?'checked':''}> ฟังและตรวจข้อความอ้างอิงแล้ว</label><small>ข้อความที่ถอดด้วย ASR อาจมีคำผิด ให้แก้ให้ตรงกับเสียงจริง</small><button class="secondary full save-reference" type="button">บันทึกข้อความอ้างอิง</button><label class="upload">เปลี่ยนไฟล์เสียงต้นแบบ<input class="replace-reference" type="file" accept=".wav,.flac,.ogg"></label><small>WAV / FLAC / OGG ความยาว 2–15 วินาที อัปโหลดใหม่แล้วต้องกรอกข้อความให้ตรงเสียง</small></details><details><summary>ฟังเทียบทั้ง 5 โมเดล · ${matching.filter(r=>r.status==='completed').length}/5</summary><p class="clone-test-text">บททดสอบ: ${escapeHtml(report.comparison.text||'')}</p>${state.models.map(m=>{
        const r=matching.find(r=>r.model===m.id);
        const label=['wayu','pythai'].includes(m.id)?'เสียงสำเร็จรูป · ไม่โคลน':'โคลนจากเสียงต้นแบบ';
        return `<div class="clone-model-result"><strong>${escapeHtml(m.name)}</strong><small>${label}${r?.cer!=null?' · CER '+(r.cer*100).toFixed(1)+'%':''}</small>${r?.status==='completed'?`<audio aria-label="${escapeHtml(p.name)} ${escapeHtml(m.name)}" controls preload="none" src="${escapeHtml(r.audio)}"></audio>`:`<p>${r?.status==='failed'?'สร้างไม่สำเร็จ':'ยังไม่มีตัวอย่าง'}</p>`}${r?.warning?`<p class="clone-warning">${escapeHtml(r.warning)}</p>`:''}</div>`;
      }).join('')}<p class="clone-test-text">CER ตรวจคำอ่านด้วย ASR ไม่ใช่คะแนนความเหมือนเสียงหรือความไพเราะ</p></details></article>`;
    }).join('')}</div>`;
    if(report.comparison.reels?.length){
      const reels=document.createElement('details');reels.className='clone-reels';
      reels.innerHTML=`<summary>ฟังเรียงครบ 8 ตัวละคร · แยกตามโมเดล</summary><p>พระเอก → นางเอก → เด็กชาย → เด็กหญิง → ชายกลางคน → หญิงกลางคน → ชายสูงวัย → หญิงสูงวัย<br>บททดสอบเดียวกันทุกคน เว้นพัก 650 ms ระหว่างคน</p><div class="clone-grid">${report.comparison.reels.map(r=>`<div class="clone-card"><h3>${escapeHtml(modelName(r.model))}</h3><p>${r.kind==='clone'?'โคลนจากไฟล์ของคุณ':'เสียงสำเร็จรูป · ไม่โคลนไฟล์'} · ${r.duration.toFixed(1)} วินาที</p><audio aria-label="รวม 8 คน ${escapeHtml(modelName(r.model))}" controls preload="none" src="${escapeHtml(r.audio)}"></audio><a href="${escapeHtml(r.audio)}" download="cast-${escapeHtml(r.model)}.wav">ดาวน์โหลดเสียงรวม</a></div>`).join('')}</div>`;
      section.querySelector('.clone-grid').before(reels);
    }
    $('#clone-profile-choice').onchange=event=>{selectedCloneProfile=event.target.value;cloneLibrarySignature='';refreshCloneLibrary();};
    wireCloneEditors();wireResults();
  }catch(error){console.warn('Clone library:',error.message);}
}

function acceptReferenceProfile(profile){
  state.profiles[state.profiles.findIndex(p=>p.id===profile.id)]=profile;
  if(profile.id===selectedProfile){
    if(!dirty)fillProfile();
    else{
      // Refresh the source identity without discarding unsaved CFG/effect edits.
      $('#reference-filename').textContent=profile.reference_metadata?.source_filename||profile.reference_source||'ยังไม่มีไฟล์เสียงต้นแบบ';
      $('#reference-listen').src='/references/'+encodeURIComponent(profile.reference);
      $('#reference-listen').hidden=!profile.reference;
    }
  }
  cloneLibrarySignature='';
  refreshCloneLibrary();
}
function wireCloneEditors(){
  document.querySelectorAll('.base-editor').forEach(editor=>{
    const transcript=editor.querySelector('.reference-transcript');
    const reviewed=editor.querySelector('.reference-reviewed');
    transcript.oninput=()=>{reviewed.checked=false;};
    editor.querySelector('.save-reference').onclick=async function(){
      this.disabled=true;
      try{
        const latest=await api('/api/state');
        const profile=latest.profiles.find(p=>p.id===editor.dataset.profileId);
        const updated=await api('/api/profiles/'+profile.id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({...state.speech_defaults,...profile,reference_text:transcript.value,reference_reviewed:reviewed.checked})});
        acceptReferenceProfile(updated);toast('บันทึกเสียงต้นแบบของ '+updated.name+' แล้ว');
      }catch(error){toast(error.message,true);}finally{this.disabled=false;}
    };
    editor.querySelector('.replace-reference').onchange=async function(){
      const file=this.files[0];if(!file)return;
      this.disabled=true;
      try{
        const form=new FormData();form.append('file',file);
        const updated=await api('/api/profiles/'+editor.dataset.profileId+'/reference',{method:'POST',body:form});
        acceptReferenceProfile(updated);toast('เปลี่ยนไฟล์แล้ว กรอกข้อความอ้างอิงให้ตรงเสียงก่อนบันทึก');
      }catch(error){toast(error.message,true);}finally{this.disabled=false;this.value='';}
    };
  });
}
// Main state loads independently; keep this panel in sync without restarting audio.
setInterval(()=>{if(state)refreshCloneLibrary();},5000);
