const journal=jotModel(menuFormat());
async function jot(first=false){
  const form=await ask('知径 · 随记','只写标题也可以。',['保存','查看随记',...(first?['更多功能']:[])],['问题或标题','回答或自己的理解（选填）'],first?'退出':'返回');
  if(form.action<0)return false;
  if(form.action===2)return true;
  if(!fm){fm=FileManager.local();home=fm.joinPath(fm.libraryDirectory(),'Zhijing-Mobile-v1');}
  if(!fm.fileExists(home))fm.createDirectory(home,true);
  const before=loadBook(),docs=before.book.documents;
  if(form.action===0){
    const next=journal.add(docs,'iPhone',form.values[0],form.values[1],()=>UUID.string());
    saveBook(before,next);
    await note('随记已保存','🟡 未润色');
  }else{
    const rows=docs.flatMap(d=>journal.entries(d)).reverse().sort((a,b)=>Number(a.stage===2)-Number(b.stage===2)||b.timestamp.localeCompare(a.timestamp));
    if(!rows.length)return note('还没有随记','可以只写标题。');
    const row=await choose('随记',rows,e=>['🟡','🟢','🔴'][e.stage]+' '+e.title);
    if(!row)return;
    const op=await ask(row.title,'添加 '+row.timestamp+'\n'+journal.labels[row.stage]+' '+row.changed+'\n\n'+row.body,[row.stage===2?'恢复':'废弃','复制']);
    if(op.action===1)Pasteboard.copyString([row.title,row.body].filter(Boolean).join('\n'));
    if(op.action!==0)return;
    if(row.stage!==2&&(await ask('确认废弃？','仍可搜索和恢复。',['确认废弃'])).action!==0)return;
    const item={...row,stage:row.stage===2?(row.target?1:0):2,changed:journal.now()};
    saveBook(before,docs.map(d=>d===row.doc?journal.update(d,[item]):d));
    await note(row.title,journal.labels[item.stage]);
  }
  return first;
}
