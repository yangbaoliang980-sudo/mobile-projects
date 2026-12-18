function deadline(promise,ms,stage) {
  let timer;
  const guard=new Promise((resolve,reject)=>{
    timer=Timer.schedule(ms,false,()=>reject(Error(stage+'超时。请返回「知径直开」使用本机菜单。')));
  });
  return Promise.race([promise,guard]).finally(()=>timer.invalidate());
}
async function fullView(){
  const html=await readPage();
  if(!html)return;
  const web=new WebView();
  await deadline(web.loadHTML(html),12000,'加载离线页');
  let closed=false,buffer='';
  // Present before waiting for messages. No completion() callbacks while the app is booting.
  const presented=web.present(false).then(()=>{closed=true;return '';});
  const quote=s=>JSON.stringify(s).replace(/\u2028/g,'\\u2028').replace(/\u2029/g,'\\u2029');
  const evaluate=(code)=>deadline(Promise.race([presented,web.evaluateJavaScript(code)]),10000,'连接页面');
  const token=UUID.string();
  let ready=false;
  try {
    // Reject navigation and never send saved notes to a new document.
    web.shouldAllowRequest=r=>/^(about:blank(?:#.*)?$|blob:|data:image\/)/.test(String(r.url||''));
    const stamp=await evaluate('window.ZJScriptable ? (window.ZJSession='+quote(token)+') : ""');
    if(closed)return;
    if(stamp!==token)throw Error('当前页面无法运行，请升级 iOS 和 Scriptable。');
    const gate='window.ZJSession==='+quote(token)+' && ';
    const start=Date.now();
    while(!closed){
      const raw=await evaluate(gate+'JSON.stringify({ready:!!window.ZJStarted,err:window.ZJError,line:window.ZJScriptable.poll()})');
      if(closed)return;
      if(!raw)throw Error('本地页面已关闭。');
      const state=JSON.parse(raw);
      if(!state.ready&&state.err)throw Error(state.err);
      if(!ready&&state.ready){
        ready=true;
        await evaluate(gate+'window.zjBootDone()');
      }
      if(!ready&&Date.now()-start>18000)throw Error('打开笔记库超时。');
      if(!state.line){
        await new Promise(resolve=>Timer.schedule(ready?180:45,false,resolve));
        continue;
      }
      const chunk=JSON.parse(state.line);
      buffer+=chunk.text;
      if(!chunk.last)continue;
      const req=JSON.parse(buffer);
      buffer='';
      if(!Number.isSafeInteger(req.id))continue;
      let reply;
      try{reply={ok:true,value:await dispatch(req)};}
      catch(e){reply={ok:false,error:e.message||'本地操作失败。'};}
      const data=JSON.stringify(reply);
      for(let at=0;at<data.length&&!closed;){
        let end=Math.min(at+96000,data.length);
        if(end<data.length&&/[\ud800-\udbff]/.test(data[end-1]))end--;
        await evaluate(gate+'(window.ZhijingMobileShell.chunk('+req.id+','+quote(data.slice(at,end))+','+(end===data.length)+'),true)');
        at=end;
      }
    }
  }catch(e){
    if(!closed) {
      const why=String(e.message||e).slice(0,140);
      try{await evaluate('window.zjBootFail && window.zjBootFail('+quote(why)+')');}catch(_){}
      await presented;
      throw Error(why);
    }
  }
}
