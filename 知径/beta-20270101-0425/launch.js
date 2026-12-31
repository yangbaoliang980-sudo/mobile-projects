// Keep a second, independent route to the local notebook, including when
// Scriptable reports a successful layout but the user only sees a white sheet.
async function fullView(){
  const web=new WebView();
  await bounded(web.loadHTML(__SPLASH__),5000,'显示启动页');
  let closed=false,cancel,buffer='',token,interacted=false;
  const finish=()=>{closed=true;if(cancel)cancel('');};
  const presented=web.present(true).then(finish,e=>{finish();return e;});
  async function evaluate(code,callback=false){
    if(closed)return '';
    const stop=new Promise(resolve=>{cancel=resolve;});
    try{
      const response=Promise.race([stop,web.evaluateJavaScript(code,callback)]);
      // Camera and foreground transitions can pause a waiting WebView. Its
      // next() already has an idle timer and closing the view cancels the wait.
      return await (callback?response:bounded(response,6500,'连接本地界面'));
    }
    finally{cancel=null;}
  }
  try{
    // Never send the notebook or a session token to the welcome document.
    await new Promise(resolve=>Timer.schedule(300,false,resolve));
    if(!closed){
      token=await loadView(web,true);
      if(!closed)await evaluate('window.ZJTouch=false;for(const t of ["pointerdown","touchstart","keydown","input"])document.addEventListener(t,()=>{window.ZJTouch=true;},{capture:true,once:true,passive:true});true');
    }
    const start=Date.now();
    const gate='window.ZJSession==='+quoteJS(token||'')+' && ';
    // Wait inside the WebView. A pending command wakes the native reader
    // immediately, even after a camera sheet or another app interrupted it.
    const receive='(function(){'+
      'if(window.ZJSession!=='+quoteJS(token||'')+')return completion("");'+
      'const send=line=>completion(JSON.stringify({ready:!!window.ZJStarted,used:!!window.ZJTouch,err:window.ZJError,line}));'+
      'window.ZJScriptable.next(send);})()';
    while(!closed){
      const raw=await evaluate(receive,true);
      if(closed)break;
      if(!raw)throw Error('页面已重置。');
      const state=JSON.parse(raw);
      if(state.used)interacted=true;
      if(!state.ready&&(state.err||Date.now()-start>18000))throw Error('首页未就绪。');
      if(!state.line)continue;
      const part=JSON.parse(state.line);
      buffer+=part.text;
      if(!part.last)continue;
      const req=JSON.parse(buffer);
      buffer='';
      if(!Number.isSafeInteger(req.id))throw Error('本机请求无效。');
      let reply;
      try{reply={ok:true,value:await dispatch(req)};}
      catch(e){reply={ok:false,error:e.message||'操作失败。'};}
      const data=JSON.stringify(reply);
      for(let at=0;at<data.length&&!closed;){
        let end=Math.min(at+48000,data.length);
        if(end<data.length&&/[\ud800-\udbff]/.test(data[end-1]))end--;
        const delivered=await evaluate(gate+'(window.ZhijingMobileShell.chunk('+req.id+','+quoteJS(data.slice(at,end))+','+(end===data.length)+'),true)');
        if(!delivered&&!closed)throw Error('笔记库连接已断开。');
        at=end;
      }
    }
  }catch(e){
    if(!closed){
      try{
        if(interacted)await evaluate('alert("连接已中断，请复制未保存的内容后点叉返回本机菜单。")');
        else await bounded(web.loadHTML(__FAIL__),3000,'显示提示');
      }catch(_){}
    }
    interacted=false;
  }
  const error=await presented;
  return !error&&interacted;
}

async function launch(){
  try{
    fm=FileManager.local();
    home=fm.joinPath(fm.libraryDirectory(),'Zhijing-Mobile-v1');
    if(!fm.fileExists(home))fm.createDirectory(home,true);
    if(await fullView())return;
  }catch(e){console.warn('已切换到本机菜单。');}
  await run();
}
await launch();
Script.complete();
