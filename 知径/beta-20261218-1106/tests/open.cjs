'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {webkit}=require('playwright'),assert=require('node:assert/strict');
const out=process.argv[2];
const html=fs.readFileSync(path.join(out,'ios.html'),'utf8');
const notes='/Zhijing-Mobile-v1/notes.json';
async function open(browser,mode,files,{forceFile=false,first=false,wrong=false}={}) {
  const script=JSON.parse(fs.readFileSync(path.join(out,mode+'.scriptable'),'utf8')).script;
  const page=await browser.newPage({isMobile:true,hasTouch:true,viewport:{width:390,height:844}});
  page.setDefaultTimeout(9000);
  const alerts=[],traffic=[];
  page.on('request',r=>{if(/^https?:/.test(r.url()))traffic.push(new URL(r.url()).hostname);});
  const fm={
    libraryDirectory:()=>'/',temporaryDirectory:()=>out,joinPath:path.join,
    fileExists:p=>files.has(p),fileSize:p=>Buffer.byteLength(files.get(p))/1024,
    createDirectory:p=>files.set(p,null),readString:p=>files.get(p),writeString:(p,s)=>files.set(p,s),
    move:(p,q)=>{files.set(q,files.get(p));files.delete(p);},remove:p=>files.delete(p),
    downloadFileFromiCloud:async()=>{}
  };
  const DocumentPicker={openFile:async()=>{assert(first);return '/ui.html';}};
  class Alert {
    addAction(){}addCancelAction(){}
    async presentAlert(){alerts.push(this.title);if(this.title==='首次启动知径')return 0;
      if(!wrong)throw Error(this.message);return -1;}
  }
  class WebView {
    async loadHTML(text){
      assert(text===html,'Bundled document is damaged');
      if(forceFile)throw Error('Simulated failure loading HTML');
      await page.setContent(text);
    }
    async loadFile(url){
      assert(url.startsWith('file:///'));
      assert(files.get(require('node:url').fileURLToPath(url))===html);
      await page.goto(require('node:url').pathToFileURL(path.join(out,'ios.html')).href);
    }
    present(){signal();return new Promise(r=>close=r);}
    evaluateJavaScript(s,async){return page.evaluate(async?'new Promise(completion=>'+s+')':s);}
  }
  let signal,close;
  const shown=new Promise(r=>signal=r);
  const task=vm.runInNewContext('(async()=>{'+script+'\n})()',{
    FileManager:{local:()=>fm},WebView,Alert,DocumentPicker,Script:{complete(){}}
  });
  try{
    await Promise.race([task,shown]);
    if(wrong){assert(alerts.includes('知径未能启动'));assert.equal(files.has(notes),false);return;}
    assert(close,'App closed before showing page');
    assert.equal(await page.evaluate(()=>window.ZJStarted),true);
    assert(await page.isVisible('#phoneTop'));
    assert(await page.isVisible('#libraryTab'));
    assert.equal(await page.isVisible('#storageWarning'),false);
    assert.deepEqual(traffic,[]);
    if(first){
      assert.equal(await page.textContent('#navCount'),'0');
      if(mode==='iPhone')await page.screenshot({path:path.join(out,'home.png')});
      await page.click('#jotTop');
      await page.fill('#jotBody','第一次记下的内容🍎');
      await page.click('#jotAppend');
      await page.waitForFunction(()=>document.getElementById('navCount').textContent==='1');
      assert(files.get(notes).includes('第一次记下的内容🍎'));
    }else{
      assert.equal(await page.textContent('#navCount'),'1');
      await page.click('#libraryTab');
      assert((await page.textContent('#libraryList')).includes('苹果随记'));
      assert(!alerts.includes('首次启动知径'));
    }
  }finally{
    if(close)close();
    await task;
    await page.close();
  }
}
(async()=>{
  const browser=await webkit.launch({executablePath:process.env.WK_PATH});
  try{
    for(const mode of ['iPhone','Backup']){
      const files=new Map([['/ui.html',html]]);
      await open(browser,mode,files,{first:true});
      files.delete('/ui.html');
      await open(browser,mode,files,{forceFile:true});
      console.log(mode,'空库离线启动、保存、关闭、无原始文件重开与备用加载通过');
    }
    await open(browser,'Backup',new Map([['/ui.html','<html>broken</html>']]),{wrong:true,first:true});
    console.log('拒绝不匹配的页面，不写入笔记库');
  }finally{await browser.close();}
})().catch(e=>{console.error(String(e.stack).split('\n').slice(-9).map(s=>s.slice(0,190)).join('\n'));process.exit(1);});
