const {chromium,webkit}=require('playwright'),fs=require('fs'),assert=require('node:assert/strict')
const lab='<section><button data-toggle="panel" id="reset"><span>显示</span></button><output id="panel">关</output></section>'
const script=`document.addEventListener('click',e=>{const b=e.target.closest('[data-toggle]');if(!b)return;const x=document.getElementById(b.dataset.toggle);x.textContent='开';b.dataset.state='done'})`
const raw=lab+'\n<script>'+script+'</script>'
const fence=(s,lang='html')=>'```'+lang+'\n'+s+'\n```'
async function test(b){
 const p=await b.newPage()
 await p.setContent('<!DOCTYPE html><body></body>')
 for(const file of ['vendor/vm.js','shared/lab.js'])await p.addScriptTag({content:fs.readFileSync(file,'utf8')})
 await p.addScriptTag({content:'(function(root){'+fs.readFileSync('shared/detect.js','utf8')+'window.norm=normalize})(window)'})
 for(const input of [raw,fence(raw),fence(raw,'javascript'),fence(raw,'html demo'),raw.replaceAll('<','&lt;').replaceAll('>','&gt;'),fence(lab)+'\n\n'+fence(script,'js'),'````markdown\n'+fence(raw)+'\n````',lab.replace('data-toggle','onclick="this.dataset.state=\'done\';document.querySelector(\'#panel\').textContent=\'开\'" data-toggle')]){
 const result=await p.evaluate(async input=>{
   window.previous?.stop()
   document.body.replaceChildren()
   const normalized=norm(input)
   if(!normalized.startsWith('```interactive-html'))return normalized.slice(0,90)
   const x=window.previous=ZJLab(normalized.split('\n').slice(1,-1).join('\n'),true)
   document.body.append(x.box)
   await window.ZJRuntime.get();await new Promise(r=>setTimeout(r,40))
   const root=x.box.querySelector('div')?.shadowRoot
   root?.querySelector('span')?.click()
   return [root?.querySelector('output')?.textContent,root?.querySelector('button')?.dataset.state,x.box.querySelector('small').textContent]
 },input)
 console.log(result)
 assert.deepEqual(result,['开','done',''])
 }
}
;(async()=>{for(const engine of [chromium,webkit]){
 const b=await engine.launch(engine===chromium?{executablePath:'/usr/bin/chromium',args:['--no-sandbox']}:{executablePath:process.env.WK_PATH})
 try{await test(b)}finally{await b.close()}
}})()
