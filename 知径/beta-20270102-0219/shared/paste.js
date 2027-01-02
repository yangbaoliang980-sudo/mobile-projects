(function(root){
 const fence=String.fromCharCode(96).repeat(3)
 function normalize(text,unwrap=false){
  if(!text.includes('{'))return text
  const wrapped=/^(\x60{3,}|~{3,})[ \t]*(?:markdown|md)[ \t]*\r?\n([\s\S]*)\r?\n\1$/i.exec(text.trim())
  if(wrapped && (unwrap||wrapped[1].length>3&&/\x60{3}interactive/i.test(wrapped[2])))text=wrapped[2]
  const lines=text.split(/\r?\n/)
  let changed=false
  function valid(raw){
   try {root.ZhijingINP.validateSpec(raw.trim());return true}catch{return false}
  }
  for(let i=0;i<lines.length;i++){
   const m=/^\s*(\x60{3,}|~{3,})[ \t]*(.*)$/.exec(lines[i])
   if(m){
    let j=i+1
    for(;j<lines.length;j++){
     const close=lines[j].trim()
     if(close.startsWith(m[1])&&[...close].every(c=>c===m[1][0]))break
    }
    if(j<lines.length&&/^(?:json|javascript|js|text|plaintext|markdown|md|interactive|inp)?$/i.test(m[2].trim())&&valid(lines.slice(i+1,j).join('\n'))){
     lines[i]=m[1]+'interactive';lines[j]=m[1];changed=true
    }
    i=j;continue
   }
   if(!/^\s*\{/.test(lines[i]))continue
   let j=i
   if(lines[i].trim()==='{'||!lines[i].trim().endsWith('}')){
    const indent=lines[i].match(/^\s*/)[0];j++
    while(j<lines.length&&j-i<5000&&lines[j].trimEnd()!==indent+'}')j++
   }
   if(j>=lines.length)continue
   const raw=lines.slice(i,j+1).join('\n')
   if(valid(raw)){
    lines[i]=fence+'interactive\n'+lines[i];lines[j]+='\n'+fence;changed=true;i=j
   }
  }
  return changed?lines.join('\n'):text
 }
 function insert(input,text){
  const s=input.selectionStart,e=input.selectionEnd
  const left=input.value.slice(0,s),right=input.value.slice(e)
  const inside=root.ZhijingINPIndex.scanFences(left).blocks.some(b=>!b.closed)
  let value=inside?text:normalize(text,true)
  if(!inside&&/^\s*(?:\x60{3,}|~{3,})(?:interactive|inp)/i.test(value)){
   value=(left&&!left.endsWith('\n')?'\n':'')+value.trim()+(right&&!right.startsWith('\n')?'\n':'')
  }
  input.setRangeText(value,s,e,'end')
  input.dispatchEvent(new Event('input',{bubbles:true}))
 }
 async function read(){
  if(root.ZhijingBridge?.native)return root.ZhijingBridge.request('notes.paste')
  return navigator.clipboard.readText()
 }
 root.zjPaste={normalize,insert,read}
 document.addEventListener('DOMContentLoaded',()=>{
  for(const id of ['qBody','qAnswer','branchBody','jotBody']){
   const el=document.getElementById(id)
   if(!el)continue
   el.addEventListener('paste',e=>{
    const t=e.clipboardData?.getData('text/plain')
    if(t&&/\{|interactive/.test(t)){e.preventDefault();insert(el,t)}
   })
   const btn=document.createElement('button')
   btn.type='button';btn.className='inp-button';btn.textContent='粘贴交互'
   btn.onclick=async e=>{
    e.preventDefault()
    try{const t=await read();if(!t)throw Error();if(!el.readOnly&&el.isConnected&&el.getClientRects().length)insert(el,t)}
    catch{el.focus();btn.textContent='请长按粘贴或按 Ctrl+V'}
   }
   el.after(btn)
   const preview=document.createElement('details')
   const summary=document.createElement('summary'),pane=document.createElement('div')
   summary.textContent='预览交互'
   preview.append(summary,pane);btn.after(preview)
   function refresh(){
    preview.hidden=!el.value.includes('{')
    if(preview.open){preview.open=false;unmount(pane);pane.replaceChildren()}
   }
   el.addEventListener('input',refresh)
   el.closest('dialog')?.addEventListener('close',refresh)
   if(id!=='qBody')refresh();else el.closest('dialog')?.addEventListener('close',()=>{preview.hidden=false})
   preview.ontoggle=()=>{
    unmount(pane);pane.replaceChildren()
    if(preview.open)render(pane,el.value,{isPreview:true})
   }
  }
 })
})(window)
