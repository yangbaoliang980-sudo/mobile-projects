/* Only called after per-session consent. Probe two public MQTT paths with sealed
   challenges. The first authenticated round trip wins. Never retry a note write. */
(function(root){
  'use strict';
  const P=root.ZhijingLanProtocol;
  // shiftr.io publishes this demo login at https://www.shiftr.io/try
  const routes=[
    {url:'wss://public.cloud.shiftr.io/',label:'443',login:{userName:'public',password:'public'}},
    {url:'wss://broker.emqx.io:8084/mqtt',label:'8084',login:{}}
  ];
  const offline='两条中转线路均未连通。请检查网络后重试，或改用离线加密包。';
  const lost='中转连接已断开。请核对两端笔记后重新配对。';
  function connect(pair,host,handle,fail,progress=()=>{}){
    const channel='zhijing/v1/'+P.digest(new TextEncoder().encode('room/'+P.encode(pair.key)));
    const incoming=host?'request':'response',outgoing=host?'response':'request';
    const topic=channel+'/'+incoming;
    const endpoint=(route,retried=false)=>({...route,challenge:P.randomId(),retried,ready:false,closed:false});
    const paths=routes.map(route=>endpoint(route));
    let stopped=false,connected=false,chosen=null,waiting=null,seq=0,rx=0,parts=[],active=false;
    let start,abort;
    const ready=new Promise((resolve,reject)=>{start=resolve;abort=reject;});
    const lines=()=>paths.filter(p=>p.ready&&!p.closed).map(p=>p.label).join(' / ');
    const limit=setTimeout(()=>stop(lines()?
      '本机已连 '+lines()+'，对方未回应。请核对出码端在线线路，双方需有相同线路。请保持亮屏并用新码重试，或改用离线加密包。':offline),24500);
    function release(path){
      path.closed=true;
      clearTimeout(path.restart);
      clearInterval(path.poll);
      try{if(path.client?.isConnected())path.client.disconnect();}catch(_){}
    }
    function stop(error){
      if(stopped)return;
      stopped=true;
      clearTimeout(limit);
      paths.forEach(release);
      if(!connected)abort(Error(error||'已取消连接。'));
      if(waiting){clearTimeout(waiting.timer);waiting.reject(Error(error||'连接已结束。'));waiting=null;}
      parts=[];
      if(error)fail(error);
    }
    function drop(path){
      if(stopped||path.closed)return;
      release(path);
      if(chosen===path)return stop(lost);
      // Retry only discovery. Once paired, never replay a transfer or a write.
      if(!chosen&&!path.retried){
        const index=paths.indexOf(path);
        const next=endpoint(routes[index],true);
        paths[index]=next;
        next.restart=setTimeout(()=>{if(!stopped&&!chosen&&!next.closed)open(next);},900);
      }
      if(paths.every(p=>p.closed))return stop(offline);
      if(lines())progress(host?'中转在线 · '+lines()+'。请在另一台扫码或粘贴，双方保持亮屏。':
        '本机已连 '+lines()+'，正在确认另一台手机在线…');
      else progress(path.retried?'正在等待另一条线路…':'暂未连通，正在自动重试…');
    }
    function readyOn(path){
      if(connected)return;
      connected=true;
      clearTimeout(limit);
      start(path.label);
    }
    function choose(path){
      if(stopped||path.closed||chosen)return;
      chosen=path;
      clearInterval(path.poll);
      for(const other of paths)if(other!==path)release(other);
      readyOn(path);
    }
    function emit(path,data){
      const seal=P.seal('relay-v1-'+outgoing,data,pair.key);
      path.client.send(channel+'/'+outgoing,JSON.stringify(seal),0,false);
    }
    function send(packet){
      if(stopped||!chosen)throw Error(lost);
      const raw=JSON.stringify(packet),size=40*1024,count=Math.ceil(raw.length/size);
      if(count>32)throw Error('单次数据过大，请用离线加密包。');
      seq++;
      for(let i=0;i<count;i++)emit(chosen,{seq,i,count,text:raw.slice(i*size,(i+1)*size)});
    }
    async function receive(path,message){
      if(stopped||path.closed||!path.ready||message.retained||message.destinationName!==topic||active)return;
      let part;
      try{
        if(message.payloadBytes.length>100000)return;
        part=P.open(JSON.parse(message.payloadString),'relay-v1-'+incoming,pair.key);
      }catch(_){return;}
      if(!chosen){
        if(!host){
          if(part.pong===path.challenge)choose(path);
          return;
        }
        if(typeof part.ping==='string'&&part.ping.length===22){
          try{emit(path,{pong:part.ping});}catch(_){drop(path);}
          return;
        }
      }
      if(!host&&!waiting)return;
      if(part.seq!==rx+1||part.i!==parts.length||!Number.isInteger(part.count)||part.count<1||part.count>32||
          typeof part.text!=='string'||part.text.length>65536)return;
      if(!chosen)choose(path);
      if(path!==chosen)return;
      parts.push(part.text);
      if(parts.length!==part.count)return;
      active=true;
      try{
        const packet=JSON.parse(parts.join(''));
        parts=[];rx++;
        if(host){
          const answer=await handle(packet);
          if(!stopped)send(answer);
        }else{
          const item=waiting;waiting=null;
          clearTimeout(item.timer);item.resolve(packet);
        }
      }catch(_){stop('中转中断，请重新配对并核对两端笔记。');}
      finally{active=false;}
    }
    function subscribed(path){
      if(path.closed||stopped)return;
      path.ready=true;
      if(host){
        readyOn(path);
        progress('中转在线 · '+lines()+'。请在另一台扫码或粘贴，双方保持亮屏。');
        return;
      }
      progress('本机已连 '+lines()+'，正在确认另一台手机在线…');
      function check(){
        if(stopped||chosen||path.closed)return;
        try{emit(path,{ping:path.challenge});}catch(_){drop(path);}
      }
      path.poll=setInterval(check,1600);
      check();
    }
    function open(path){
      try{
        const client=path.client=new root.Paho.Client(path.url,'zj_'+P.randomId().slice(0,19));
        client.onConnectionLost=()=>drop(path);
        client.onMessageArrived=message=>receive(path,message);
        client.connect({useSSL:true,mqttVersion:4,timeout:8,keepAliveInterval:25,cleanSession:true,reconnect:false,
          ...path.login,onFailure:()=>drop(path),
          onSuccess(){
            if(stopped||path.closed){release(path);return;}
            try{client.subscribe(topic,{qos:0,timeout:4,onFailure:()=>drop(path),onSuccess:()=>subscribed(path)});}
            catch(_){drop(path);}
          }});
      }catch(_){drop(path);}
    }
    paths.forEach(open);
    return {ready,lines,stop:()=>stop(),post:packet=>new Promise((resolve,reject)=>{
      if(stopped||waiting||!chosen)return reject(Error(lost));
      waiting={resolve,reject,timer:setTimeout(()=>stop('等待对方确认超时。请两端更新到同一版本后重新配对。'),60000)};
      try{send(packet);}catch(e){stop(e.message);}
    })};
  }
  root.ZhijingRelay={connect};
})(globalThis);
