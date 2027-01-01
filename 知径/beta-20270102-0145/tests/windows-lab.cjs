const fs=require('fs'),assert=require('assert/strict'),{chromium}=require('playwright')
;(async()=>{
const b=await chromium.launch({executablePath:'/usr/bin/chromium',args:['--no-sandbox']})
try{
const p=await b.newPage()
p.setDefaultTimeout(25000)
p.on('pageerror',e=>console.log(e.message.slice(0,100)))
await p.route('https://desktop.invalid/**',r=>r.fulfill({contentType:'text/html;charset=utf-8',body:fs.readFileSync('../Windows/知径-电脑离线版-恢复版.html')}))
await p.goto('https://desktop.invalid/')
await p.waitForTimeout(500)
const md='# 落点补偿\n\n正文'
await p.evaluate(async md=>{
 const f=window.ZhijingJotFormat
 const db=await new Promise(resolve=>indexedDB.open('zhijing-local-library',1).onsuccess=e=>resolve(e.target.result))
 const t=db.transaction('documents','readwrite')
 t.objectStore('documents').put({id:'z',name:'z.md',content:md})
 t.objectStore('documents').put({id:'q',name:'随记.md',content:f.header('随记.md')+f.entry({id:'abc',title:'特殊随记',body:'> 随记状态 · 未润色 · 2026-12-20 12:00:00 +08:00\n\n我的理解',date:new Date()})})
 await new Promise(resolve=>t.oncomplete=resolve)
},md)
await p.reload()
for(const k of ['落点补偿','特殊随记']){
 await p.fill('#query',k);await p.click('#searchForm button[type=submit]')
 await p.locator('.result-card').first().click()

 await p.locator('.zj-edit-here').first().click()
 const s=await p.inputValue('#inpSourceText')
 console.log(k,s.slice(0,26));assert(!s.includes('随记状态'))
 await p.fill('#inpSourceText',s+'\n追加说明');
 await p.locator('#inpSourceText').evaluate((el,t)=>{const clipboardData=new DataTransfer();clipboardData.setData('text/plain',t);el.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData}))},fs.readFileSync(process.argv[3]||'tests/demo.html','utf8'))
 await p.click('[data-inp-mode="preview"]')
 await p.click('#inpPreview #rpback')
 assert((await p.textContent('#inpPreview #rpinfo')).endsWith('5.00V'))
 await p.click('#inpSave')
 await p.waitForFunction(()=>document.querySelector('#markdownBody').textContent.includes('追加说明'))
 await p.click('#markdownBody #rpback');assert((await p.textContent('#markdownBody #rpinfo')).endsWith('5.00V')); console.log('saved', k)
}
}finally{await b.close()}
})()
