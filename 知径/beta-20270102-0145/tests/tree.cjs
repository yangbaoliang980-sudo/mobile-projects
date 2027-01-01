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

  await page.addInitScript(os=>{
    const doc={id:os,name:os+'.md',relativePath:'工控/'+os+'.md',content:'### '+os+'\n'+'正式文件\n\n#### 节点\n\n旧文字\n\n### 后续章节\n\n内容',demo:false};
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
async function test(os){
 const b=os==='ios'?await webkit.launch({executablePath:process.env.WK_PATH}):await chromium.launch({executablePath:'/usr/bin/chromium',args:['--no-sandbox']})
 let p
 try{
 if(os==='windows'){
 p=await b.newPage()
 await p.route('https://desk.invalid/**',r=>r.fulfill({contentType:'text/html;charset=utf-8',body:fs.readFileSync('../Windows/知径-电脑离线版-恢复版.html')}))
 await p.goto('https://desk.invalid/')
 }else p=await setup(b,os)
 p.setDefaultTimeout(25000)
 const top=os==='windows'?'.intro-copy':'#capture'
 await p.click(top+' .ft-tools button:last-child')
 if(os==='windows'){
 const img=await p.evaluate(()=>{const c=document.createElement('canvas');const ctx=c.getContext('2d');ctx.fillStyle='#159c93';ctx.fillRect(0,0,300,150);return c.toDataURL().split(',')[1]})
 await p.setInputFiles('#ftFile',{name:'t.png',mimeType:'image/png',buffer:Buffer.from(img,'base64')})
 }else await p.click('#ftPick')
 await p.waitForSelector('#ftPreview.ft-picture')
 await p.click('#ftSave')
 await p.waitForSelector('body.ft-picture')
 await p.reload()
 await p.waitForSelector('body.ft-picture')
 await p.screenshot({path:dir+'/'+os+'.png'})
 await p.click(top+' .ft-tools button:first-child')
 for(let i=0;i<(os==='windows'?1:3);i++)await p.locator('.ft-arrow:not(:disabled)[aria-expanded=false]').first().click()
 await p.screenshot({path:dir+'/'+os+'-tree.png'})
 const heading=os==='windows'?p.locator('.ft-children .ft-title').first():p.getByText('节点',{exact:true}).first()
 await heading.click()
 if(os!=='windows')await p.waitForFunction(()=>document.querySelector('#markdownBody').textContent.includes('旧文字'))
 await p.screenshot({path:dir+'/'+os+'-read.png'})
 if(os==='ios')await p.click('#backToResults');else if(os==='android')await p.click('.ft-return')
 await p.waitForSelector('.ft-active')
 await p.click('#ftTheme');await p.click('#ftDefault')
 await p.waitForSelector('body:not(.ft-picture)')
 if(os!=='windows'){if(os==='android'){await p.click('#backToResults');await p.click('#ftClose')}await p.waitForSelector('.intro-copy .ft-tools button');await p.screenshot({path:dir+'/'+os+'-search.png'})}
 console.log(os,'pass')
 }catch(e){if(p)await p.screenshot({path:dir+'/'+os+'-error.png'});console.log(os,e.message.slice(0,295));process.exitCode=1}finally{await b.close()}
}
Promise.all(['windows','android','ios'].map(test))
