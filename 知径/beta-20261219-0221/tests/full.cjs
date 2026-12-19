'use strict';
const {create,stored,db}=require('./native.cjs');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{webkit}=require('playwright');
const dir=process.argv[2];
const Timer={schedule(ms,repeat,run){let timer=setTimeout(()=>run(),ms);return {invalidate(){clearTimeout(timer);}};}};
(async()=>{
  const browser=await webkit.launch({executablePath:process.env.WK_PATH});
  try{
    const content=fs.readFileSync(path.join(dir,'ios.html'),'utf8');
    const key='/Zhijing-Mobile-v1/view-20261219-0221/index.html';
    const DocumentPicker={openFile:async()=>'/page.html'};
    const pick=[['安卓风格界面'],['选择知径界面.html']];
    stored.set('/page.html','bad page');
    await create([...pick,['好',[],'不匹配'],['退出']],{Timer,DocumentPicker});
    assert(!stored.has(key));
    stored.set('/page.html',content);
    const fastTimer={schedule:(_,repeat,run)=>Timer.schedule(10,repeat,run)};
    const never=()=>new Promise(()=>{});
    const failure=[['好',[],'超时'],['退出']];
    await create([...pick,...failure],{Timer:fastTimer,DocumentPicker,WebView:class{loadFile(){return never();}}});
    assert.equal(stored.get(key),content);
    await create([['安卓风格界面'],...failure],{Timer:fastTimer,WebView:class{
      async loadFile(){}
      present(){throw Error('Should not display a blank page');}
      evaluateJavaScript(){return never();}
    }});
    stored.clear();
    const online=[['安卓风格界面'],['从 GitHub 获取']];
    await create([...online,['好',[],'无法获取界面'],['退出']],{Timer,Request:class{async loadString(){throw Error('offline');}}});
    assert(!stored.has(key));
    const Request=class{
      constructor(url){assert(url.startsWith('https://raw.githubusercontent.com/')&&url.endsWith('/ios.html'));}
      async loadString(){this.response={statusCode:200};return content;}
    };
    for(let n=-1;n<2;n++){
      if(n===0)await create([['新建笔记'],['保存',['手机','保留笔记']],['好'],['退出']]);
      const page=await browser.newPage({isMobile:true,hasTouch:true,viewport:{width:390,height:844}});
      page.setDefaultTimeout(9000);
      const errors=[];
      page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('Unexpected request');});
      page.on('pageerror',e=>errors.push(e.message));
      let close;
      class WebView {
        async loadFile(url){
          assert.equal(url,'file://'+key);
          assert.equal(stored.get(key),content);
          await page.goto(require('node:url').pathToFileURL(path.join(dir,'ios.html')).href);
        }
        present(){return new Promise(resolve=>close=resolve);}
        evaluateJavaScript(code){return page.evaluate(code);}
      }
      const task=create([...(n===-1?online:[['安卓风格界面']]),['退出']],{Timer,WebView,Request});
      await Promise.race([page.waitForFunction(()=>!!window.ZJStarted),task]);
      await page.waitForFunction(()=>!!(window.jsQR && window.katex));
      for(let i=0;!close&&i<100;i++)await new Promise(r=>setTimeout(r,15));
      assert(close);
      stored.delete('/page.html');
      if(!n)await page.screenshot({path:path.join(dir,'home.png')});
      assert.equal(await page.textContent('#navCount'),String(1+n));
      assert(await page.isVisible('#phoneTop'));
      if(!n){
        await page.click('#jotTop');
        await page.fill('#jotBody','完整版测试');
        await page.click('#jotAppend');
        await page.waitForFunction(()=>document.querySelector('#navCount').textContent==='2');
        assert(stored.get(db).includes('完整版测试'));
      }else if(n===1){
        await page.fill('#query','保留笔记');
        await page.click('#searchForm button[type=submit]');
        await page.click('#resultList [data-result]');
        await page.waitForFunction(()=>document.getElementById('markdownBody').textContent.includes('保留笔记'));
      }
      assert.deepEqual(errors,[]);
      close();await task;await page.close();
    }
    console.log('Full UI WebKit: load failure recovery → native → full → saved note → offline reopen OK');
  }finally{await browser.close();}
})().catch(e=>{console.error(String(e.stack).split('\n').map(s=>s.slice(0,190)).slice(-10).join('\n'));process.exit(1);});
