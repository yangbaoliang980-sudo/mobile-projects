function installCapture({$,state,createId,libraryWrite,persistDocuments,setLibrary,renderResults,toast,escape,engine}){
  const F=window.ZhijingJotFormat, model=window.ZhijingCaptureModel;
  const platform=window.ZJScriptable?'iPhone':'Android', dialog=$('qDetail');
  const question=$('qQuestion'),answer=$('qAnswer'),msg=$('qFeedback');
  const lookup=$('qSearch'),filter=$('qFilter'),file=$('qFile'),parent=$('qParent');
  let listing=[],limit=45,editing,targets,parents,busy=false;
  const format=t=>t?.slice(0,19)||'';
  function clock(t){
    if(!t)return '';
    const date=new Date(t);
    return Number.isFinite(date.getTime())?format(F.timestamp(date)):'';
  }
  function badge(item){
    return '<span class="q-badge" data-stage="'+item.stage+'">'+model.labels[item.stage]+'</span>';
  }
  function dates(item){
    const added=escape(format(item.timestamp)),at=escape(format(item.changed));
    return '<span class="q-dates"><span>添加 '+added+'</span><span>'+model.labels[item.stage]+' '+at+'</span></span>';
  }
  const docLines=new WeakMap();
  function metadata(doc,line){
    if(!doc)return '';
    const entry=model.find(doc,line);
    if(entry)return '<span class="q-result">'+badge(entry)+dates(entry)+'</span>';
    if(docLines.get(doc)?.content!==doc.content)docLines.set(doc,{content:doc.content,lines:doc.content.split('\n')});
    const following=docLines.get(doc).lines.slice(line+1,line+6).find(l=>l.trim());
    const marked=/^> 添加时间 \d{4}-/.test(following)?following:null;
    const stamp=marked?marked.slice(7,26):clock(doc.createdAt);
    if(!stamp&&!doc.updatedAt)return '';
    const time=stamp?'添加 '+stamp:doc.updatedAt?'更新 '+clock(doc.updatedAt):'添加时间未记录';
    return '<span class="q-result"><span class="q-dates">'+escape(time)+'</span></span>';
  }
  function stampTitle(){
    const date=new Date();
    $('qDate').textContent=(date.getMonth()+1)+' 月 '+date.getDate()+' 日　星期'+'日一二三四五六'[date.getDay()];
  }
  const stampKey=s=>Date.parse(s.slice(0,10)+'T'+s.slice(11,19)+s.slice(20))||0;
  function refresh(){
    stampTitle();
    $('qSave').disabled=busy||state.readOnly||!state.initialized;
    if(state.readOnly)notice('笔记库为只读，请先检查备份。',true);
    if(!document.body.classList.contains('q-active'))return;
    const term=lookup.value.trim().toLocaleLowerCase();
    listing=state.documents.flatMap(doc=>model.entries(doc)).reverse()
      .filter(item=>(filter.value==='all'||item.stage===Number(filter.value))&&
       (!term||(item.title+'\n'+item.body).toLocaleLowerCase().includes(term)))
      .sort((a,b)=>Number(a.stage===2)-Number(b.stage===2)||stampKey(b.timestamp)-stampKey(a.timestamp));
    $('qCount').textContent=listing.length;
    $('qList').innerHTML=listing.slice(0,limit).map((item,i)=>
      '<button type="button" data-entry="'+i+'"><span class="q-meta"><strong>'+escape(item.title)+'</strong>'+badge(item)+'</span>'+
      (item.body?'<span class="q-preview">'+escape(item.body.slice(0,250))+'</span>':'')+
      dates(item)+'</button>').join('')||'<p class="q-empty">'+(term||filter.value!=='all'?'没有符合条件的随记':'记下的第一条随记会出现在这里')+'</p>';
    $('qMore').hidden=listing.length<=limit;
  }
  function notice(text,warn=false){msg.textContent=text;msg.classList.toggle('warn',warn);}
  function write(change){
    return libraryWrite(async()=>{
      if(state.readOnly||!state.initialized)throw Error('笔记库暂时无法写入。');
      const next=change(state.documents);
      window.ZhijingImports.validateDocuments(next);
      await persistDocuments(next,{importUpdate:true});
      state.undoAvailable=true;
      setLibrary(next);
    });
  }
  $('qForm').onsubmit=async event=>{
    event.preventDefault();
    if(busy)return;
    if(!question.value.trim()){notice('先写问题或标题',true);question.focus();return;}
    const title=question.value,body=answer.value;
    busy=true;$('qSave').disabled=true;
    try{
      await write(docs=>model.add(docs,platform,title,body,createId));
      if(question.value===title&&answer.value===body)question.value=answer.value='';
      filter.value='all';lookup.value='';limit=45;
      notice('已记下 · '+model.now().slice(11,16));
      question.focus({preventScroll:true});
    }catch(e){notice(e.message,true);}
    finally{busy=false;refresh();}
  };
  question.oninput=answer.oninput=()=>notice('只写标题也能保存');
  function refilter(){limit=45;refresh();}
  lookup.oninput=filter.onchange=refilter;
  $('qMore').onclick=()=>{limit+=45;refresh();};
  $('qList').onclick=e=>{const b=e.target.closest('[data-entry]');if(b)open(listing[Number(b.dataset.entry)]);};
  function open(item){
    if(!item)return;
    editing=item;
    $('qLabel').textContent=item.stage===2?'已废弃的随记':'编辑随记';
    $('qInfo').innerHTML=badge(item)+dates(item)+escape(item.doc.name)+(item.target?' · 已追加到 '+escape(item.target):'');
    $('qTitle').value=item.title;$('qBody').value=item.body;
    $('qTitle').readOnly=$('qBody').readOnly=item.stage===2||state.readOnly;
    $('qError').textContent='';
    $('qDestination').hidden=$('qConfirm').hidden=true;
    $('qTrash').textContent=item.stage===2?'恢复随记':'废弃';
    $('qTrash').hidden=state.readOnly;
    $('qEdit').hidden=$('qPolish').hidden=item.stage===2||state.readOnly;
    $('qPolish').textContent=item.stage===1?'追加到别处':'润色并追加';
    $('qGroup').value='';$('qNewName').value='';
    dialog.querySelector('.q-actions').hidden=false;
    dialog.showModal();dialog.scrollTop=0;
  }
  $('qClose').onclick=()=>dialog.close();
  dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
  function chooseTarget(){
    const target=targets[Number(file.value)];
    $('qNewLabel').hidden=!!target;
    parents=target?engine.parseMarkdown(target.content,target.id).filter(s=>s.level>0&&s.level<6):[];
    parent.replaceChildren(new Option('文件末尾 · 新建一级标题','-1'),
      ...parents.map((p,i)=>new Option('H'+p.level+' · '+p.path.join(' / ')+'（第 '+(p.startLine+1)+' 行）',String(i))));
    $('qParentLabel').hidden=!parents.length;
    parent.onchange();
  }
  parent.onchange=()=>{const p=parents[Number(parent.value)];$('qGroupLabel').hidden=!p||p.level>4;};
  file.onchange=chooseTarget;
  function destination(){
    targets=state.documents.filter(d=>!d.demo&&!F.isDraft(d)&&/\.(md|markdown)$/i.test(d.name));
    file.replaceChildren(...targets.map((d,i)=>new Option(d.relativePath||d.name,String(i))),new Option('新建 Markdown 文件','-1'));
    chooseTarget();$('qDestination').hidden=false;
    $('qPolish').textContent='确认追加';
    $('qDestination').scrollIntoView({block:'nearest'});
  }
  function append(docs,item){
    const target=targets[Number(file.value)],section=parents[Number(parent.value)];
    if(target&&!docs.includes(target))throw Error('目标文件已更改，请重新打开随记。');
    const name=target?.name||$('qNewName').value.trim().replace(/\.(md|markdown)$/i,'')+'.md';
    if(!target){
      if(name==='.md'||/[\\/:*?"<>|]/.test(name))throw Error('请输入有效的文件名。');
      window.ZhijingImports.safePath(name);
      if(docs.some(d=>d.name.toLowerCase()===name.toLowerCase()))throw Error('文件已存在，请直接选择它。');
    }
    const group=$('qGroupLabel').hidden?null:$('qGroup').value.trim()||null;
    const text='> 添加时间 '+item.timestamp+'\n> 已润色 '+item.changed+(item.body?'\n\n'+item.body:'');
    const sections=window.ZhijingSections;
    let content;
    if(section)content=sections.insertBranch(target,section,group,item.title,text,engine).content;
    else {
      const block='# '+item.title+'\n\n'+text;
      content=target?sections.appendText(target.content,block):block+'\n';
      const headings=engine.parseMarkdown(content,target?.id||'new');
      if(!headings.some(h=>h.level===1&&h.title===item.title&&h.startLine>=(target?.content.trimEnd().split(/\r?\n/).length||0)))throw Error('无法追加标题，请检查标题文字或目标文件的代码围栏。');
    }
    item.target=name+(section?' / '+section.path.join(' / '):'')+(group?' / '+group:'');
    const next=target?{...target,content}:{id:createId(),name,content,createdAt:Date.now(),demo:false};
    return target?docs.map(d=>d===target?next:d):docs.concat(next);
  }
  async function commit(action){
    if(busy)return;
    busy=true;
    const current=editing;
    const controls=dialog.querySelectorAll('button,input,textarea,select');
    controls.forEach(b=>b.disabled=true);
    try{
      await write(docs=>{
        if(!docs.includes(current.doc))throw Error('原随记已变化，请关闭后重新打开。');
        const item={...current},now=model.now();
        if(action==='discard'||action==='restore'){
          item.stage=action==='discard'?2:(item.target?1:0);item.changed=now;
        }else{
          item.title=$('qTitle').value.trim();item.body=$('qBody').value.trim();
          if(!item.title)throw Error('请先写问题或标题。');
          if(action==='append'){
            item.stage=1;item.changed=now;
            docs=append(docs,item);
          }else if(item.title!==current.title||item.body!==current.body){
            item.stage=0;item.changed=now;item.target='';
          }
        }
        return docs.map(d=>d===current.doc?model.update(d,[item]):d);
      });
      dialog.close();
      notice({append:'已追加 · 已润色',edit:'修改已保存',discard:'已废弃，可恢复',restore:'已恢复'}[action]);
      if(!document.body.classList.contains('q-active')){toast(msg.textContent);void renderResults();}
    }catch(e){$('qError').textContent=e.message;}
    finally{busy=false;controls.forEach(b=>b.disabled=false);refresh();}
  }
  $('qEdit').onclick=()=>commit('edit');
  $('qPolish').onclick=()=>$('qDestination').hidden?destination():commit('append');
  $('qTrash').onclick=()=>{
    if(editing.stage===2)return commit('restore');
    dialog.querySelector('.q-actions').hidden=true;$('qConfirm').hidden=false;$('qYes').focus();
  };
  $('qNo').onclick=()=>{dialog.querySelector('.q-actions').hidden=false;$('qConfirm').hidden=true;};
  $('qYes').onclick=()=>commit('discard');
  function home(){
    document.body.classList.add('q-active');refresh();window.scrollTo(0,0);
  }
  function exit(){document.body.classList.remove('q-active');}
  $('qHome').onclick=()=>{home();question.focus();};
  $('qLookup').onclick=()=>{exit();$('searchTab').click();};
  $('qLibrary').onclick=()=>$('libraryTab').click();
  $('qPhone').onclick=()=>$('phoneTop').click();
  const advanced=$('jotTop').onclick;
  $('qTools').onclick=()=>{exit();advanced();};
  $('jotTop').onclick=home;
  $('phoneDialog').addEventListener('close',refresh);
  $('libraryDialog').addEventListener('close',refresh);
  $('resultList').addEventListener('click',e=>{
    const button=e.target.closest('[data-notebook-actions]');
    if(!button)return;
    const result=state.results.find(r=>r.id===button.dataset.notebookActions);
    const doc=result&&state.documents.find(d=>d.id===result.documentId);
    const item=doc&&model.find(doc,result.startLine);
    if(item){e.stopImmediatePropagation();open(item);}
  },true);
  return {model,metadata,refresh,home,exit};
}
