'use strict';
// Run the card and its page in separate WebKit JS contexts, with no native network or picker.
const {webkit}=require('playwright');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const dir=process.argv[2];
const {script}=JSON.parse(readFileSync(path.join(dir,'知径直开修复版.scriptable'),'utf8'));
(async()=>{
  const browser=await webkit.launch({executablePath:process.env.WK_PATH});
  try{
    const context=await browser.newContext({offline:true,viewport:{width:390,height:844},hasTouch:true,isMobile:true});
    const host=await context.newPage(),view=await context.newPage();
    let opened=0;
    let finish;
    const visible=new Promise(resolve=>finish=resolve);
    await host.exposeFunction('renderHTML',async text=>{
      assert.equal(text,readFileSync(path.join(dir,'ios.html'),'utf8'));
      await view.setContent(text);
    });
    await host.exposeFunction('executeInView',code=>view.evaluate(code));
    await host.exposeFunction('showPage',async()=>{
      assert(await view.evaluate(()=>window.ZJStarted));
      assert(await view.isVisible('#query'));
      assert(await view.isVisible('#libraryTab'));
      assert(await view.isVisible('#phoneTop'));
      opened++;
      finish();
    });
    await host.evaluate(()=>{
      const map=new Map();
      const fm={
        libraryDirectory:()=>'/Local Library',joinPath:(a,b)=>a+'/'+b,
        fileExists:k=>map.has(k),readString:k=>map.get(k),writeString:(k,s)=>map.set(k,s),
        createDirectory:k=>map.set(k,null),remove:k=>map.delete(k),
        move:(a,b)=>{map.set(b,map.get(a));map.delete(a);}
      };
      window.FileManager={local:()=>fm};
      window.Timer={schedule(ms,repeat,fn){const t=setTimeout(fn,ms);return {invalidate(){clearTimeout(t);}};}};
      window.Script={complete(){window.done=true;}};
      window.UUID={string:()=>'12345678-1234-4abc-89de-123456789012'};
      window.Alert=class{constructor(){throw Error('unexpected alert');}};
      window.WebView=class{
        loadFile(){throw Error('force fallback');}
        loadHTML(text){return window.renderHTML(text);}
        evaluateJavaScript(code){return window.executeInView(code);}
        async present(fullscreen){if(fullscreen!==true)throw Error('expected fullscreen');await window.showPage();return new Promise(resolve=>window.closePage=resolve);}
      };
      // Mirror JSCore outside the browser.
      window.TextDecoder=window.TextEncoder=window.atob=window.btoa=undefined;
    });
    const task=host.evaluate('(async()=>{'+script+'\n})()');
    await Promise.race([task,visible]);
    await host.waitForFunction(()=>!!window.closePage,null,{timeout:3000});
    await host.evaluate(()=>window.closePage());
    await task;
    assert.equal(opened,1);
    assert(await host.evaluate(()=>window.done));
    console.log('WebKit JS card → offline WebKit UI, no alerts, menu, file picker or external UI file');
  }finally{await browser.close();}
})().catch(e=>{console.error(String(e.stack).split('\n').map(s=>s.slice(0,185)).slice(0,12).join('\n'));process.exit(1);});
