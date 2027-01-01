from pathlib import Path
base=Path(__file__).parent
def add(h):
 if 'window.ZJLab=function' in h:return h
 def sub(a,b):
  nonlocal h
  assert a in h,a
  h=h.replace(a,b)
 src=(base/'vendor/vm.js').read_text()+'\n;'+(base/'shared/lab.js').read_text()
 assert '</script' not in src.lower()
 sub(' function normalize(text,unwrap=false){',r''' function normalize(text,unwrap=false){
  if(/<script\b/i.test(text)){
   const parts=text.replace(/\r\n?/g,'\n').split('\n')
   for(let n=0;n<parts.length;n++){
    const f=/^\s*(\x60{3,}|~{3,})\s*(\S*)/.exec(parts[n])
    if(f){
     let k=n+1
     while(k<parts.length&&!parts[k].trim().startsWith(f[1]))k++
     if(k<parts.length&&/^(html|interactive-html|interactive|htm|xml|text|plaintext|)$/i.test(f[2])&&/<script\b/i.test(parts.slice(n+1,k).join('\n'))){
      parts[n]=f[1]+'interactive-html';parts[k]=f[1]
     }
     n=k;continue
    }
    if(!/^\s*<(?:div|section|main|html|!doctype|style|article)\b/i.test(parts[n]))continue
    let k=n
    while(k<parts.length&&!/<\/script\s*>/i.test(parts[k])&&!/^\s*(?:\x60{3}|~{3}|#{1,6}\s)/.test(parts[k]))k++
    if(k>=parts.length||!/<\/script\s*>/i.test(parts[k]))continue
    while(k+1<parts.length&&/^\s*<\/(?:div|section|main|body|html|article)>/i.test(parts[k+1]))k++
    const marker='~'.repeat(4)
    parts[n]=marker+'interactive-html\n'+parts[n];parts[k]+='\n'+marker;n=k
   }
   text=parts.join('\n')
  }''')
 sub('const component = View.createBlock(block, {',"""const component = block.closed && block.language==='interactive-html' && components.length<Index.MAX_BLOCKS ? window.ZJLab(block.raw,components.length<2) : View.createBlock(block, {""")
 sub("if (block.language === 'interactive-html') { inert++; continue; }","if (block.language === 'interactive-html' && block.closed) { valid++; continue; }")
 sub("if(t&&/\\{|interactive/.test(t))","if(t&&/\\{|interactive|<script/i.test(t))")
 sub("if(!text||!/[{]|interactive/.test(text))","if(!text||!/[{]|interactive|<script/i.test(text))")
 sub('</head>','<script>'+src+'</script></head>')
 return h
