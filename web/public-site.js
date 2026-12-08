/* Read-only prerecorded audio on static hosting; localhost keeps its real API. */
window.PublishedVoice = (() => {
  const enabled = !['localhost','127.0.0.1','[::1]'].includes(location.hostname)
    || new URLSearchParams(location.search).get('static') === '1';
  let snapshot;
  const load = () => snapshot ||= fetch('/published/site.json').then(response => {
    if (!response.ok) throw Error('โหลดคลังเสียงที่เผยแพร่ไม่สำเร็จ');
    return response.json();
  }).catch(error => {snapshot=null;throw error;});
  async function api(path, options={}) {
    if ((options.method || 'GET').toUpperCase() !== 'GET')
      throw Error('หน้านี้เปิดฟังเสียงที่บันทึกไว้ได้ การสร้างหรือแก้ไขต้องเชื่อมต่อเซิร์ฟเวอร์ก่อน');
    const data=await load(), url=new URL(path,location.origin), p=url.pathname;
    if(p==='/api/state')return structuredClone(data.state);
    if(p==='/api/quality-report')return {models:[]};
    if(p==='/api/library'){
      const query=url.searchParams,q=(query.get('q')||'').toLocaleLowerCase();
      const matches=data.jobs.filter(j=>(!query.get('profile')||j.profile.id===query.get('profile'))
        &&(!query.get('model')||j.model===query.get('model'))
        &&(j.text+' '+j.profile.name+' '+data.state.models.find(m=>m.id===j.model)?.name).toLocaleLowerCase().includes(q));
      const size=Math.min(20,Math.max(1,Number(query.get('size'))||4)),pages=Math.max(1,Math.ceil(matches.length/size));
      const page=Math.min(pages,Math.max(1,Number(query.get('page'))||1));
      return {page,pages,total:matches.length,completed:data.jobs.length,jobs:matches.slice((page-1)*size,page*size)};
    }
    if(p.startsWith('/api/library/')){
      const job=data.jobs.find(j=>j.id===p.split('/').at(-1));if(job)return job;
    }
    const asr=url.searchParams.get('asr')||'thai-large-v3';
    if(p==='/api/render-outputs'){
      if(data.catalogs[asr])return data.catalogs[asr];
    }
    if(p.startsWith('/api/render-outputs/wer/')){
      const key=asr+':'+p.slice('/api/render-outputs/wer/'.length).split('/').join(':');
      if(data.wer_details[key])return data.wer_details[key];
    }
    throw Error('รายการนี้ต้องเชื่อมต่อเซิร์ฟเวอร์ก่อน');
  }
  if(enabled){
    document.body.classList.add('published-site');
    document.querySelector('.sidebar-bottom>p').textContent='ฟังเสียงที่สร้างไว้แล้ว';
    document.querySelector('.sidebar-bottom .hardware').hidden=true;
    document.querySelector('.sidebar-bottom>small').textContent='ยังไม่เปิดสร้างเสียงบนคลาวด์';
  }
  return {enabled,api};
})();
