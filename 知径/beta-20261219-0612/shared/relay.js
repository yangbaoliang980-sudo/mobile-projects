/* Optional, foreground-only MQTT over TLS. No key, code, name or plaintext in the topic.
   The existing peer-v1 approval, sealing and commit protocol is unchanged. */
(function(root){
  'use strict';
  const P=root.ZhijingLanProtocol;
  const service='wss://broker.emqx.io:8084/mqtt';
  const offline='中转连接失败。请检查网络，或改用离线加密包。';
  function connect(pair,host,handle,fail){
    const id='zj_'+P.randomId().slice(0,19);
    const client=new root.Paho.Client(service,id);
    const channel='zhijing/v1/'+P.digest(new TextEncoder().encode('room/'+P.encode(pair.key)));
    const incoming=host?'request':'response',outgoing=host?'response':'request';
    const topic=channel+'/'+incoming;
    let stopped=false,connected=false,waiting=null,seq=0,rx=0,parts=[],active=false;
    let start,abort;
    const ready=new Promise((resolve,reject)=>{start=resolve;abort=reject;});
    const limit=setTimeout(()=>stop(offline),16000);
    function stop(error){
      if(stopped)return;
      stopped=true;
      clearTimeout(limit);
      if(!connected)abort(Error(error||'连接已结束。'));
      if(waiting){clearTimeout(waiting.timer);waiting.reject(Error(error||'连接已结束。'));waiting=null;}
      parts=[];
      if(client.isConnected())client.disconnect();
      if(error)fail(error);
    }
    function send(packet){
      if(stopped||!connected)throw Error(offline);
      const raw=JSON.stringify(packet),size=64*1024,count=Math.ceil(raw.length/size);
      if(count>32)throw Error('单次数据过大，请用离线加密包。');
      seq++;
      for(let i=0;i<count;i++){
        const seal=P.seal('relay-v1-'+outgoing,{seq,i,count,text:raw.slice(i*size,(i+1)*size)},pair.key);
        client.send(channel+'/'+outgoing,JSON.stringify(seal),0,false);
      }
    }
    client.onConnectionLost=()=>stop(offline);
    client.onMessageArrived=async message=>{
      if(stopped||!connected||message.retained||message.destinationName!==topic||active||(!host&&!waiting))return;
      let part;
      try{
        if(message.payloadBytes.length>100000)return;
        part=P.open(JSON.parse(message.payloadString),'relay-v1-'+incoming,pair.key);
      }catch(_){return;}
      if(part.seq!==rx+1||part.i!==parts.length||!Number.isInteger(part.count)||part.count<1||part.count>32||
          typeof part.text!=='string'||part.text.length>65536)return;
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
    };
    try{
      client.connect({useSSL:true,mqttVersion:4,timeout:10,keepAliveInterval:25,cleanSession:true,reconnect:false,
        onFailure:()=>stop(offline),
        onSuccess(){
          if(stopped){client.disconnect();return;}
          client.subscribe(topic,{qos:0,timeout:5,onFailure:()=>stop(offline),onSuccess(){
            if(stopped)return;
            connected=true;clearTimeout(limit);start();
          }});
        }});
    }catch(_){stop(offline);}
    return {ready,stop:()=>stop(),post:packet=>new Promise((resolve,reject)=>{
      if(stopped||waiting)return reject(Error(offline));
      waiting={resolve,reject,timer:setTimeout(()=>stop('中转等待超时。请两端重新配对，或使用离线加密包。'),60000)};
      try{send(packet);}catch(e){stop(e.message);}
    })};
  }
  root.ZhijingRelay={connect};
})(globalThis);
