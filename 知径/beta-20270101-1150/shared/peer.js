/* One foreground session. The Android host decides the merge, both phones check the result. */
(function (root) {
  'use strict';
  const P = root.ZhijingLanProtocol;
  const CHUNK = 128 * 1024, MAX = 48 * 1024 * 1024;
  const hash = text => P.digest(new TextEncoder().encode(text));
  const valid = key => typeof key === 'string' && /^[A-Za-z0-9_-]{43}$/.test(key);
  function check(ok, message = '手机同步数据不完整，请重新配对。') {
    if (!ok) throw Error(message);
  }

  function invite(ip, port) {
    const secret = P.randomId() + '.' + P.randomId();
    return 'ZJM1@' + ip + ':' + port + '/' + secret;
  }
  function relayInvite() {
    return 'ZJR1@'+P.randomId()+'.'+P.randomId();
  }
  function parse(code) {
    code=String(code||'').replace(/[\s\u200B\uFEFF]/g,'');
    if(code.startsWith('ZJF1@'))throw Error('这是文件口令，请选择「离线加密包」导入文件。');
    if(code.startsWith('ZJ1@'))throw Error('这是电脑配对码。请在「手机互传」中创建 ZJR1 中转码。');
    const relay=/^ZJR1@([A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{22})$/.exec(code.trim());
    if(relay)return {relay:true,key:P.decode(hash('zhijing-relay-v1/'+relay[1]))};
    const m = /^ZJM1@([0-9.]+):([0-9]{4,5})\/([A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{22})$/.exec(code.trim());
    check(m && P.privateIPv4(m[1]) && +m[2] >= 1024 && +m[2] <= 65535, '请重新复制完整的 ZJR1 中转码或 ZJM1 直连码。');
    return {host:m[1], port:+m[2], key:P.decode(hash('zhijing-mobile-v1/' + m[3]))};
  }

  function record(doc) {
    const key = hash(doc.relativePath || doc.name);
    const assets = Object.entries(doc.attachments || {}).sort(([a],[b])=>a<b?-1:a>b?1:0)
      .map(([path,v])=>[path,v.mime,hash(v.data)]);
    return {key, assets:JSON.stringify(assets), rev:hash(JSON.stringify([doc.name,hash(doc.content),assets])), doc};
  }
  function index(docs) {
    const map = new Map();
    for (const doc of docs) {
      if (doc.demo) continue;
      const row = record(doc);
      check(!map.has(row.key),'同一路径有多份笔记，请先给其中一份改名：' + doc.name);
      map.set(row.key,row);
    }
    return map;
  }
  const revisions = map => Array.from(map, ([key,item])=>[key,item.rev]);
  function catalog(entries) {
    check(Array.isArray(entries) && entries.length <= 1000);
    const out = new Map();
    for (const pair of entries) {
      check(Array.isArray(pair) && valid(pair[0]) && valid(pair[1]) && !out.has(pair[0]));
      out.set(pair[0],pair[1]);
    }
    return out;
  }

  function conflict(map, row, reserved) {
    const renamed = (value, n) => value.replace(/(\.[^./]+)?$/, '（冲突副本 ' + row.rev.slice(0,8) +
      (n ? '-' + n : '') + '）$1');
    for (let i = 0; i < 1000; i++) {
      const doc = {...row.doc, name:renamed(row.doc.name,i)};
      if (doc.relativePath) doc.relativePath = renamed(doc.relativePath,i);
      const other = record(doc);
      if (map.get(other.key)?.rev === other.rev) return;
      if (!map.has(other.key) && !reserved.has(other.key)) {
        map.set(other.key,other);
        return;
      }
    }
    throw Error('无法为冲突副本分配文件名。');
  }

  // No timestamp comparison. Only replace a local version known to be unchanged.
  // Compare presentation differences only when both revisions look new.
  // Keep the original wire digest and the host's exact bytes.
  function equivalent(a,b){
    const text=s=>s.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n').replace(/\n$/,'');
    return a.doc.name===b.doc.name && a.assets===b.assets && text(a.doc.content)===text(b.doc.content);
  }
  function merge(local, incoming, remote, base) {
    const result = new Map(local);
    let conflicts = 0;
    for (const [key,row] of incoming) {
      const mine = local.get(key);
      if (!mine || mine.rev === base[key]) result.set(key,row);
      else if (row.rev !== mine.rev && row.rev !== base[key]) {
        if(equivalent(mine,row))continue;
        const size=result.size;
        conflict(result,row,remote);
        if(result.size>size)conflicts++;
      }
    }
    return {result,conflicts};
  }

  function materialize(before, after, docs) {
    const next = docs.filter(d=>d.demo);
    let changed = 0;
    for (const [key,item] of after) {
      const old = before.get(key);
      if (old?.rev === item.rev) next.push(old.doc);
      else {
        next.push({...item.doc, id:old?.doc.id || 'peer-' + P.randomId(), demo:false});
        changed++;
      }
    }
    root.ZhijingImports.validateDocuments(next);
    return {next,changed};
  }

  function memory(data) {
    return {id:P.isId(data?.id) ? data.id : P.randomId(), peers:data?.peers || {}};
  }
  function remember(history, id, rows) {
    const peers = Object.entries(history.peers).filter(([peer])=>peer!==id).slice(-5);
    peers.push([id,Object.fromEntries(rows)]);
    return {id:history.id, peers:Object.fromEntries(peers)};
  }

  function assembler(expected) {
    let parts = [], length = 0, total = 0;
    const received = new Map();
    function append({key,offset,text,last}) {
      check(expected.has(key) && !received.has(key) && offset === length &&
            typeof text === 'string' && text.length && text.length <= CHUNK && typeof last === 'boolean');
      length += text.length;
      total += text.length;
      check(length <= MAX && total <= 168 * 1024 * 1024,'接收的数据超过本地笔记库容量。');
      parts.push(text);
      if (!last) return;
      const [doc] = root.ZhijingImports.validateDocuments([JSON.parse(parts.join(''))]);
      check(!doc.demo);
      const row = record(doc);
      check(row.key===key && row.rev===expected.get(key),'笔记校验失败，原文件已保留。');
      received.set(key,row);
      parts = [];
      length = 0;
    }
    return {append, finish() {
      check(!length && received.size === expected.size);
      return received;
    }};
  }

  function host(pair, api) {
    let phase='hello', client, seq=0, view, requested, incoming, ready, prepared;
    let output, offset=0, sending, sent=0, outgoing;
    const history=api.history;
    async function apply(msg) {
      if (phase==='hello') {
        check(msg.op==='hello' && P.isId(msg.device) && msg.device!==history.id);
        client=msg.device;
        view=api.snapshot();
        const local=index(view);
        const remote=catalog(msg.rows);
        const base=history.peers[client] || {};
        const want=new Map([...remote].filter(([key,rev])=>{
          const mine=local.get(key);
          return !mine || (mine.rev!==rev && rev!==base[key]);
        }));
        check(await api.accept(remote.size, local.size),'安卓端已取消本次互传。');
        phase='upload';
        requested=[...want.keys()];
        incoming=assembler(want);
        ready=()=>{
          const {result,conflicts}=merge(local,incoming.finish(),remote,base);
          const update=materialize(local,result,view);
          const rows=revisions(result);
          outgoing=rows.filter(([key,rev])=>remote.get(key)!==rev).map(([key])=>key);
          return {result,rows,conflicts,update};
        };
        return {device:history.id, want:requested};
      }
      if (phase==='upload' && msg.op==='put') {
        incoming.append(msg);
        api.progress('正在接收对方的笔记');
        return {};
      }
      if (phase==='upload' && msg.op==='prepare') {
        prepared=ready();
        phase='download';
        return {rows:prepared.rows, conflicts:prepared.conflicts};
      }
      if (phase==='download' && msg.op==='get') {
        check(outgoing[sent]===msg.key && msg.offset===offset);
        if (!offset) {
          sending=msg.key;
          output=JSON.stringify(prepared.result.get(sending).doc);
        }
        const text=output.slice(offset, offset+CHUNK);
        offset+=text.length;
        const last=offset===output.length;
        if (last) {offset=0;sent++;output=null;}
        api.progress('正在发送笔记 · '+(sent+(last?0:1))+' / '+outgoing.length);
        return {key:sending,offset:msg.offset,text,last};
      }
      if (phase==='download' && msg.op==='commit') {
        check(sent===outgoing.length && !offset);
        await api.commit(view,prepared.update);
        phase='confirm';
        api.progress('本机已保存，等待对方确认');
        return {changed:prepared.update.changed};
      }
      if (phase==='confirm' && msg.op==='ack') {
        await api.save(remember(history,client,prepared.rows));
        phase='done';
        api.complete({changed:prepared.update.changed,other:outgoing.length,conflicts:prepared.conflicts});
        return {done:true};
      }
      throw Error('互传步骤不匹配，请重新配对。');
    }
    return async function handle(packet) {
      const msg=P.open(packet,'peer-v1',pair.key);
      check(msg.n===seq+1 && (!client || client===msg.device),'配对码已被使用。');
      seq++;
      let answer;
      try { answer=await apply(msg); }
      catch (e) {
        phase='failed';
        answer={error:e.message};
        api.fail(e.message);
      }
      return P.seal('peer-v1-reply',answer,pair.key,packet.nonce);
    };
  }

  async function join(pair,api,post) {
    const view=api.snapshot(), before=index(view), history=api.history;
    let seq=0;
    async function call(op, data={}) {
      const packet=P.seal('peer-v1',{op,device:history.id,n:++seq,...data},pair.key);
      const reply=await post(packet);
      const payload=P.open(reply,'peer-v1-reply',pair.key,packet.nonce);
      if (payload.error) throw Error(payload.error);
      return payload;
    }
    api.progress('请在创建配对码的手机上确认互传');
    const {device,want}=await call('hello',{rows:revisions(before)});
    check(P.isId(device) && device!==history.id && Array.isArray(want) && want.length<=before.size);
    for (const [i,key] of want.entries()) {
      check(before.has(key));
      const data=JSON.stringify(before.get(key).doc);
      api.progress('正在发送笔记 · '+(i+1)+' / '+want.length);
      for (let offset=0;offset<data.length;offset+=CHUNK) {
        await call('put',{key,offset,text:data.slice(offset,offset+CHUNK),last:offset+CHUNK>=data.length});
      }
    }
    const {rows,conflicts}=await call('prepare');
    const remote=catalog(rows);
    for (const key of before.keys()) check(remote.has(key),'对方缺少本机笔记，未写入。');
    const need=new Map([...remote].filter(([key,rev])=>before.get(key)?.rev!==rev));
    const incoming=assembler(need);
    let position=0;
    for (const key of need.keys()) {
      let offset=0;
      api.progress('正在接收笔记 · '+(++position)+' / '+need.size);
      while (true) {
        const part=await call('get',{key,offset});
        check(part.key===key && part.offset===offset);
        incoming.append(part);
        if (part.last) break;
        offset+=part.text.length;
      }
    }
    const result=new Map([...before,...incoming.finish()]);
    const update=materialize(before,result,view);
    api.progress('正在校验并保存两端笔记');
    const {changed}=await call('commit');
    await api.commit(view,update);
    await api.save(remember(history,device,rows));
    const ack=await call('ack');
    check(ack.done===true);
    api.complete({changed:update.changed,other:changed,conflicts});
  }
  /* FILE_TRANSPORT */
  root.ZhijingPeers=Object.freeze({invite,relayInvite,parse,host,join,memory,packFile,readFile});
})(globalThis);
