from pathlib import Path
HERE=Path(__file__).resolve().parent
def read(n):return (HERE/'shared'/n).read_text()

def page(html):
    def patch(a,b):
        nonlocal html
        if html.count(a)!=1: raise ValueError((a[:70],html.count(a)))
        html=html.replace(a,b)
    def section(a,b,body):
        nonlocal html
        start=html.index(a)
        end=html.index(b,start)
        html=html[:start]+body+html[end:]
    if 'window.readZhijingCode=async' in html:
        patch("    const saved = await invoke('library.read');", """    const initial=await invoke('library.read');
    const combined=initial!==null&&typeof initial==='object'&&Object.hasOwn(initial,'notes');
    if(combined)root.ZJScriptable.peerHistory=initial.peers;
    const saved=combined?initial.notes:initial;""")
    patch('</head>','<style>'+read('quick.css')+'</style></head>')
    patch('<div class="app-shell">',read('quick.html')+'\n<div class="app-shell">')
    patch('<body>','<body class="q-active">')
    patch('  const ready=init().catch','  const capture=installCapture({$,state,createId,libraryWrite,persistDocuments,setLibrary,renderResults,toast,escape,engine:MuluEngine});\n  const ready=init().catch')
    patch('  window.ZhijingPeerUI.install({',read('entries.js')+'\n'+read('quick.js')+'\n  window.ZhijingPeerUI.install({')
    patch('migration.ready();','migration.ready();capture.refresh();')
    patch('state.documents=documents;state.selectedDocuments.clear();','state.documents=documents;capture.refresh();state.selectedDocuments.clear();')
    patch('receiveLibrary(next){state.documents=next;', 'receiveLibrary(next){state.documents=next;capture.refresh();')
    patch('function readDocument(id,sectionId,startLine,origin){','function readDocument(id,sectionId,startLine,origin){capture.exit();')
    patch('state.results=window.ZhijingSections.searchTopics(results,state.documents,MuluEngine,options);','state.results=capture.model.rank(window.ZhijingSections.searchTopics(results,state.documents,MuluEngine,options),state.documents);')
    patch("highlight(result.title,result.matches)+'</h3></button>", "highlight(result.title,result.matches)+'</h3>'+capture.metadata(state.documents.find(d=>d.id===result.documentId),result.startLine)+'</button>")
    patch("    $('readerFile').textContent=doc?.name", """    let tag=$('qReadStatus');
    if(!tag){tag=document.createElement('div');tag.id='qReadStatus';$('readerPath').after(tag);}
    tag.innerHTML=capture.metadata(doc,result.startLine);
    $('readerFile').textContent=doc?.name""")
    patch("    const heading = Array.from((title.trim() || firstLine || '随记').replace(/\\s+/gu, ' ')).slice(0, 80).join('').replace(/[ \\t]*#+$/, '').trim() || '随记';", """    const heading = (title.trim() || Array.from(firstLine).slice(0,80).join('') || '随记').replace(/\\s+/gu,' ');""")
    # Preserve creation times through validation, save/restore, and mobile transfer.
    patch("copy.updatedAt=doc.updatedAt;var attached=", "copy.updatedAt=doc.updatedAt;if(Number.isFinite(doc.createdAt)&&doc.createdAt>0)copy.createdAt=doc.createdAt;var attached=")
    patch("  async function persistDocuments(next, options={}) {","""  async function persistDocuments(next, options={}) {
    if(!options.restore){
      const known=new Map(state.documents.map(d=>[d.id,d]));
      for(const doc of next){
        const prior=known.get(doc.id);
        if(!doc.demo&&!doc.createdAt&&(!prior||prior.createdAt))doc.createdAt=prior?.createdAt||Date.now();
      }
    }""")
    # Old batch operations keep their user interface, but archive instead of erasing entries.
    patch("    const dialog = $('jotDialog'),", "    const journal=window.ZhijingCaptureModel;\n    const dialog = $('jotDialog'),")
    patch('  const jot=window.ZhijingJot.create','  window.ZhijingCaptureModel=jotModel(window.ZhijingJotFormat);\n  const jot=window.ZhijingJot.create')
    patch('const { doc, alreadyPresent, count } = change(previous);','const { doc, alreadyPresent, count, organized } = change(previous);')
    patch('        root.ZhijingImports.validateDocuments(next);\n        await api.persistDocuments(next, { importUpdate: true });\n        return { doc, next, lastImportAt:', '''        if(organized?.length){
          const at=next.findIndex(d=>d.id===pending?.id);
          if(at<0)throw Error('找不到源随记，未保存。');
          const source=next[at];
          next[at]=journal.update(source,journal.entries(source).filter(e=>organized.includes(e.id)).map(e=>({...e,stage:1,changed:journal.now(),target:doc.name})));
        }
        root.ZhijingImports.validateDocuments(next);
        await api.persistDocuments(next, { importUpdate: true });
        return { doc, next, lastImportAt:''')
    patch("      if (!chosen.size) return;", "      if (!chosen.size||!confirm('确认将所选随记标为已废弃？仍可搜索和恢复。')) return;")
    patch('const { content, removed } = Format.removeEntries(draft, chosen);',"""const rows=journal.entries(draft).filter(e=>chosen.has(e.id)&&e.stage!==2);
          const removed=rows.length;
          const {content}=journal.update(draft,rows.map(e=>({...e,stage:2,changed:journal.now()})));""")
    section('          finished = { batch, note };', '        },\n      });',"""          api.toast('已保存到「'+note.name+'」，对应随记已标为已润色。');
""")
    html=html.replace('清除所选','废弃所选').replace('清空此草稿','废弃全部').replace('已清除 ', '已废弃 ').replace('这些随记已清除','这些随记已废弃')
    patch("const revised = mode === 'note' ? null :", "const revised = mode === 'note' ? (root.ZhijingJotFormat.isDraft(doc)?root.ZhijingCaptureModel.discard(doc):null) :")
    patch("$('noteDeleteDescription').textContent = instructions[mode] +", "$('noteDeleteDescription').textContent = root.ZhijingJotFormat.isDraft(item.doc)?'将全部随记标为已废弃，仍可搜索和恢复。':instructions[mode] +")
    section("  $('deleteSelected').onclick=", "  $('restoreDemo').onclick=", """  $('deleteSelected').onclick=()=>{
    const count=state.documents.filter(d=>state.selectedDocuments.has(d.id)&&window.ZhijingJotFormat.isDraft(d)).length;
    $('deleteDescription').textContent='选中 '+state.selectedDocuments.size+' 份。'+(count?count+' 份随记草稿仅标为已废弃，仍可搜索。':'')+'普通文件将从本机移除。';
    showDialog('confirmDialog');
  };
  $('confirmDelete').onclick=()=>libraryWrite(async()=>{
    const next=state.documents.flatMap(d=>!state.selectedDocuments.has(d.id)?[d]:window.ZhijingJotFormat.isDraft(d)?[capture.model.discard(d)]:[]);
    const deleted=state.documents.length-next.length;
    await persistDocuments(next,{importUpdate:true});state.undoAvailable=true;setLibrary(next);closeDialog('confirmDialog');extras?.counters({removed:deleted});renderLibrary();toast('处理完成，已废弃的随记可在随记页恢复。');
  }).catch(error=>toast(error.message,6500));
""")
    section('    function keepArrangement() {','    function open() {','')
    section("    $('jotKeepEntries').onclick", "    $('jotOpenDraft').onclick",'')
    section('<dialog id="jotFinishDialog"', '<dialog class="modal jot-dialog" id="phoneDialog"', '')
    patch('pending, finished, cleanupBusy = false;', 'pending;')
    patch("if (!body.value.trim()) { showStatus('先写下要追加的内容。'", "if (!title.value.trim()&&!body.value.trim()) { showStatus('请写标题或内容。'")
    patch("Format.entry({ ...data, date: new Date() })", """(data.title.trim()?journal.block({...data,stage:0,timestamp:journal.now(),changed:journal.now()}):Format.entry({ ...data, date: new Date() }))""")
    patch("const value = item.body.replace(/\\s+/gu, ' ');", """const row=journal.find(active,item.start);
          const value = (row?.body||'').replace(/\\s+/gu, ' ');
          if(row){
            const badge=document.createElement('span');
            badge.className='q-badge';badge.dataset.stage=row.stage;
            badge.textContent=journal.labels[row.stage]+' '+row.changed.slice(0,19);
            description.append(badge);
          }""")
    patch("api.toast('已删除，可撤销最近更新。');","api.toast(root.ZhijingJotFormat.isDraft(item.doc)?'随记已废弃，仍可搜索和恢复。':'已删除，可撤销最近更新。');")
    patch("group.disabled ? null : group.value, $('branchTitle').value, $('branchBody').value, engine);", """group.disabled ? null : group.value, $('branchTitle').value,
          '> 添加时间 '+root.ZhijingCaptureModel.now()+($('branchBody').value.trim()?'\\n\\n'+$('branchBody').value:''), engine);""")
    patch("<small>打开全文与目录'+", """<small>'+(doc.createdAt?'添加 '+esc(window.ZhijingJotFormat.timestamp(new Date(doc.createdAt)).slice(0,19)):doc.updatedAt?'更新 '+esc(window.ZhijingJotFormat.timestamp(new Date(doc.updatedAt)).slice(0,19)):'添加时间未记录')+' · 打开全文与目录'+""")
    patch('    function editSection(item) {', """    function quickEdit(result){
      const item=context(result);
      if(!item?.section)return api.toast('章节已变化，请重新检索。');
      if(root.ZhijingJotFormat.isDraft(item.doc))return root.ZhijingEditJot(item.doc,item.section.startLine);
      editSection(item);
    }
    $('editCurrentSection').onclick=()=>quickEdit(api.readerResult());
    $('resultList').addEventListener('click',event=>{
      const button=event.target.closest('[data-edit-hit]');
      if(button)quickEdit(state.results.find(r=>r.id===button.dataset.editHit));
    });
    function editSection(item) {""")
    patch('  function open(item){',"""  window.ZhijingEditJot=(doc,line)=>{
    const entry=model.find(doc,line);
    if(entry)open(entry);else toast('请从随记首页选择具体条目。');
  };
  function open(item){""")
    patch('<button type="button" class="inp-button" id="readerNoteActions">','<button type="button" class="inp-button" id="editCurrentSection">编辑本节</button><button type="button" class="inp-button" id="readerNoteActions">')
    patch("    notebook.reader(result);","    notebook.reader(result);$('editCurrentSection').hidden=state.readOnly||!(result.level>0);")
    patch('</button><button type="button" class="result-row-actions" data-notebook-actions=',"""</button>'+(result.level>0&&!state.readOnly?'<button class="edit-hit" type="button" data-edit-hit="'+id+'">编辑</button>':'')+'<button type="button" class="result-row-actions" data-notebook-actions=""")
    return html

def menu(src,html):
    start=html.index("  const DEFAULT_NAME = '随记草稿.md';")
    end=html.index("  if (typeof module === 'object' && module.exports) module.exports = api;",start)
    model="function menuFormat(){\n"+html[start:end]+"  return api;\n}\n"+read('entries.js')
    src=src[:src.index('async function jot()')]+model+read('menu.js')+src[src.index('async function search()'):]
    return src.replace('const matches=engine().MuluEngine.searchDocuments','const found=engine().MuluEngine.searchDocuments').replace('  if(!matches.length)', '  const matches=journal.rank(found,docs);\n  if(!matches.length)')
