const {webkit,chromium}=require('playwright'),fs=require('fs'),assert=require('assert/strict')
const dir=process.argv[2],sample=fs.readFileSync(process.argv[3]||'tests/demo.html','utf8')
async function test(os){
 const b=os==='ios'?await webkit.launch({executablePath:process.env.WK_PATH}):await chromium.launch({executablePath:'/usr/bin/chromium',args:['--no-sandbox']})
 try{
 const p=await b.newPage()
 p.on('pageerror',e=>console.log(os,e.message.slice(0,160)))
 p.on('console',e=>{if(e.type()==='error')console.log(os,e.text().slice(0,145))})
 p.setDefaultTimeout(30000)
 await p.route('https://lab.invalid/**',r=>r.fulfill({contentType:'text/html;charset=utf-8',body:fs.readFileSync(os==='windows'?'../Windows/知径-电脑离线版-恢复版.html':dir+'/'+os+'.html')}))
 await p.goto('https://lab.invalid/')
 await p.waitForTimeout(300)
 console.log(os,await p.evaluate(s=>{
 const el=document.createElement('div');el.id='test';el.style='position:fixed;inset:0;z-index:999999;background:white;overflow:auto';document.body.append(el)
 const norm=window.zjPaste.normalize(s)
 el.append(window.ZJLab(s,true).box);return norm.slice(0,30)
 },sample))
 await p.waitForTimeout(650)
 console.log(os,await p.locator('#test small').first().textContent())
 const f=p.locator('#test')
 for(const [pos,i,v] of [['front',20,'19.00'],['back',20,'5.00'],['back',4,'1.00'],['front',4,'23.00']]){
 await f.locator('#rp'+pos).click()
 await f.locator('#rpr').evaluate((el,i)=>{el.value=i;el.dispatchEvent(new Event('input'))},i)
console.log(pos,i,await f.locator('#rpsvg').textContent())
 assert((await f.locator('#rpsvg').textContent()).includes('B · '+v+'V'))
 assert((await f.locator('#rpinfo').textContent()).endsWith(v+'V'))
 }
 console.log(os,'PASS')
 }finally{await b.close()}
}
Promise.allSettled(['ios','android','windows'].map(test)).then(r=>r.forEach(x=>{if(x.reason){console.log(x.reason.message.slice(0,220));process.exitCode=1}}))
