// Synchronous poll during boot. Once visible, wake up on the next user action.
(function(root) {
  'use strict';
  let receiver, timer, start=0;
  const pending=[];
  function poll() {
    if(!pending.length) return '';
    const data=pending[0];
    let end=Math.min(data.length,start+96000);
    if (end<data.length && /[\ud800-\udbff]/.test(data[end-1])) end--;
    const text=data.slice(start,end);
    start=end;
    const last=end===data.length;
    if(last){pending.shift();start=0;}
    return JSON.stringify({text,last});
  }
  function flush() {
    if (!receiver || !pending.length) return;
    clearTimeout(timer);
    const callback=receiver;
    receiver=null;
    callback(poll());
  }
  root.ZJScriptable={poll,next(callback) {
    receiver=callback;
    timer=setTimeout(()=>{receiver=null;callback('');},1500);
    flush();
  }};
  root.ZhijingPlatform={postMessage(text) {pending.push(text);flush();}};
})(window);
