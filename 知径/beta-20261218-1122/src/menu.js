// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: deep-blue; icon-glyph: book;
async function ask(title, message, buttons, fields=[], cancel='返回') {
  const panel=new Alert();
  panel.title=title;
  panel.message=message;
  for(const hint of fields)panel.addTextField(hint,'');
  for(const label of buttons)panel.addAction(label);
  panel.addCancelAction(cancel);
  const action=await panel.presentAlert();
  return {action,values:action<0?[]:fields.map((_,i)=>panel.textFieldValue(i))};
}
async function note(title,message) {
  const panel=new Alert();
  panel.title=title;
  panel.message=message;
  panel.addAction('好');
  await panel.presentAlert();
}

async function choose(title,rows,label) {
  let start=0;
  while(rows.length) {
    const page=rows.slice(start,start+6);
    const actions=page.map(label);
    if(start+6<rows.length)actions.push('下一页');
    if(start)actions.push('上一页');
    const {action}=await ask(title,'共 '+rows.length+' 项 · 第 '+(start/6+1)+' 页',actions);
    if(action<0)return;
    if(action<page.length)return page[action];
    start+=actions[action]==='下一页'?6:-6;
  }
}
function loadBook() {
  const raw=read('notes.json');
  if(raw===null)return {raw,book:{format:'zhijing-backup',version:1,documents:[],preferences:{}}};
  const book=JSON.parse(raw).library;
  if(!book||book.version!==1||book.format!=='zhijing-backup')throw Error('笔记库格式无法识别，原文件已保留。');
  engine().ZhijingImports.validateDocuments(book.documents);
  return {raw,book};
}
function saveBook(before,documents) {
  engine().ZhijingImports.validateDocuments(documents);
  if(read('notes.json')!==before.raw)throw Error('其他窗口更改了笔记，未覆盖。请重新打开。');
  const library=Object.assign({},before.book,{documents});
  write('notes.json',JSON.stringify({library,undo:before.book}));
}
function newDoc(before,name,content) {
  name=name.trim()||('笔记-'+new Date().toISOString().replace(/[:.]/g,'-'));
  if(!/\.(md|markdown|txt)$/i.test(name))name+='.md';
  if(/[\x00-\x1f\\/:]/.test(name)||name.length>150)throw Error('请使用简短的文件名，去掉斜杠、冒号。');
  if(!content.trim())throw Error('内容为空，未写入。');
  const docs=before.book.documents;
  if(docs.some(d=>d.name===name))throw Error('已有同名笔记，未覆盖。请换一个名字。');
  const doc={id:'ios-'+UUID.string(),name,content,demo:false,updatedAt:Date.now()};
  saveBook(before,docs.concat([doc]));
}
async function createNote() {
  const before=loadBook();
  const {action,values}=await ask('新建笔记','长文可以先复制，再选「使用剪贴板正文」。默认用文件名作为 H3 标题。',['保存','使用剪贴板正文'],['文件名','正文']);
  if(action<0)return;
  const body=action===1?Pasteboard.pasteString():values[1];
  if(!body||!body.trim())return note('未保存','正文为空。');
  const heading=values[0].trim().replace(/\.(md|markdown|txt)$/i,'')||'笔记';
  newDoc(before,values[0],/^#{1,6}\s/m.test(body)?body:'### '+heading+'\n\n'+body);
  await note('已保存','在「我的笔记」中可以打开。');
}
async function appendBranch(before,doc) {
  const e=engine();
  let sections=e.MuluEngine.parseMarkdown(doc.content,doc.id).filter(s=>s.level>0&&s.level<6);
  if(!sections.length)return note('没有可用的父标题','请先在正文中添加 H1 到 H5 标题，例如 ### 学习。');
  const filter=await ask('选择父标题','留空可查看全部可用标题。',['查询'],['标题关键词','级别，例如 3']);
  if(filter.action<0)return;
  const [term,level]=filter.values.map(x=>x.trim().toLowerCase());
  sections=sections.filter(s=>(!level||String(s.level)===level.replace(/^h/,''))&&s.path.join(' / ').toLowerCase().includes(term));
  if(!sections.length)return note('没有匹配的标题','请尝试其他关键词。');
  const section=await choose(doc.name,sections,s=>'H'+s.level+' · '+(s.startLine+1)+'行 · '+s.title.slice(0,36));
  if(!section)return;
  const fields=['子标题','正文'];
  if(section.level<5)fields.push('可选：先建一层分组');
  const input=await ask('追加子标题',section.path.join(' / '),['追加','使用剪贴板正文追加'],fields);
  if(input.action<0)return;
  const [title,body,group]=input.values;
  const content=e.ZhijingSections.insertBranch(doc,section,group&&group.trim()||null,title,
    input.action===1?Pasteboard.pasteString()||'':body,e.MuluEngine).content;
  saveBook(before,before.book.documents.map(d=>d.id===doc.id?Object.assign({},doc,{content,updatedAt:Date.now()}):d));
  await note('追加成功',doc.name);
}
async function browse() {
  const before=loadBook();
  const docs=before.book.documents.filter(d=>!d.demo);
  if(!docs.length){
    const choice=await ask('我的笔记','还没有笔记，可以先记一条，或从安卓导入。',['新建笔记','手机互传']);
    if(choice.action===0)return createNote();
    if(choice.action===1)return syncNow();
    return;
  }
  let results=docs;
  if(docs.length>6) {
    const q=await ask('我的笔记','留空可查看全部文件。',['查找'],['文件名或正文']);
    if(q.action<0)return;
    results=docs.filter(d=>(d.name+'\n'+d.content).toLowerCase().includes(q.values[0].trim().toLowerCase()));
  }
  if(!results.length)return note('无匹配笔记','请换一个关键词。');
  const doc=await choose('我的笔记',results,d=>d.name.slice(0,64));
  if(!doc)return;
  let start=0;
  while(true){
    let end=Math.min(start+520,doc.content.length);
    if(end<doc.content.length&&/[\ud800-\udbff]/.test(doc.content[end-1]))end--;
    const actions=[];
    if(end<doc.content.length)actions.push('下一页');
    if(start)actions.push('上一页');
    actions.push('复制全文');
    if(!/<!-- zhijing-jot:/.test(doc.content))actions.push('追加子标题');
    const choice=await ask(doc.name,doc.content.slice(start,end)||'空笔记',actions);
    const selected=actions[choice.action];
    if(!selected)return;
    if(selected==='下一页')start=end;
    if(selected==='上一页'){start=Math.max(0,start-520);if(/[\udc00-\udfff]/.test(doc.content[start]))start--;}
    if(selected==='复制全文'){Pasteboard.copyString(doc.content);return note('已复制',doc.name);}
    if(selected==='追加子标题')return appendBranch(before,doc);
  }
}
async function importNote() {
  const path=await DocumentPicker.openFile();
  if(!path)return;
  await fm.downloadFileFromiCloud(path);
  const name=fm.fileName(path,true);
  if(!/\.(md|markdown|txt)$/i.test(name))throw Error('请选择 Markdown 或 TXT 文件。');
  newDoc(loadBook(),name,fm.readString(path));
  await note('已导入',name);
}
async function syncNow() {
  const before=loadBook();
  const input=await ask('手机互传','在安卓创建配对码，粘贴整段 ZJM1 配对码。两端将共享全部笔记，开始后请立即在安卓端允许。',['开始双向同步'],['ZJM1@…']);
  if(input.action<0)return;
  const core=engine().ZhijingPeers;
  const pair=core.parse(input.values[0].trim());
  const docs=before.book.documents;
  let report;
  const api={
    history:core.memory(await dispatch({method:'peer.load',params:{}})),
    snapshot(){return docs;},progress(){},
    async commit(view,change){
      if(read('notes.json')!==before.raw)throw Error('同步期间笔记发生变化，请重新配对。');
      if(change.changed)saveBook(before,change.next);
    },
    async save(value){await dispatch({method:'peer.save',params:{value}});},
    complete(stats){report=stats;}
  };
  await core.join(pair,api,packet=>exchange({host:pair.host,port:pair.port,packet},'peer.post'));
  await note('双向同步完成','本机更新 '+report.changed+' 份，对方更新 '+report.other+' 份。'+(report.conflicts?'请检查「冲突副本」。':''));
}

async function main(){
  while(true){
    const {action}=await ask('知径直开 · 测试版','__BUILD__  ·  本机笔记',['我的笔记','新建笔记','手机互传','导入 MD / TXT','导出备份','打开完整版'],[],'退出');
    if(action<0)return;
    try{
      if(!fm){
        fm=FileManager.local();
        home=fm.joinPath(fm.libraryDirectory(),'Zhijing-Mobile-v1');
      }
      if(!fm.fileExists(home))fm.createDirectory(home,true);
      if(action===0)await browse();
      if(action===1)await createNote();
      if(action===2)await syncNow();
      if(action===3)await importNote();
      if(action===4)await DocumentPicker.exportString(JSON.stringify(loadBook().book),'知径备份-'+Date.now()+'.json');
      if(action===5)await fullView();
    }catch(error){await note('知径 · 操作未完成',String(error.message||error).slice(0,250));}
  }
}
