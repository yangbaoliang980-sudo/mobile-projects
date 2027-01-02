const {chromium,webkit}=require('playwright'),fs=require('fs'),assert=require('node:assert/strict')
;(async()=>{
for(const type of [chromium,webkit]){
const b=await type.launch(type===webkit?{executablePath:process.env.WK_PATH}:{executablePath:'/usr/bin/chromium',args:['--no-sandbox']})
try{
const p=await b.newPage()
for(const file of ['vendor/vm.js','shared/lab.js'])await p.addScriptTag({content:fs.readFileSync(file,'utf8')})
const checks=[
 ['<button>Test</button><script>document.querySelector("[data-toggle]").onclick=()=>{}</script>','[data-toggle]'],
 ['<button id="reset">test</button>','没有可运行'],
 ['<script src="https://example.invalid/a.js"></script>','外部脚本'],
 ['<canvas></canvas><script>draw()</script>','Canvas'],
 ['<div><script>broken()','不完整'],
 ['<div><script>document.querySelectorAll("[data-missing]").forEach(x=>x.onclick=()=>{})</script></div>','[data-missing]']
]
for(const [html,msg] of checks){
 const result=await p.evaluate(async html=>{
  await ZJRuntime.get()
  const obj=ZJLab(html,true)
  document.body.append(obj.box)
  await new Promise(resolve=>setTimeout(resolve,70))
  const txt=obj.box.querySelector('small').textContent
  obj.stop();obj.box.remove();return txt
 },html)
 assert(result.includes(msg),result)
}
console.log(type.name(),checks.length,'diagnostics passed')
}finally{await b.close()}
}
})()
