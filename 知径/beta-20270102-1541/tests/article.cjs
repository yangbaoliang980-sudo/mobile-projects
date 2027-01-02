'use strict';
// Exercise both rendered mobile interfaces with private, in-memory fixtures.
const {webkit,chromium}=require('playwright'), assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs');
const dir=process.argv[2];
async function setup(browser,os,filename=os){
  const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  page.setDefaultTimeout(45000);
  page.on('pageerror',e=>console.error('pageerror',e.message.slice(0,145)));
  page.on('console',e=>{if(e.type()==='error')console.error('page',os,e.text().slice(0,150));});

  await page.addInitScript(value=>window.sample=value,sample)
  await page.addInitScript(os=>{
    const doc={id:os,name:"调试笔记.md",content:window.sample,demo:false};
    window.notes=localStorage.getItem('book')||JSON.stringify({library:{format:'zhijing-backup',version:1,documents:[doc],preferences:{}},undo:null});
    let history={};
    if(os==='android')window.ZhijingPeer={addresses:()=>'[]',stop(){},load:()=>JSON.stringify(history),store:s=>{history=JSON.parse(s);return true;}};
    const platform={postMessage(text){
      const {id,method,params}=JSON.parse(text);let value=true;
      if(method==='notes.paste')value=window.clip;
      else if(method==='library.read')value=window.notes;
      else if(method==='library.write'){window.notes=params.content;localStorage.setItem('book',window.notes);}
      else if(method==='sync.load')value={};
      else if(method==='peer.load')value=history;
      else if(method==='peer.save')history=params.value;
      else if(method==='files.export'){window.outbox=params.content;value={cancelled:false};}
      else if(method==='files.pick'){const c=document.createElement('canvas');c.width=450;c.height=800;const g=c.getContext('2d'),grad=g.createLinearGradient(0,0,400,600);grad.addColorStop(0,'#10bbaf');grad.addColorStop(1,'#fab640');g.fillStyle=grad;g.fillRect(0,0,450,800);value={assets:{'a.png':{mime:'image/png',data:c.toDataURL().split(',')[1]}}};}
      else if(method==='peer.post')throw Error('unexpected LAN request');
      queueMicrotask(()=>window.ZhijingMobileShell.deliver(id,{ok:true,value}));
    }};
    Object.defineProperty(window,'ZhijingPlatform',{get:()=>platform,set(){}});
  },os);
  await page.route('https://zhijing.invalid/**',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:fs.readFileSync(path.join(dir,filename+'.html'))}));
  await page.goto('https://zhijing.invalid/');
  await page.waitForFunction(()=>document.getElementById('navCount')?.textContent==='1');
  return page;
}
const lab='<div><button id="reset">复位</button><button id="open">打开</button><span id="value">0</span><script>document.getElementById("reset").onclick=()=>document.querySelector("#value").textContent="已复位";document.querySelector("#open").onclick=()=>document.getElementById("value").textContent="已打开"</script></div>'
const block='\n\n```html\n'+lab+'\n```\n'
const sample='# 现场调试\n\n先确认是哪一段动作慢，再对照正常工位。\n\n## 气缸伸出慢\n\n**解决方法**\n\n检查有杆腔的排气路径。\n\n**详细讲解**\n\n伸出时无杆腔进气，有杆腔排气。'+block+'\n### 单向节流阀\n\n核对节流方向。\n\n## 气缸收回慢\n\n收回时换成无杆腔排气。'+block+'\n## 共用排气口\n\n'+('多缸同时动作时，观察排气背压。\n\n'.repeat(20))+'# 其他标题\n下一个章节'
async function test(os){
const b=os==='ios'?await webkit.launch({executablePath:process.env.WK_PATH}):await chromium.launch({executablePath:'/usr/bin/chromium',args:['--no-sandbox']})
let p
try{
if(os==='windows'){
 p=await b.newPage()
 await p.route('https://desktop.invalid/**',r=>r.fulfill({contentType:'text/html;charset=utf-8',body:fs.readFileSync('../Windows/知径-电脑离线版-恢复版.html')}))
 await p.goto('https://desktop.invalid/')
 await p.waitForSelector('.ft-rail')
 await p.evaluate(async content=>{
 const db=await new Promise(resolve=>indexedDB.open('zhijing-local-library',1).onsuccess=e=>resolve(e.target.result))
 const t=db.transaction('documents','readwrite')
 t.objectStore('documents').put({id:'z',name:'调试笔记.md',content})
 await new Promise(resolve=>t.oncomplete=resolve)
 },sample)
 await p.reload();await p.click('.ft-rail')
}else {p=await setup(b,os);await p.click('#capture .ft-tools button')}
p.setDefaultTimeout(8500)
await p.locator('.ft-row').filter({hasText:'调试笔记.md'}).locator('.ft-arrow').click()
await p.locator('.ft-title').filter({hasText:'现场调试'}).click()
await p.waitForSelector('#articleBranches')
await p.screenshot({path:dir+'/'+os+'-article.png'})
assert.equal(await p.locator('#articleBranches button').count(),3)
assert.equal(await p.locator('#documentOutline:visible,#readerTop:visible,#markdownBody details:not(.inp-block details)').count(),0)
assert(!(await p.textContent('#markdownBody')).includes('下一个章节'))
const btn=p.locator('#markdownBody #reset')
await btn.first().click()
assert.equal(await p.locator('#markdownBody #value').first().textContent(),'已复位')
assert.equal(await p.locator('#markdownBody #value').last().textContent(),'0')
await p.locator('#articleBranches button').nth(1).click()
assert(await p.locator('#readerScroll').evaluate(n=>n.scrollTop>80))
await p.locator('#markdownBody #open').last().click()
assert.equal(await p.locator('#markdownBody #value').last().textContent(),'已打开')
await p.click('#articleTree')
if(os==='windows')await p.click('#articleTree')
await p.waitForSelector('#forest .ft-active')
console.log(os,'PASS')
}catch(e){if(p)await p.screenshot({path:dir+'/'+os+'-err.png'});console.log(os,e.stack.slice(0,395));process.exitCode=1}finally{await b.close()}
}
Promise.all(['android','ios','windows'].map(test))
