// A status line lives inside the existing Markdown entry, so it travels with
// the note even during an offline export. Read old entries without migrating them.
function jotModel(F){
  const labels=['未润色','已润色','已废弃'];
  const line=/^> 随记状态 · (未润色|已润色|已废弃) · (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [+-]\d\d:\d\d)(?: · (.+))?$/;
  const cache=new WeakMap();
  function entries(doc){
    if(!doc||!F.isDraft(doc))return [];
    if(cache.get(doc)?.content===doc.content)return cache.get(doc).rows;
    const rows=F.records(doc).map(item=>{
      const lines=item.body.split(/\r?\n/);
      const meta=line.exec(lines[0]);
      if(meta)lines.shift();
      return {...item,doc,body:lines.join('\n').trim(),stage:meta?labels.indexOf(meta[1]):0,
        changed:meta?meta[2]:item.timestamp,target:meta?.[3]||''};
    });
    cache.set(doc,{content:doc.content,rows});
    return rows;
  }
  function now(){return F.timestamp(new Date());}
  function block(item){
    const title=item.title.trim();
    if(!title)throw Error('请先写一个问题或标题。');
    if(/[\n\r]/.test(title)||Array.from(title).length>180)throw Error('标题请使用不超过 180 字的单行文字。');
    const meta='> 随记状态 · '+labels[item.stage]+' · '+item.changed+(item.target?' · '+item.target.replace(/[\r\n]/g,' '):'');
    return F.entry({id:item.id,title,body:meta+(item.body.trim()?'\n\n'+item.body.trim():''),time:item.timestamp});
  }
  function add(docs,platform,title,body,id){
    const base=F.deviceFile(platform);
    let name=base, n=1, prior;
    while((prior=docs.find(d=>d.name===name))&&!F.isDraft(prior))name=base.slice(0,-3)+' ('+(++n)+').md';
    const timestamp=now();
    const content=(prior?.content||F.header(name)).trimEnd()+'\n\n'+block({id:id(),title,body,stage:0,timestamp,changed:timestamp});
    const doc=prior?{...prior,content}:{name,id:id(),content,demo:false,createdAt:Date.now()};
    return prior?docs.map(d=>d===prior?doc:d):docs.concat(doc);
  }
  function update(doc,items){
    const lines=doc.content.split('\n');
    for(const e of items.slice().sort((a,b)=>b.start-a.start)){
      if(e.doc!==doc||!lines[e.start].includes(':'+e.id+' -->'))throw Error('随记已变动，请重新打开。');
      lines.splice(e.start,e.end-e.start+1,block(e).trimEnd());
    }
    return {...doc,content:lines.join('\n')};
  }
  function discard(doc){
    const rows=entries(doc).filter(e=>e.stage!==2);
    const changed=now();
    return rows.length?update(doc,rows.map(e=>({...e,stage:2,changed}))):doc;
  }
  function find(doc,index){
    const rows=entries(doc);
    let lo=0,hi=rows.length;
    while(lo<hi){const m=(lo+hi)>>1;if(rows[m].start<=index)lo=m+1;else hi=m;}
    const item=rows[lo-1];
    return item&&index<=item.end?item:null;
  }
  function rank(results,docs){
    const byId=new Map(docs.map(doc=>[doc.id,doc]));
    const first=[],last=[];
    for(const r of results){
      const doc=byId.get(r.documentId);
      const q=doc&&find(doc,r.startLine);
      if(doc&&F.isDraft(doc)&&r.level===1&&entries(doc).length&&!r.matchDetails?.some(d=>d.inTitle))continue;
      (q?.stage===2?last:first).push(r);
    }
    return first.concat(last);
  }
  return {now,block,entries,labels,add,update,discard,find,rank};
}
