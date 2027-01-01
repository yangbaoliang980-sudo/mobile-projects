from pathlib import Path
def upgrade(h):
 def sub(a,b):
  nonlocal h
  if a not in h:raise Exception(a[:75])
  h=h.replace(a,b)
 src=(Path(__file__).parent/'shared/paste.js').read_text()
 sub('    function render(container, markdown, options = {}) {',src+'\n    function render(container, markdown, options = {}) {\n      markdown=root.zjPaste.normalize(markdown);')
 sub('      const source = doc?.content === undefined ? markdown : doc.content;', '      const source = doc?.content === undefined ? markdown : root.zjPaste.normalize(doc.content);')
 sub('pasteAnswer.hidden = !flow?.readClipboard;',"""pasteAnswer.hidden=false;
      pasteAnswer.textContent='粘贴交互 / 正文';""")
 sub('if (flow?.readClipboard) pasteAnswer.focus();',"""if(flow?.sectionEdit){ input.focus();input.setSelectionRange(input.value.length,input.value.length);input.scrollTop=0; }
      else if (flow?.readClipboard) pasteAnswer.focus();""")
 start=h.index('    function normalizePastedSource(text) {')
 end=h.index('    pasteAnswer.onclick',start)
 h=h[:start]+"""    function sharedPaste(event){
      const text=event.clipboardData?.getData('text/plain');
      if(!text||!/[{]|interactive/.test(text))return;
      event.preventDefault();root.zjPaste.insert(input,text);
    }

"""+h[end:]
 sub('const text = await flow.readClipboard();','const text = await (flow?.readClipboard||root.zjPaste.read)();')
 start=h.index('        if (input.value.trim()) input.setRangeText(text')
 end=h.index('      } catch (error)',start)
 h=h[:start]+"""        root.zjPaste.insert(input,text);
        status.textContent='已粘贴，点预览查看效果。';
"""+h[end:]
 sub("title:'编辑本节', hint:", "sectionEdit:true,title:'编辑本节 · '+section.title, hint:")
 sub("seed:Sections.ownMarkdown(section)", "seed:root.zjPaste.normalize(Sections.ownMarkdown(section))")
 sub("    function editSection(item) {","""    function editSection(item) {
      if(root.ZhijingJotFormat.isDraft(item.doc)){
        const {doc,section}=item;
        const rec=root.ZhijingJotFormat.records(doc).find(r=>r.start+1===section.startLine);
        if(!rec)return api.toast('请选择具体随记标题');
        const lines=doc.content.split(/\\r?\\n/);
        const first=rec.start+3;
        const body=first+Number(/^> 随记状态 · /.test(lines[first+1]||'' )&& !lines[first].trim())*2;
        const from=/^> 随记状态 · /.test(lines[body]||'')?body+1:body;
        if(lines.slice(first,from).some(l=>l.includes('已废弃')))return api.toast('请先恢复已废弃随记');
        interactive.openEditor(null,{sectionEdit:true,title:'编辑随记 · '+rec.title,hint:'编辑回答，保留随记时间和状态。',lockName:doc.name,
          seed:root.zjPaste.normalize(lines.slice(from,rec.end).join('\\n').trim()),initialMode:'source',saveLabel:'保存回答',
          store:(_,text)=>{
            if(text.includes('<!-- zhijing-jot:'))throw Error('回答不能包含随记边界标记');
            const revised=[...lines.slice(0,from),'',text.trim(),'',...lines.slice(rec.end)].join(doc.content.includes('\\r\\n')?'\\r\\n':'\\n');
            return change(item,'branch',revised);
          },openSaved:d=>api.readDocument(d.id,'edited-section',section.startLine)});
        return;
      }""")
 h=h.replace('if(root.ZhijingJotFormat.isDraft(item.doc))return root.ZhijingEditJot(item.doc,item.section.startLine);','')
 h=h.replace('return doc && result.level>0 && !state.readOnly && !root.ZhijingJotFormat.isDraft(doc);','return doc && result.level>0 && !state.readOnly;')
 h=h.replace('&&!window.ZhijingJotFormat.isDraft(state.documents.find(d=>d.id===result.documentId))','').replace('||!result.level||window.ZhijingJotFormat.isDraft(doc);','||!result.level;')
 sub('    notebook.reader(result);',"""    notebook.reader(result);
    if(!state.readOnly){
      const sections=sectionsFor(doc).filter(s=>s.level>0&&s.startLine>=result.startLine&&s.startLine<result.endLine);
      const drafts=window.ZhijingJotFormat.isDraft(doc)?new Set(window.ZhijingJotFormat.records(doc).map(r=>r.start+1)):null;
      const heads=$('markdownBody').querySelectorAll('h1,h2,h3,h4,h5,h6');
      let cursor=0;
      for(const head of heads){
        if(head.closest('.inp-block,blockquote,li'))continue;
        const s=sections[cursor];
        if(!s||head.tagName!=='H'+s.level)continue;
        cursor++;
        if(drafts&&!drafts.has(s.startLine))continue;
        const button=document.createElement('button');
        button.type='button';button.className='inp-button zj-edit-here';button.textContent='编辑正文';
        button.onclick=()=>{if(!state.readOnly)notebook.editHere(s)};
        head.after(button);
      }
    }""")
 sub('return { reader(result) {',"""return { editHere(result){const item=context(result);if(item?.section)editSection(item);else api.toast('请重新打开章节')},reader(result) {""")
 sub("if(!s||head.tagName!=='H'+s.level)continue;", """if(!s||head.tagName!=='H'+s.level)continue;
        const clean=t=>t.replace(/[\\s*_~\\x60]/g,'');
        if(clean(s.title)!==clean(head.textContent)){cursor++;continue;}""")
 sub('</head>','<style>.zj-edit-here{margin:0 0 10px;color:var(--reader-link);min-height:36px}.edit-hit{white-space:nowrap}</style></head>')
 sub('document.addEventListener(\'DOMContentLoaded\',()=>{\n  for(const id', "setTimeout(()=>{\n  for(const id")
 sub("resolution.error = '组件 ID 重复：' + resolution.spec.id;\n            delete resolution.spec;", "resolution.spec={...resolution.spec,remember:false};")
 return h
