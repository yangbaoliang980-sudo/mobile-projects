// Scriptable can recreate the document when a WKWebView is attached to a window.
// Open the built-in HTML directly and permit the exact entry URL before loading.
const compatibility=false;
const quoteJS=s=>JSON.stringify(s).replace(/\u2028/g,'\\u2028').replace(/\u2029/g,'\\u2029');
async function loadView(web,memory){
  const file=memory?null:pageFile();
  const origin=memory?'about:blank':file.url;
  web.shouldAllowRequest=r=>{
    const url=String(r.url||'');
    return url===origin||url.startsWith(origin+'#')||/^(blob:|data:image\/)/.test(url);
  };
  const html=memory?packagedHTML():'';
  if(memory&&digest(html)!=='__PAGE_SHA__')throw Error('内置页面损坏，请重新导入脚本。');
  await bounded(memory?web.loadHTML(html):web.loadFile(file.url),7000,'打开知径');
  const token=UUID.string();
  const handshake='window.ZJScriptable && window.ZhijingMobileShell ? (window.ZJSession='+quoteJS(token)+') : ""';
  if(await bounded(web.evaluateJavaScript(handshake),4000,'连接离线界面')!==token)
    throw Error('页面未就绪，请更新 Scriptable 后重试。');
  return token;
}
async function openPage(){
  for(const memory of [!compatibility,compatibility]){
    try{
      const web=new WebView();
      return {web,token:await loadView(web,memory)};
    }catch(error){if(memory===compatibility)throw error;}
  }
}

// This probe runs after present(), including when the document was intact before
// presentation. Never refresh a view in which the user has started editing.
const checkLayout='('+function(){
  if(!window.ZJWatch){
    const w=window.ZJWatch={painted:false,used:false};
    for(const event of ['touchstart','pointerdown','keydown','input'])
      document.addEventListener(event,()=>{w.used=true;},{once:true,capture:true,passive:true});
    requestAnimationFrame(()=>requestAnimationFrame(()=>{w.painted=true;}));
  }
  const w=window.ZJWatch;
  const shown=['query','phoneTop','libraryTab'].some(id=>{
    const el=document.getElementById(id);
    if(!el)return false;
    const r=el.getBoundingClientRect(),s=getComputedStyle(el);
    return r.width>0&&r.height>0&&r.bottom>0&&r.top<innerHeight&&s.visibility==='visible'&&s.opacity!=='0';
  });
  return {hidden:document.hidden,used:w.used,visible:shown&&w.painted};
}.toString()+')()';

async function fullView(){
  let {web,token}=await openPage();
  let closed=false,cancel,presented,buffer='';
  async function evaluate(code){
    if(closed)return '';
    const stop=new Promise(resolve=>{cancel=resolve;});
    try{return await bounded(Promise.race([stop,web.evaluateJavaScript(code)]),6500,'连接本地界面');}
    finally{cancel=null;}
  }
  const gate=()=> 'window.ZJSession==='+quoteJS(token)+' && ';
  let started=Date.now(),visibleSince=0,probeSince=0,restored=false,interactive=false;
  async function recover(){
    if(restored||interactive||!presented)throw Error('启动时页面失去响应，请尝试「备用」中的兼容启动。');
    restored=true;
    buffer='';
    token=await loadView(web,true);
    started=Date.now();
    probeSince=visibleSince=0;
  }
  try{
    while(!closed){
      if(!probeSince&&Date.now()-started>16000)throw Error('初始化笔记库超时。');
      const probe=presented&&!interactive?'window.ZJStarted && '+checkLayout:'null';
      let raw;
      try{
        raw=await evaluate(gate()+'JSON.stringify({ready:!!window.ZJStarted,err:window.ZJError,layout:'+probe+',line:window.ZJScriptable.poll()})');
      }catch(e){
        if(closed)return;
        if(!presented||interactive||restored)throw e;
      }
      if(closed)return;
      if(!raw){await recover();continue;}
      const state=JSON.parse(raw);
      if(!state.ready&&state.err)throw Error(state.err);
      if(!presented&&state.ready){
        const finish=()=>{closed=true;if(cancel)cancel('');};
        presented=web.present(!compatibility).then(finish,e=>{finish();return e;});
      }else if(state.layout){
        const now=Date.now();
        if(!probeSince||state.layout.hidden)probeSince=now;
        if(state.layout.used)interactive=true;
        else if(state.layout.visible){
          if(!visibleSince)visibleSince=now;
          if(now-visibleSince>4000)interactive=true;
        }else{
          visibleSince=0;
          if(now-probeSince>3000){await recover();continue;}
        }
      }
      if(!state.line){
        await new Promise(resolve=>Timer.schedule(presented?160:35,false,resolve));
        continue;
      }
      const part=JSON.parse(state.line);
      buffer+=part.text;
      if(!part.last)continue;
      const req=JSON.parse(buffer);
      buffer='';
      if(!Number.isSafeInteger(req.id))throw Error('本机请求无效。');
      if(presented&&req.method!=='library.read'&&req.method!=='sync.load'&&req.method!=='peer.load')interactive=true;
      let reply;
      try{reply={ok:true,value:await dispatch(req)};}
      catch(e){reply={ok:false,error:e.message||'操作失败。'};}
      const data=JSON.stringify(reply);
      for(let at=0;at<data.length&&!closed;){
        let end=Math.min(at+48000,data.length);
        if(end<data.length&&/[\ud800-\udbff]/.test(data[end-1]))end--;
        const delivered=await evaluate(gate()+'(window.ZhijingMobileShell.chunk('+req.id+','+quoteJS(data.slice(at,end))+','+(end===data.length)+'),true)');
        if(!delivered&&!closed){await recover();break;}
        at=end;
      }
    }
    if(presented){const error=await presented;if(error)throw error;}
  }catch(e){
    if(presented&&!closed){
      if(!interactive){
        try{
          web.shouldAllowRequest=r=>r.url==='about:blank';
          await bounded(web.loadHTML('<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><div style="padding:20vh 8%;font:17px/1.7 -apple-system;color:#23334a"><h2>知径</h2>页面暂时无法显示。请点左上角的叉，再选「本机恢复工具」。也可以从压缩包的「备用」文件夹导入「知径兼容启动」。</div>'),3000,'显示启动提示');
        }catch(_){}
      }else{
        try{await evaluate(gate()+'alert("与笔记库连接中断，请点左上角的叉返回。")');}catch(_){}
      }
      await presented;
    }
    throw e;
  }
}
