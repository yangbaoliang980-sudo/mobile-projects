(function (root) {
  'use strict';
  const nacl = typeof module === 'object' && module.exports ? require('../vendor/tweetnacl-1.0.3.js') : root.nacl;
  const encoder = new TextEncoder();
  const decoder = new TextDecoder('utf-8', { fatal: true });
  const PORT = 47276;
  const MAX_PACKET = 20 * 1024 * 1024;
  const MAX_NOTE_LENGTH = 10 * 1024 * 1024;
  const ID = /^[A-Za-z0-9_-]{1,100}$/;
  const TIME = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} [+-]\d{2}:\d{2}$/;
  const STATUS = Object.freeze({ SENT: 1, DELIVERED: 2, ORGANIZED: 3 });
  const DIRECTION = Object.freeze({ BOTH: 'both', PHONE:'phone-to-desktop', DESKTOP:'desktop-to-phone' });
  const isDirection = value => Object.values(DIRECTION).includes(value);
  const canSend = (direction, role) => direction === DIRECTION.BOTH || direction === (role === 'phone' ? DIRECTION.PHONE : DIRECTION.DESKTOP);
  const canReceive = (direction, role) => canSend(direction,role === 'phone' ? 'desktop' : 'phone');

  function encode(bytes) {
    if (typeof Buffer !== 'undefined') return Buffer.from(bytes).toString('base64url');
    let value = '';
    for (let i = 0; i < bytes.length; i += 0x4000) value += String.fromCharCode(...bytes.subarray(i, i + 0x4000));
    return btoa(value).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }

  function decode(text, max = MAX_PACKET) {
    if (typeof text !== 'string' || text.length > max || !/^[A-Za-z0-9_-]+$/.test(text)) throw Error('同步数据格式无效。');
    if (typeof Buffer !== 'undefined') return new Uint8Array(Buffer.from(text, 'base64url'));
    const binary = atob(text.replace(/-/g, '+').replace(/_/g, '/'));
    return Uint8Array.from(binary, letter => letter.charCodeAt(0));
  }

  function privateIPv4(address) {
    if (!/^(?:\d{1,3}\.){3}\d{1,3}$/.test(address)) return false;
    const parts = address.split('.').map(Number);
    const [a,b] = parts;
    return parts.every((n,i) => n <= 255 && String(n) === address.split('.')[i])
      && (a === 10 || a === 192 && b === 168 || a === 172 && b >= 16 && b <= 31);
  }

  function pairCode(host, port, server, key) {
    return 'ZJ1@' + host + ':' + port + '/' + server + '/' + encode(key);
  }

  function parsePair(value) {
    const match = /^ZJ1@((?:\d{1,3}\.){3}\d{1,3}):(\d{1,5})\/([A-Za-z0-9_-]{22})\/([A-Za-z0-9_-]{43})$/.exec(String(value).trim());
    if (!match || !privateIPv4(match[1]) || +match[2] < 1 || +match[2] > 65535) throw Error('请粘贴电脑接收程序显示的完整局域网配对码。');
    return { host: match[1], port: +match[2], server: match[3], key: decode(match[4],43) };
  }

  function parseQrPair(value) {
    const match=/^ZJQ1@((?:\d{1,3}\.){3}\d{1,3}):(\d{1,5})\/([A-Za-z0-9_-]{22})\/([A-Za-z0-9_-]{43})$/.exec(String(value).trim());
    if(!match||!privateIPv4(match[1])||+match[2]<1||+match[2]>65535)throw Error('临时配对码格式无效，请重新扫描。');
    return {host:match[1],port:+match[2],id:match[3],key:decode(match[4],43)};
  }

  function seal(kind, data, key, replyTo = '') {
    const nonce = nacl.randomBytes(nacl.secretbox.nonceLength);
    const bytes = encoder.encode(JSON.stringify({ kind, replyTo, data }));
    if (bytes.byteLength > (MAX_PACKET * 3 / 4) - 128) throw Error('这批随记超过单次同步容量。');
    return { nonce: encode(nonce), data: encode(nacl.secretbox(bytes, nonce, key)) };
  }

  function open(packet, kind, key, replyTo = '') {
    const nonce = decode(packet?.nonce, 32);
    if (nonce.length !== nacl.secretbox.nonceLength) throw Error('同步请求格式无效。');
    const result = nacl.secretbox.open(decode(packet?.data), nonce, key);
    if (!result) throw Error('配对码不匹配或数据校验失败。');
    const value = JSON.parse(decoder.decode(result));
    if (value.kind !== kind || value.replyTo !== replyTo || !value.data || typeof value.data !== 'object') throw Error('同步响应与本次请求不匹配。');
    return value.data;
  }

  function isEntry(value) {
    return value != null && isId(value.id) && typeof value.title === 'string' && value.title.length > 0 && value.title.length <= 350
      && !/[\r\n]/.test(value.title) && TIME.test(value.timestamp) && typeof value.body === 'string'
      && value.body.trim().length > 0 && value.body.length <= MAX_NOTE_LENGTH;
  }
  function isId(value) { return typeof value === 'string' && ID.test(value) && !['__proto__', 'constructor', 'prototype'].includes(value); }
  function randomId() { return encode(nacl.randomBytes(16)); }
  function digest(bytes) { return encode(nacl.hash(bytes).subarray(0,32)); }

  function matchDetails(value){
    if(value===undefined)return undefined;
    const count=n=>Number.isInteger(n)&&n>=0&&n<=12000000;
    const label=s=>typeof s==='string'&&s.length>0&&s.length<=1000;
    if(!value||!label(value.name)||!label(value.localName))throw Error('笔记比对回执无效。');
    const {name,localName}=value;
    if(value.kind==='exact'||value.kind==='sameContent')return {kind:value.kind,name,localName};
    const {score,hunks,total,added,removed,limited,attachmentChanged,resultName,action}=value;
    if(value.kind!=='different'||!(score===null||count(score)&&score<=100)||!Array.isArray(hunks)||hunks.length>4||
      ![total,added,removed].every(count)||!label(resultName)||!['kept','updated'].includes(action)||
      !hunks.every(h=>h&&[h.localLine,h.incomingLine,h.removed,h.added].every(count)&&
        [h.local,h.incoming].every(s=>typeof s==='string'&&s.length<=240)))throw Error('笔记差异回执无效。');
    return {kind:'different',name,localName,resultName,action,score,total,added,removed,limited:limited===true,
      attachmentChanged:attachmentChanged===true,hunks:hunks.map(({localLine,incomingLine,removed,added,local,incoming})=>
        ({localLine,incomingLine,removed,added,local,incoming}))};
  }

  const FILE = Object.freeze({ CHUNK:384*1024, MAX_SIZE:96*1024*1024, MAX_CATALOG:4000 });
  const api = Object.freeze({ PORT, MAX_PACKET, STATUS, FILE, DIRECTION, isDirection, canSend, canReceive, privateIPv4, pairCode, parsePair, parseQrPair, encode, decode, seal, open, isId, isEntry, randomId, digest,matchDetails });
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.ZhijingLanProtocol = api;
})(globalThis);
