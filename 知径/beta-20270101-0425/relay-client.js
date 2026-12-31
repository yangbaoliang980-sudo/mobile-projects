// Scriptable has no WebSocket API. Only after permission, run the bundled WSS
// transport in a non-presented WebView. Only sealed peer packets cross this bridge.
async function relayJoin(pair,api){
  const permission=await ask('本次加密中转','检测到 ZJR1 中转码。双方将互传全部笔记和库内图片。通过 EMQX 和 shiftr.io 两个公共测试服务发送端到端加密内容，服务方可见 IP、时间和流量，公开频道的密文可能被保存。请保持前台，并在出码手机上确认。',['同意并开始中转']);
  if(permission.action!==0)return false;
  const transport=new WebView();
  transport.shouldAllowRequest=r=>['about:blank','wss://public.cloud.shiftr.io/','wss://broker.emqx.io:8084/mqtt'].includes(r.url);
  async function limit(task,ms){
    let timeout;
    try{
      return await Promise.race([task,new Promise((_,reject)=>{
        timeout=Timer.schedule(ms,false,()=>reject(Error('中转超时，请检查网络并重新配对。')));
      })]);
    }finally{if(timeout)timeout.invalidate();}
  }
  async function call(expression,ms){
    const code='Promise.resolve().then(()=>'+expression+').then(value=>completion(JSON.stringify({value})),()=>completion("{}"));void 0';
    const result=JSON.parse(await limit(transport.evaluateJavaScript(code,true),ms));
    if(!result.value)throw Error('未收到中转回复。请检查网络、重新创建 ZJR1 中转码，或使用离线加密包。');
    return result.value;
  }
  try{
    await limit(transport.loadHTML(__TRANSPORT__),7500);
    const key=JSON.stringify(Array.from(pair.key));
    await call('(window.channel=ZhijingRelay.connect({key:new Uint8Array('+key+')},false,null,()=>{}),channel.ready.then(()=>true))',29000);
    await engine().ZhijingPeers.join(pair,api,packet=>call('channel.post('+JSON.stringify(packet)+')',65000));
    return true;
  }finally{
    try{await limit(transport.evaluateJavaScript('if(window.channel)channel.stop();true'),2000);}catch(_){}
  }
}
