/* Injected before the Android page loads. Scriptable requests chunks via completion(). */
(function(root) {
  'use strict';
  let receiver, timer, start=0;
  const pending=[];
  function flush() {
    if (!receiver || !pending.length) return;
    clearTimeout(timer);
    const data=pending[0], callback=receiver;
    receiver=null;
    let end=Math.min(data.length,start+160000);
    if (end<data.length && /[\ud800-\udbff]/.test(data[end-1])) end--;
    const text=data.slice(start,end);
    start=end;
    const last=end===data.length;
    if(last) { pending.shift(); start=0; }
    callback({text,last});
  }
  root.ZJScriptable={next(callback) {
    receiver=callback;
    timer=setTimeout(()=>{ receiver=null;callback(null); },1500);
    flush();
  }};
  root.ZhijingPlatform={postMessage(text) {pending.push(text);flush();}};
})(window);
