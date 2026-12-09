using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;
public partial class Brigade {
 bool qaTogglePlayback;int qaToggleStage;
 // Explicit offline playback of persisted DEMO receipts. Never connects to a service.
 IEnumerator RunRolesTimingQA(string directory){
  InitBattlePresentation();camp=desk=false;busy=true;
  var output=qaCaptureDirectory;var results=new List<object>();
  var modes=new[]{"quick","default","slow","double","fast","reduced","none","switch"};
  foreach(var file in Directory.GetFiles(directory,"*.json").OrderBy(p=>p)){
   var replay=JsonConvert.DeserializeObject<PresentationReplay>(File.ReadAllText(file));
   foreach(var mode in modes){
    qaCaptureDirectory=Path.Combine(output,Path.GetFileNameWithoutExtension(file)+"-"+mode);Directory.CreateDirectory(qaCaptureDirectory);
    observedFrames.Clear();presentationSerial=0;qaTogglePlayback=mode=="switch";qaToggleStage=0;
    BattleTiming.Speed=mode=="quick"?.15f:mode=="slow"?1.5f:.55f;
    doubleSpeed=mode=="double";presentationMotion=mode=="fast"?"fast":mode=="reduced"?"reduced":mode=="none"?"none":"normal";
    session=replay.session;session.hand=new Card[0];session.frame=replay.steps[0].before;session.action=replay.steps[0].action;
    // Let first-use fonts/shaders render before measuring a sub-second action.
    yield return new WaitForSecondsRealtime(.6f);float start=Now;
    foreach(var step in replay.steps){
     session.frame=step.before;session.action=step.action;
     yield return AnimateAction(step.before,step.after,new Cmd{op="recover",animationAction=step.action});
     session.frame=step.after;
     if(fxBefore!=null||fxAfter!=null||fxAction!=null)throw new InvalidOperationException("Animation state leaked into next action");
     yield return new WaitForSecondsRealtime(.12f);
    }
    var actor=replay.steps[0].before.units.First(u=>u.unit_id==replay.steps[0].action.actor);
    var rig=Rig(actor);observedFrames.TryGetValue(rig.key+"/ub",out var seen);
    if(mode!="none"&&(seen==null||seen.Count<2))throw new InvalidOperationException("UB clip did not advance: "+rig.key+"/"+mode);
    if(mode=="switch"&&qaToggleStage!=2)throw new InvalidOperationException("Playback switching not exercised");
    CapturePresentation(99,"complete");yield return new WaitForEndOfFrame();
    results.Add(new{role=rig.key,mode,ub_frames=seen?.Count??0,seconds=Now-start,switched=qaToggleStage,clean_state=true});
   }
  }
  qaTogglePlayback=false;BattleTiming.EndAction();ApplyMotionSpeed();
  File.WriteAllText(Path.Combine(output,"matrix.json"),JsonConvert.SerializeObject(results,Formatting.Indented));
  Debug.Log("ROLES_TIMING_QA_COMPLETE: "+results.Count+" cases");Application.Quit();
 }
}
