from pathlib import Path
def add(h):
 if 'function installTree()' in h:return h
 def replace(a,b):
  nonlocal h
  assert a in h,a
  h=h.replace(a,b,1)
 d=Path(__file__).parent/'shared'
 replace('</script></head>','</script><style>'+(d/'tree.css').read_text()+'</style></head>')
 if 'case \'storage.load\': return portable(load);' in h:
  replace('library = Imports.restoreBackup(value.library);','library = Imports.restoreBackup(value.library);root.zjLocalPaper=value.localPaper||null;')
  replace('content:JSON.stringify({library:snapshot(next.documents','content:JSON.stringify({localPaper:root.zjLocalPaper,library:snapshot(next.documents')
  replace("case 'storage.load': return portable(load);","""case 'storage.load': return portable(load);
      case 'paper.save': return portable(async()=>{
        const before=root.zjLocalPaper;
        root.zjLocalPaper=params.value;
        try{await save(library,undo);return true}catch(e){root.zjLocalPaper=before;throw e}
      });""")
 replace("if (previous && !$(previous)?.open) showDialog(previous);","if(previous==='forest')window.zjTreeReturn();else if (previous && !$(previous)?.open) showDialog(previous);")
 replace("searchGeneration++;state.documents=documents;","searchGeneration++;state.documents=documents;window.refreshTree?.();")
 replace('  const ready=init().catch', (d/'tree.js').read_text()+'\n  const ready=init().then(installTree).catch')
 return h
