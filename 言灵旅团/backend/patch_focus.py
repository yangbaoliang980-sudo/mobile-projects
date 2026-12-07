from pathlib import Path
p=Path('study_adventure.py');s=p.read_text(encoding='utf8');s=s.replace("        if op=='aim':",'''        if op=='checkpoint':
            sel=s['selected']
            if not sel or sel['request']!=b.get('request'):raise StudySelectionConflict('回忆已变化，请读取当前战况')
            elapsed=b.get('elapsed',0);note=b.get('note','')
            if type(elapsed) not in (int,float) or not 0<=elapsed<=86400000 or not isinstance(note,str) or len(note)>20000:raise ValueError('草稿内容无效')
            sel['elapsed']=max(sel.get('elapsed',0),elapsed);sel['note']=note
            save();return sel
        if op=='aim':''');s=s.replace("started=sel['started'],proof=", "started=time.time()*1000-sel.get('elapsed',0),proof=")
p.write_text(s,encoding='utf8')
p=Path('assets/study-adventure.mjs');s=p.read_text(encoding='utf8');s=s.replace("let busy=false,st", "let cleanupFocus=()=>{};\nlet busy=false,st");s=s.replace("function clear(){area", "function clear(){cleanupFocus();cleanupFocus=()=>{};area");s=s.replace("cfg=structuredClone(draft&&draft.source===st.source_id?draft.cfg:st.config);edit();", "cfg=structuredClone(draft&&draft.source===st.source_id?draft.cfg:readDraft('config.'+st.source_id,st.config));edit();");s=s.replace("function refresh(){\n clearTimeout", "function refresh(){\n writeDraft('config.'+st.source_id,cfg);\n clearTimeout");s=s.replace("st.config=saved;if", "st.config=saved;writeDraft('config.'+st.source_id,saved);if");s=s.replace("review(c,{...data,request:result.selected.request},result.html,false)","review(c,{...result.selected,...data},result.html,false)");s=s.replace(" const frame=el('iframe',null,workspace);", " const focus=focusWorkspace(workspace,data);\n const frame=el('iframe',null,workspace);");s=s.replace("try{const r=await api('back',data);review", "try{await focus.flush();const r=await api('back',data);review");s=s.replace("const origin=title.getBoundingClientRect();for", "await focus.flush();const origin=title.getBoundingClientRect();for");s=s.replace("flyReceipt(origin,data.request)", "if(!focus.quiet)flyReceipt(origin,data.request)");s=s.replace("actionSound(st.session,f,data.request);battle", "if(!focus.quiet)actionSound(st.session,f,data.request);battle");s=s.replace(" btn('取消选牌',cancel,workspace);", " btn('暂停并回营',async()=>{await focus.flush();location.assign('/#U03')},workspace);\n el('small','笔记与暂停不会提交；仅点击评分写入调度，结束回合推进敌方，领取结算确认章节结果。',workspace);\n btn('取消选牌（丢弃本次回忆）',cancel,workspace);");s=s.replace("if(e.key==='Escape'){e.preventDefault();guard(cancel)}", "if(e.key==='Escape'){e.preventDefault();focus.pause()}");s=s.replace("await guard(enterPage)", "await guard(enterPage)");s+='''
function readDraft(key,fallback){try{return JSON.parse(localStorage.getItem('focus.'+key))??fallback}catch{return fallback}}
function writeDraft(key,value){try{localStorage.setItem('focus.'+key,JSON.stringify(value))}catch{err.textContent='浏览器草稿保存失败，请保持页面打开并重试。'}}
function focusWorkspace(parent,data){
 const key=st.session.id+'.'+data.request;
 const old=readDraft(key,{});
 let elapsed=Math.max(data.elapsed||0,old.elapsed||0),paused=!!(old.elapsed||data.elapsed),last=performance.now(),idle=last,closed=false;
 const box=el('section',null,parent),status=el('p','',box);
 const note=el('textarea',null,box);note.setAttribute('aria-label','回忆草稿');note.placeholder='写下回忆或下次继续的线索（不参与评分）';note.value=old.note??data.note??'';
 const quiet=check('专注模式（静音并停用飞行动画）',readDraft('quiet',true),v=>writeDraft('quiet',v),box).querySelector('input');
 const toggle=el('button','',box);
 function tick(){const now=performance.now();if(!paused&&!document.hidden){elapsed+=Math.min(now-last,Math.max(0,60000-(last-idle)));if(now-idle>=60000)paused=true}last=now;writeDraft(key,{elapsed,note:note.value});status.textContent=(paused?'已暂停 · ':'专注中 · ')+Math.floor(elapsed/1000)+' 秒 · 草稿自动保存';toggle.textContent=paused?'继续学习':'暂停学习';}
 function pause(){tick();paused=true;tick()}
 toggle.onclick=()=>{tick();paused=!paused;idle=performance.now();tick()};
 const activity=()=>{idle=performance.now()};note.oninput=()=>{activity();tick()};
 const visibility=()=>{if(document.hidden)pause()};
 document.addEventListener('visibilitychange',visibility);document.addEventListener('pointerdown',activity);document.addEventListener('keydown',activity);
 async function flush(){tick();await api('checkpoint',{request:data.request,elapsed,note:note.value});data.elapsed=elapsed;data.note=note.value}
 const clock=setInterval(tick,1000),save=setInterval(()=>{if(!closed)flush().catch(e=>err.textContent='草稿待同步：'+e.message)},5000);
 const leave=()=>{pause();if(auth)fetch('/api/studyAdventure',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json','X-Portal-Token':auth},body:JSON.stringify({op:'checkpoint',battle:st.session.id,request:data.request,elapsed,note:note.value})}).catch(()=>{})};
 window.addEventListener('pagehide',leave);
 cleanupFocus=()=>{tick();closed=true;clearInterval(clock);clearInterval(save);document.removeEventListener('visibilitychange',visibility);document.removeEventListener('pointerdown',activity);document.removeEventListener('keydown',activity);window.removeEventListener('pagehide',leave)};
 tick();return {flush,pause,get quiet(){return quiet.checked}};
}
''';p.write_text(s,encoding='utf8')
