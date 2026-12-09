using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 readonly Dictionary<string,int> rigProofTicks=new Dictionary<string,int>();
 readonly Dictionary<string,float> rigGuardRestart=new Dictionary<string,float>();
 int rigContactProofFrame=-1;

 float RigWindup(StudioTimeline action)=>Mathf.Max(4,action.ordinaryContact-12);
 float RigRecovery(StudioTimeline action)=>Mathf.Min(action.duration-8,action.ordinaryContact+8);

 MotionOwner ConnectedStride(StudioTimeline action){
  if(action==null||action.ordinaryContact<=0||action.clock!="authored60"||action.form)return null;
  var owners=session?.admission?.party?.studio_motion;
  return owners!=null&&owners.TryGetValue(action.actor,out var owner)&&
    owner.rig2d?["strideConnection"] is JObject?owner:null;
 }

 IEnumerable<MotionFrame> StrideTextures(StudioTimeline action, MotionOwner owner){
  var footwork=owner.rig2d["footwork"];
  foreach(var clipId in new[]{owner.slots["run"],(string)footwork?["retreatClip"],action.clip,
                                "rig2d-receive-f3","rig2d-receive-f22"}){
   if(clipId==null||!owner.clips.TryGetValue(clipId,out var clip))continue;
   foreach(var sprite in clip.frames)yield return sprite;
  }
 }

 int[] StrideExposures(StudioTimeline action){
  int ready=(int)RigWindup(action), withdrawn=(int)RigRecovery(action);
  return new[]{1,2,3,4,ready-1,ready,withdrawn,withdrawn+1,action.duration-1}.Distinct().OrderBy(x=>x).ToArray();
 }

 JObject ActiveFootwork(Unit unit){
  var owners=session?.admission?.party?.studio_motion;
  return owners!=null&&owners.TryGetValue(unit.unit_id,out var owner)?owner.rig2d?["footwork"] as JObject:null;
 }

 float FootworkPhase(StudioTimeline action,bool returning){
  float boundary=returning?RigRecovery(action):0;
  float length=returning?action.duration-1-boundary:RigWindup(action);
  return Mathf.Clamp01((studioTick-boundary)/Mathf.Max(1,length));
 }

 float FootworkTravel(JArray beats,float phase){
  float at=phase*100;
  for(int i=1;i<beats.Count;i++){
   var right=beats[i];
   if(at>(float)right["at"])continue;
   var left=beats[i-1];
   float progress=Mathf.InverseLerp((float)left["at"],(float)right["at"],at);
   return Mathf.SmoothStep((float)left["travel"],(float)right["travel"],progress)/100;
  }
  return (float)beats[beats.Count-1]["travel"]/100;
 }

 bool TryRigPin(Unit unit,string pin,string pose,int tick,out Vector2 offset){
  offset=Vector2.zero;
  var owners=session?.admission?.party?.studio_motion;
  if(owners==null||!owners.TryGetValue(unit.unit_id,out var owner)||owner.rig2d?[pin] is not JObject point||
    !owner.clips.TryGetValue(StudioPoseSlot(owner,unit,pose),out var clip))return false;
  var frame=MotionFrameAt(clip.frames,tick);
  if(frame==null)return false;
  var image=MotionTexture(frame.asset,frame.file,owner.bundle);
  if(!image)return false;
  float scale=BattleActorHeight(unit)/image.height;
  float units=(float?)point["scale"]??1;
  offset=new Vector2(((float)point["x"]/units*image.width-(frame.pivotX??image.width*.5f))*scale,
   ((float)point["y"]/units*image.height-(frame.pivotY??image.height*.91f))*scale);
  if(unit.side=="ENEMY")offset.x=-offset.x;
  return true;
 }

 Vector2 RigApproach(Unit unit,Vector2 home,Frame frame){
  var action=studioPlaying;
  if(action==null||action.ordinaryContact<=0||unit.unit_id!=action.actor)return home;
  // Resolve only the presentation destination. The battle command retains its original targets.
  var cast=action.stage_frame??frame;
  var target=cast.units.FirstOrDefault(v=>v.unit_id==action.target&&v.side!=unit.side)
    ??cast.units.Where(v=>v.side!=unit.side&&v.hp>0).OrderBy(v=>v.slot).FirstOrDefault();
  if(target==null)return home;
  var destination=Foot(target);
  float t=studioTick<RigWindup(action)?studioTick/RigWindup(action):
   studioTick<=RigRecovery(action)?1:1-(studioTick-RigRecovery(action))/(action.duration-RigRecovery(action));
  float travel=Mathf.SmoothStep(0,1,t);
  var footwork=ActiveFootwork(unit);
  bool returning=studioTick>RigRecovery(action);
  var beats=footwork?[returning?"retreat":"advance"] as JArray;
  if(beats!=null && (returning||studioTick<RigWindup(action)))travel=FootworkTravel(beats,FootworkPhase(action,returning));
  if(action.clock=="authored60"&&TryRigPin(unit,"strikePin","attack",action.ordinaryContact,out var strike)){
   if(!TryRigPin(target,"hurtPin","hurt",0,out var hurt))
    hurt=new Vector2(Mathf.Sign(home.x-destination.x)*.2f,-.52f)*BattleActorHeight(target);
   Vector2 contact=destination+hurt;
   Vector2 foot=Vector2.Lerp(home,contact-strike,travel);
   if(ubCinemaQaDirectory!=null&&studioTick==action.ordinaryContact&&Event.current.type==EventType.Repaint&&rigContactProofFrame!=Time.frameCount){
    rigContactProofFrame=Time.frameCount;
    var proof=new JObject{["actor"]=unit.unit_id,["target"]=target.unit_id,["tick"]=studioTick,["unityFrame"]=Time.frameCount,
     ["strikeX"]=foot.x+strike.x,["strikeY"]=foot.y+strike.y,["hurtX"]=contact.x,["hurtY"]=contact.y};
    File.AppendAllText(Path.Combine(ubCinemaQaDirectory,"rig-contact.jsonl"),proof.ToString(Newtonsoft.Json.Formatting.None)+Environment.NewLine);
   }
   return foot;
  }
  float separation=(BattleActorHeight(unit)+BattleActorHeight(target))*.53f;
  float distance=Mathf.Max(0,Mathf.Abs(destination.x-home.x)-separation);
  return home+new Vector2(Mathf.Sign(destination.x-home.x)*distance,
   Mathf.Clamp(destination.y-home.y,-26,26)*Mathf.Clamp01(distance/150f))*travel;
 }

 bool DrawOrdinaryRig(Unit unit,Vector2 foot){
  var owners=session?.admission?.party?.studio_motion;
  var action=studioPlaying;
  if(owners==null||!owners.TryGetValue(unit.unit_id,out var owner))return false;
  bool returning=studioTick>RigRecovery(action);
  bool keepGuard=returning&&((bool?)owner.rig2d?["returnToGuard"]??false);
  bool moving=studioTick<RigWindup(action)||returning;
  string pose=moving?"run":"attack";
  var footwork=owner.rig2d?["footwork"];
  string clipId=returning?(string)footwork?["retreatClip"]:null;
  if(!owner.clips.TryGetValue(clipId??StudioPoseSlot(owner,unit,pose),out var clip))return false;
  int duration=clip.frames.Sum(frame=>frame.ticks);
  int at=studioTick;
  if(moving)at=footwork!=null?Mathf.RoundToInt(FootworkPhase(action,returning)*(duration-1)):studioTick*3%Math.Max(1,duration);
  else if(studioTick<=action.ordinaryContact)
   at=Mathf.RoundToInt(Mathf.Lerp(0,action.ordinaryContact,(studioTick-RigWindup(action))/(action.ordinaryContact-RigWindup(action))));
  else
   at=Mathf.RoundToInt(Mathf.Lerp(action.ordinaryContact,duration-1,
    (studioTick-action.ordinaryContact)/(RigRecovery(action)-action.ordinaryContact)));
  if(keepGuard&&footwork==null)at=duration-1-at;
  if(presentationMotion=="none")at=moving?0:action.ordinaryContact;
  bool mirror=(unit.side=="ENEMY")!=(returning&&!keepGuard);
  bool earlyRun=studioEarlyHitTick==3&&!returning&&moving;
  bool earlyAttack=studioEarlyHitTick==22&&!moving;
  if((earlyRun||earlyAttack)&&owner.clips.TryGetValue("rig2d-receive-f"+studioEarlyHitTick,out var early)){
   var color=GUI.color;
   try{
    if(studioTick==studioEarlyHitTick)GUI.color=color*new Color(1f,.74f,.74f,1f);
    if(DrawMotionSprite(early.frames,at,foot,BattleActorHeight(unit),owner.bundle,mirror,unit,
       earlyRun?"run-react-f3":"attack-react-f22"))return true;
   }finally{GUI.color=color;}
  }
  if(!moving&&StudioReaction(unit)&&
     owner.clips.TryGetValue("rig2d-ordinary-reaction",out var reaction)){
   var color=GUI.color;
   try{
    if(studioTick==action.ordinaryContact)GUI.color=color*new Color(1f,.74f,.74f,1f);
    if(DrawMotionSprite(reaction.frames,at,foot,BattleActorHeight(unit),owner.bundle,
       mirror,unit,"attack-react"))return true;
   }finally{GUI.color=color;}
  }
  return DrawMotionSprite(clip.frames,at,foot,BattleActorHeight(unit),owner.bundle,mirror,unit,pose);
 }

 void WriteRigPoseProof(Unit unit,string pose,string file,Vector2 foot){
  if(rigProofTicks.TryGetValue(unit.unit_id,out var prior)&&prior==Time.frameCount)return;
  rigProofTicks[unit.unit_id]=Time.frameCount;
  var info=new JObject{
   ["unit"]=unit.unit_id,["pose"]=pose,["asset"]=file,["tick"]=studioTick,["unityFrame"]=Time.frameCount,
   ["x"]=Mathf.RoundToInt(foot.x),["y"]=Mathf.RoundToInt(foot.y)};
  File.AppendAllText(Path.Combine(ubCinemaQaDirectory,"rig-poses.jsonl"),
   info.ToString(Newtonsoft.Json.Formatting.None)+Environment.NewLine);
 }
}
