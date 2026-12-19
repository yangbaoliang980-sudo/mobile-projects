// Keep the first screen independent of file providers, networking and WebView.
const actions=[
  ['章节检索','按标题或正文找章节','magnifyingglass',search],
  ['我的笔记','查看文件、复制或追加子标题','book',browse],
  ['随记','按时间写入「苹果随记.md」','square.and.pencil',jot],
  ['手机互传','输入安卓配对码，双向同步','arrow.left.arrow.right',syncNow],
  ['新建笔记','创建 Markdown 文件','doc.badge.plus',createNote],
  ['导入 MD / TXT','从「文件」选择笔记','square.and.arrow.down',importNote],
  ['导出备份','保存本机笔记库副本','square.and.arrow.up',backup],
  ['安卓风格界面','完整编辑、二维码和 Windows 同步','rectangle.on.rectangle',fullView]
];

async function homeScreen(){
  const list=new UITable();
  list.showSeparators=true;
  const heading=new UITableRow();
  heading.height=76;
  const title=heading.addText('知径','本机笔记   ·   测试版 __BUILD__');
  title.titleFont=Font.boldSystemFont(26);
  title.titleColor=Color.dynamic(new Color('#1558ac'),new Color('#86bfff'));
  list.addRow(heading);
  let picked=-1;
  actions.forEach(([label,subtitle,symbol],index)=>{
    const row=new UITableRow();
    row.height=67;
    row.cellSpacing=12;
    const icon=SFSymbol.named(symbol);
    if(icon)row.addImage(icon.image).widthWeight=12;
    const text=row.addText(label,subtitle);
    text.widthWeight=80;
    text.titleFont=Font.semiboldSystemFont(17);
    text.subtitleFont=Font.systemFont(13);
    row.addText('›').widthWeight=8;
    row.dismissOnSelect=true;
    row.onSelect=()=>{picked=index;};
    list.addRow(row);
  });
  await list.present(false);
  return picked;
}

async function backup(){
  await DocumentPicker.exportString(JSON.stringify(loadBook().book),'知径备份-'+Date.now()+'.json');
}

async function jot(){
  const before=loadBook();
  const name='苹果随记.md';
  const form=await ask('随记','按时间追加到「'+name+'」，已有内容会保留。',['保存','使用剪贴板正文'],['写点什么…']);
  if(form.action<0)return;
  const body=form.action===0?form.values[0]:Pasteboard.pasteString();
  if(!body||!body.trim())return note('未保存','正文为空。');
  const now=new Date();
  const local=new Date(now.getTime()-now.getTimezoneOffset()*60000);
  const entry='### '+local.toISOString().slice(0,19).replace('T',' ')+'\n\n'+body;
  const docs=before.book.documents;
  const doc=docs.find(d=>d.name===name);
  if(!doc)newDoc(before,name,entry);
  else {
    if(doc.demo||doc.content.includes('<!-- zhijing-jot:'))throw Error('同名文件是特殊笔记，请先改名。');
    const content=doc.content+'\n\n'+entry;
    saveBook(before,docs.map(d=>d===doc?Object.assign({},d,{content,updatedAt:Date.now()}):d));
  }
  await note('随记已保存',name);
}

async function search(){
  const form=await ask('章节检索','可输入多个关键词。级别留空可查全部。',['标题和正文','只查标题'],['关键词','标题级别，例如 H3']);
  if(form.action<0)return;
  const query=form.values[0].trim();
  const level=form.values[1].trim().replace(/^h/i,'')||'all';
  if(!query||query.length>200||!(level==='all'||/^[1-6]$/.test(level)))return note('请检查检索条件','关键词限 1 至 200 字，标题级别可填 1 到 6。');
  const before=loadBook();
  const docs=before.book.documents.filter(d=>!d.demo);
  const matches=engine().MuluEngine.searchDocuments(docs,{query,level,scope:form.action?'title':'all',includeChildren:level!=='all'});
  if(!matches.length)return note('没有匹配章节','请换个关键词或清空级别。');
  while(true){
    const section=await choose('匹配章节',matches,s=>s.documentName+' · '+s.path.join(' / ').slice(-48)+' · '+(s.startLine+1)+'行');
    if(!section)return;
    const doc=docs.find(d=>d.id===section.documentId);
    const buttons=['阅读本节','复制本节'];
    if(section.level>0&&section.level<6&&!doc.content.includes('<!-- zhijing-jot:'))buttons.push('追加子标题');
    const op=await ask(section.path.join(' / '),section.excerpt||doc.name,buttons);
    if(op.action===0)await QuickLook.present(section.markdown);
    if(op.action===1){Pasteboard.copyString(section.markdown);return note('已复制',section.title);}
    if(op.action===2)return addUnder(before,doc,section);
  }
}

async function run(){
  let simple=typeof UITable==='undefined';
  while(true){
    let selected;
    if(!simple){
      try{selected=await homeScreen();}
      catch(_){simple=true;}
    }
    if(simple)selected=(await ask('知径 · 测试版','__BUILD__',actions.map(item=>item[0]),[],'退出')).action;
    if(selected<0)return;
    try{
      if(!fm){
        fm=FileManager.local();
        home=fm.joinPath(fm.libraryDirectory(),'Zhijing-Mobile-v1');
      }
      if(!fm.fileExists(home))fm.createDirectory(home,true);
      await actions[selected][3]();
    }catch(e){await note('知径 · 操作未完成',String(e.message||e).slice(0,240));}
  }
}
await run();
Script.complete();
