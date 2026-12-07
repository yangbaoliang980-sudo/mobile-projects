'use strict';
const P=require('./protocol.js');

function create(read,write){
  const saved=read();
  let state=P.isDirection(saved?.direction)?saved:{direction:P.DIRECTION.BOTH,repair:null};
  const seen=new Map();

  function set(next){write(next);state=next;}

  function fullAccess(role,device,id=state.full?.id){
    const job=state.full;
    if(!job||job.id!==id)return null;
    const send=P.canSend(state.direction,role);
    if(send&&job.source!==device)return null;
    if(!send&&job.target&&job.target!==device)return null;
    return { job, send };
  }

  function update(role,request){
    if(!request||!P.isId(request.device)||request.direction!==undefined&&!P.isDirection(request.direction))throw Error('同步方向或设备无效。');
    const recipient=role+':'+request.device;
    seen.set(recipient,Date.now());
    const next={...state};
    let changed=false;
    if(request.oneClick===true&&role==='phone'){
      const phones=next.phones||[];
      if(!phones.some(phone=>phone.id===request.device)){
        next.phones=[...phones.slice(-15),{id:request.device,label:request.platform==='Android'?'Android':request.platform==='iPhone'?'iPhone':'手机'}];
        changed=true;
      }
    }
    if(request.direction!==undefined&&request.direction!==state.direction){
      next.direction=request.direction;
      next.repair=null;
      next.full=null;
      changed=true;
    }
    if(request.repair===true){
      next.repair={id:P.randomId(),applied:[]};
      changed=true;
    } else if(next.repair&&request.done===next.repair.id&&!next.repair.applied.includes(recipient)){
      next.repair={...next.repair,applied:[...next.repair.applied,recipient]};
      changed=true;
    }
    const send=P.canSend(next.direction,role);
    if(request.full===true&&next.direction!==P.DIRECTION.BOTH&&(send||request.oneClick===true)){
      let peer=null;
      if(role==='desktop'&&request.oneClick===true){
        const phones=next.phones||[];
        if(request.peer&&phones.some(phone=>phone.id===request.peer))peer=request.peer;
        else if(phones.length===1)peer=phones[0].id;
        else if(phones.length>1)throw Error('请先选择要同步的手机。');
      }
      const source=send?request.device:peer;
      const target=send?peer:request.device;
      if(!next.full||next.full.received.length||source&&next.full.source&&source!==next.full.source||
        target&&next.full.target&&target!==next.full.target){
        next.full={id:P.randomId(),source,target,items:null,received:[]};
        changed=true;
      }
    }
    if(next.full&&request.oneClick===true&&!next.full.received.length){
      const field=send?'source':'target';
      if(!next.full[field]){
        next.full={...next.full,[field]:request.device};
        changed=true;
      }
    }
    if(changed)set(next);
    const repair=state.repair&&P.canReceive(state.direction,role)&&!state.repair.applied.includes(recipient)?state.repair.id:null;
    const full=fullAccess(role,request.device);
    const other=role==='phone'?'desktop':'phone';
    const peer=full?.send?full.job.target:full?.job.source;
    const view=full?{id:full.job.id,source:full.job.source,send:full.send,count:full.job.items?.length??null,
      done:full.send?full.job.received.length>0:full.job.received.includes(request.device),
      online:Date.now()-(seen.get(other+':'+peer)||0)<30000}:null;
    return {direction:state.direction,repair,...(view?{full:view}:{}),
      ...(request.oneClick===true?{phones:state.phones||[]}:{} )};
  }

  function publishFull(job,items){
    if(!job.items)set({...state,full:{...job,items}});
  }

  function finishFull(job,device){
    if(!job.received.includes(device))set({...state,full:{...job,received:[...job.received,device]}});
  }

  return {current:()=>state.direction,fullId:()=>state.full?.id,update,fullAccess,publishFull,finishFull};
}

exports.create=create;
