 function normalize(text,unwrap=false){
  if(typeof text!=='string'||!/[<{\x60~]|&lt;/i.test(text))return text
  const html=/<(?:button|label|output|input|select|textarea|div|svg|script|style|html|body|canvas|section|article|main|details|span|p|!doctype)\b/i
  const active=/<script\b|\son(?:click|input|change|keydown|submit)\s*=|\sdata-toggle\b/i
  function decode(s){
   if(!/&lt;(?:script|div|button|html|!doctype)/i.test(s)||/<script\b/i.test(s))return s
   return s.replace(/&lt;/gi,'<').replace(/&gt;/gi,'>').replace(/&quot;/gi,'"').replace(/&#39;/gi,"'").replace(/&amp;/gi,'&')
  }
  const lines=text.replace(/\r\n?/g,'\n').split('\n'),out=[]
  const start=/^\s*(\x60{3,}|~{3,})\s*(.*)$/
  function fenceAt(i){
   const f=start.exec(lines[i]?.replace(/^[\u200b\ufeff]+/,'')||'')
   if(!f)return null
   let j=i+1
   while(j<lines.length){
    const end=lines[j].trim().replace(/[\u200b\ufeff]/g,'')
    if(end.startsWith(f[1])&&end.split(f[1][0]).join('')==='')break
    j++
   }
   return {lang:f[2].toLowerCase().replace(/^[{.]+/,'').split(/[\s}:,]/)[0],raw:lines.slice(i+1,j).join('\n'),end:j,closed:j<lines.length}
  }
  function emit(raw,lang){
   let marker=String.fromCharCode(96).repeat(3)
   while(raw.includes(marker))marker+=marker[0]
   out.push(marker+lang,raw,marker)
  }
  function kind(raw){
   if(!raw.trimStart().startsWith('{'))return ''
   try{root.ZhijingINP.validateSpec(raw.trim());return 'interactive'}catch{}
   return /"view"\s*:/.test(raw)&&/"(?:state|controls|version)"\s*:/.test(raw)?'interactive':''
  }
  for(let i=0;i<lines.length;i++){
   const block=fenceAt(i)
   if(block){
    let {lang,raw,end,closed}=block
    if(closed&&['md','markdown',''].includes(lang)&&/^(?:\s*)(?:\x60{3,}|~{3,})\s*(?:html|interactive|inp|json)/im.test(raw)&&(active.test(raw)||/"view"\s*:/.test(raw))){
     out.push(normalize(raw,true));i=end;continue
    }
    const value=decode(raw)
    if(html.test(value)&&(active.test(value)||/^(?:html|htm|interactive-html|xml|svg|xhtml|)$/.test(lang))){
     raw=value
     let merged=false
     if(closed&&!/<script\b/i.test(raw)){
      let k=end+1
      for(let count=0;count<2;count++){
       while(k<lines.length&&!lines[k].trim())k++
       const next=fenceAt(k)
       if(!next?.closed||!['css','js','javascript'].includes(next.lang))break
       const tag=next.lang==='css'?'style':'script'
       raw+='\n<'+tag+'>'+next.raw+'</'+tag+'>'
       end=next.end;k=end+1;merged=true
      }
     }
     if(active.test(raw)||merged||lang==='interactive-html'){
      emit(raw,'interactive-html');i=end;continue
     }
    }
    if(/^(html|htm|svg)$/.test(lang)&&/<(?:button|input|canvas)\b/i.test(value)&&!active.test(value)){
     emit(value,'interactive-html');i=end;continue
    }
    if(kind(value)){emit(value.trim(),'interactive');i=end;continue}
    if(/^(js|javascript|typescript|jsx|tsx|react)$/.test(lang)&&/querySelector|getElementById|addEventListener|useState\(/.test(raw)&&!out.slice(-3).some(t=>t.includes("交互提示"))){
     out.push('> 交互提示：检测到独立脚本。请同时提供 HTML 控件和脚本，React 组件需要转换成离线 HTML。','')
    }
    out.push(lines.slice(i,end+1).join('\n'));i=end;continue
   }
   const line=decode(lines[i])
   if(/^\s*</.test(line)&&html.test(line)){
    let k=i,script=false,found=false
    for(;k<lines.length&&k-i<6000;k++){
     const row=decode(lines[k])
     if(k>i&&!script&&(start.test(row)||/^#{1,6}\s/.test(row)))break
     if(/<script\b/i.test(row))script=true
     if(/<\/script\s*>/i.test(row)){
      found=true;script=false
      while(k+1<lines.length&&(/^\s*<\/(?:div|section|body|main|article|html)>/i.test(decode(lines[k+1]))||(!lines[k+1].trim()&&/^\s*<\//.test(decode(lines[k+2]||'')))))k++
      break
     }
    }
    const limit=found?k:k-1
    const raw=decode(lines.slice(i,limit+1).join('\n'))
    if(active.test(raw)){
     if(!found&&!script){
      let end=i
      while(end<limit&&lines[end+1].trim())end++
      emit(decode(lines.slice(i,end+1).join('\n')),'interactive-html');i=end
     }else{emit(raw,'interactive-html');i=limit}
     continue
    }
    if(limit>=i){out.push(lines.slice(i,limit+1).join('\n'));i=limit;continue}
   }
   if(/^\s*\{/.test(line)){
    let n=i,depth=0,str=false,escape=false
    for(;n<lines.length&&n-i<5000;n++){
     for(const c of lines[n]){
      if(escape){escape=false;continue}
      if(str&&c==='\\'){escape=true;continue}
      if(c==='"')str=!str
      if(!str)depth+=c==='{'?1:c==='}'?-1:0
     }
     if(depth<=0)break
    }
    const value=lines.slice(i,n+1).join('\n')
    if(kind(value)){emit(value.trim(),'interactive');i=n;continue}
    if(n>i&&depth>0){out.push(lines[i]);continue}
   }
   out.push(lines[i])
  }
  return out.join('\n')
 }
