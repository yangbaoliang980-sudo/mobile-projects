from pathlib import Path
def add(h):
 if 'function showArticle(doc,result)' in h:return h
 d=Path(__file__).parent/'shared'
 def sub(a,b):
  nonlocal h
  if a not in h:raise ValueError(a[:100])
  h=h.replace(a,b,1)
 sub("    $('readerCopySection').before(jump)","    jump.id='articleTree';document.querySelector('#readerContent .reader-toolbar').append(jump)")
 sub('  function updateReader() {',(d/'article.js').read_text()+'\n  function updateReader() {')
 sub('    renderOutline(doc);','    showArticle(doc,result);')
 sub("const folded=window.ZhijingSections.prioritize($('markdownBody'),{section:result.level>0});","const folded=false;")
 sub('restorePosition:!folded','restorePosition:!state.directRead')
 h=h.replace('root.ZhijingSections.prioritize(preview);','').replace('root.ZhijingSections.prioritize(preview,{legacy:false});','')
 sub("const jump=button('笔记树',()=>open(false)","const jump=button('笔记树',()=>sticky()?leave():open(false)")
 sub('<style>.ft-tools{','<style>'+(d/'article.css').read_text()+'\n.ft-tools{')
 a=h.index('(function(){\nconst prelude=String.raw')
 b=h.index('</script>',a)
 return h[:a]+(d/'lab.js').read_text()+h[b:]
