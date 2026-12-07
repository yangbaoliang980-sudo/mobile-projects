'use strict';
const fs=require('node:fs');
const path=require('node:path');
const P=require('./protocol.js');
const {CHUNK,MAX_SIZE,MAX_CATALOG}=P.FILE;
const fingerprint=/^[A-Za-z0-9_-]{43}$/;

function create(root,writeJSON){
  const indexPath=path.join(root,'catalog.json');
  let index;

  function load(){
    if(index) return;
    fs.mkdirSync(root,{recursive:true});
    index=Object.assign(Object.create(null),fs.existsSync(indexPath)?JSON.parse(fs.readFileSync(indexPath,'utf8')):{});
  }

  function persist(next){writeJSON(indexPath,next);index=next;}
  function location(key,rev,suffix){return path.join(root,key+'.'+rev+'.'+suffix);}
  function bytesAt(file){return fs.existsSync(file)?fs.statSync(file).size:0;}

  function identity(request){
    const {key,rev}=request;
    if(typeof key!=='string'||typeof rev!=='string'||!fingerprint.test(key)||!fingerprint.test(rev))throw Error('笔记文件标识无效。');
    return {key,rev};
  }

  function verifyOffer(request){
    const {key,rev}=identity(request);
    const {device,size}=request;
    if(!Number.isSafeInteger(size)||size<1||size>MAX_SIZE)throw Error('笔记文件超出同步容量。');
    const before=index[key];
    if(before&&(before.owner!==device||before.source&&before.source!==request.role))throw Error('笔记文件来源不匹配。');
    if(!before&&Object.keys(index).length>=MAX_CATALOG)throw Error('笔记同步目录已达到容量上限。');
    return {key,rev,device,size,before,role:request.role};
  }

  function finish({key,rev,device,size,before,role},source){
    const data=fs.readFileSync(source);
    if(data.length!==size||P.digest(data)!==rev){
      if(source===location(key,rev,'part'))fs.unlinkSync(source);
      throw Error('笔记文件内容校验失败。');
    }
    const complete=location(key,rev,'bin');
    if(source!==complete)fs.renameSync(source,complete);
    const next={...index,[key]:{rev,size,owner:device,source:role,publishedAt:Date.now(),received:[]}};
    persist(next);
    if(before&&before.rev!==rev){
      try{fs.unlinkSync(location(key,before.rev,'bin'));}catch(error){if(error.code!=='ENOENT')console.error('清理旧同步缓存未完成。');}
    }
    return {offset:size,complete:true};
  }

  function offer(request){
    const info=verifyOffer(request);
    if(info.before?.rev===info.rev)return {offset:info.size,complete:true};
    const complete=location(info.key,info.rev,'bin');
    if(fs.existsSync(complete))return finish(info,complete);
    const part=location(info.key,info.rev,'part');
    const offset=bytesAt(part);
    if(offset>info.size)throw Error('笔记文件分段长度无效。');
    if(offset===info.size)return finish(info,part);
    return {offset,complete:false};
  }

  function write(request){
    const info=verifyOffer(request);
    if(info.before?.rev===info.rev)return {offset:info.size,complete:true};
    const complete=location(info.key,info.rev,'bin');
    if(fs.existsSync(complete))return finish(info,complete);
    const part=location(info.key,info.rev,'part');
    const offset=bytesAt(part);
    if(!Number.isSafeInteger(request.offset)||request.offset<0||request.offset>info.size||offset>info.size)throw Error('笔记文件分段位置无效。');
    if(offset!==request.offset)return {offset,complete:false};
    const data=P.decode(request.data,Math.ceil(CHUNK*4/3));
    if(!data.length||data.length>CHUNK||offset+data.length>info.size)throw Error('笔记文件分段超出容量。');
    fs.appendFileSync(part,data,{flush:true});
    const end=offset+data.length;
    return end===info.size ? finish(info,part) : {offset:end,complete:false};
  }

  function pull(request){
    const {key,rev}=identity(request);
    const row=index[key];
    if(!row||row.rev!==rev)return {stale:true};
    if(!allowedToRead(row,request.device,request.role,request.direction))return {paused:true};
    const {offset}=request;
    if(!Number.isSafeInteger(offset)||offset<0||offset>=row.size)throw Error('笔记文件读取位置无效。');
    const length=Math.min(CHUNK,row.size-offset);
    const data=Buffer.alloc(length);
    const fd=fs.openSync(location(key,rev,'bin'),'r');
    try{if(fs.readSync(fd,data,0,length,offset)!==length)throw Error('笔记文件读取未完成。');}
    finally{fs.closeSync(fd);}
    return {data:P.encode(data),offset,size:row.size};
  }

  function acknowledge(request){
    if(!Array.isArray(request.items)||request.items.length>40)throw Error('笔记文件回执无效。');
    const next={...index};
    let changed=false;
    for(const item of request.items){
      const {key,rev}=identity(item||{});
      const row=next[key];
      if(!row||row.rev!==rev||row.owner===request.device||row.received.includes(request.device))continue;
      if(row.received.length>=32)throw Error('笔记文件的同步设备已达上限。');
      const comparison=request.withComparison?P.matchDetails(item.comparison):undefined;
      next[key]={...row,received:[...row.received,request.device],
        ...(comparison?{comparisons:{...row.comparisons,[request.device]:comparison}}:{})};
      changed=true;
    }
    if(changed)persist(next);
    return {ok:true};
  }

  function allowedToRead(row,device,role,direction){
    if(row.owner===device)return false;
    if(direction===P.DIRECTION.BOTH)return true;
    return row.source===(role==='phone'?'desktop':'phone')&&P.canSend(direction,row.source);
  }

  function catalog(device,role,direction,withComparison){
    let next;
    for(const [key,row] of Object.entries(index)){
      if(row.owner!==device||row.source)continue;
      next||={...index};
      next[key]={...row,source:role};
    }
    if(next)persist(next);
    const rows=Object.entries(index);
    const deferred=direction!==P.DIRECTION.BOTH&&P.canReceive(direction,role)?rows.filter(([,row])=>row.owner!==device&&!row.source).length:0;
    return {deferred,files:rows.filter(([,row])=>row.owner===device||allowedToRead(row,device,role,direction))
      .map(([key,row])=>({key,rev:row.rev,size:row.size,own:row.owner===device,confirmed:row.received.includes(device),targets:row.received.length,
        owner:row.owner,source:row.source,publishedAt:row.publishedAt,
        ...(withComparison&&row.comparisons?.[device]?{comparison:row.comparisons[device]}:{})}))};
  }

  return (request,role,direction)=>{
    if(!request||!P.isId(request.device))throw Error('笔记文件同步设备无效。');
    load();
    const from={...request,role,direction};
    switch(request.op){
      case 'catalog':return catalog(request.device,role,direction,request.withComparison);
      case 'offer':return P.canSend(direction,role)?offer(from):{paused:true};
      case 'write':return P.canSend(direction,role)?write(from):{paused:true};
      case 'pull':return pull(from);
      case 'ack':return acknowledge(from);
      default:throw Error('未知的笔记文件同步操作。');
    }
  };
}

exports.create=create;
