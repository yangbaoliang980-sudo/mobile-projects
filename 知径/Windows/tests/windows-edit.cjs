const fs=require('fs'),assert=require('node:assert/strict'),path=require('path');
(async()=>{
 const browser=await require('playwright').chromium.launch({executablePath:process.env.CHROME_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
 try{
 const p=await browser.newPage();p.setDefaultTimeout(7000);
 p.on('pageerror',e=>console.error(e.message.slice(0,100)));
 const html=fs.readFileSync(path.join(__dirname,'../知径-电脑离线版-恢复版.html'),'utf8');
 await p.route('http://localhost:47276/**',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:html.replace('function keepIncoming(next,entry,full,phones,device){','window.receiveTest=keepIncoming;function keepIncoming(next,entry,full,phones,device){')}));
 await p.goto('http://localhost:47276/app');
 await p.fill('#query','让记忆长期留下来');await p.click('#searchForm button[type=submit]');
 await p.locator('.edit-hit').first().click();
 const src=await p.inputValue('#inpSourceText');
 assert(src.includes('间隔重复')&&!src.includes('一个可执行'));
 await p.fill('#inpSourceText',src+'\n\n新增内容');await p.click('#inpSave');
 await p.waitForFunction(()=>document.querySelector('#markdownBody').textContent.includes('新增内容'));
 await p.click('#editCurrentSection');assert((await p.inputValue('#inpSourceText')).includes('新增内容'));
 console.log('Direct search edit + reader reopen OK');
 const results=await p.evaluate(()=>{
   const doc={name:'A.txt',content:'文字\n',id:'a'};
   return [false,true].flatMap(full=>['文字\n','\uFEFF文字\r\n','文字','变化'].map(content=>{
     const next=[doc];
     window.receiveTest(next,{key:'k',doc:{...doc,id:'b',content},versionSource:{label:'test'}},full,[],'device');
     return next.length;
   }));
 });
 assert.deepEqual(results,[1,1,1,2,1,1,1,2]);console.log('Sync comparisons OK');
 }finally{await browser.close();}
})().catch(e=>{console.error(e.stack.slice(0,440));process.exitCode=1});
