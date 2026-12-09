using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 [Serializable] public class MotionFrame {public string asset,file;public int ticks;public float? pivotX,pivotY;}
 [Serializable] public class MotionEvent {public string kind,asset,file,target;public int frame,ticks;}
 [Serializable] public class MotionClip {public MotionFrame[] frames;}
 [Serializable] public class WeaponForm {
  public string name;
  public Dictionary<string,string> slots;
 }
 [Serializable] public class MotionOwner {
  public string owner,bundle;
  public Dictionary<string,string> slots;
  public Dictionary<string,MotionClip> clips;
  public JObject rig2d;
  public WeaponForm form;
 }
 [Serializable] public class StudioTimeline {
  public string id,owner,actor,name,cast,clip,kind,bundle,target,clock,contactClock;
  public int frame,duration;
  public int ordinaryContact;
  public bool form;
  public MotionEvent[] events;
  public MotionFrame[] frames;
  public JObject scene;
  public Frame stage_frame;
  public Dictionary<string,int> damageTotals;
  public JArray impactProof,roleProof;
 }

 JObject studioPreview;
 StudioTimeline studioPlaying;
 int studioTick;
 int studioPresentedUnity=-1,studioEarlyHitTick=-1;
 float studioPreviewTick,studioLastTime,studioFeedbackUntil;
 bool studioPreviewPaused,studioCompareOriginal;
 readonly Dictionary<string,string> studioHitText=new Dictionary<string,string>();
 readonly Dictionary<string,AudioClip> studioAudio=new Dictionary<string,AudioClip>();
 Frame studioVisibleFrame;
 readonly HashSet<string> studioReacting=new HashSet<string>();
 float studioReactionAt,studioSummaryUntil;
 Dictionary<string,int> studioSummary;
 string studioSummaryMode;
 bool StudioHideStudy=>studioPlaying?.scene?["cinema"]!=null&&(bool?)studioPlaying.scene["cinema"]["hideStudy"]==true;
 bool StudioShowHits=>studioPlaying?.scene?["cinema"]==null||(bool?)studioPlaying.scene["cinema"]["showHits"]==true||
  studioTick>=UbNumber(studioPlaying.scene["cinema"],"returnAt");
 bool StudioReaction(Unit unit)=>studioReacting.Contains(unit.unit_id)&&Now-studioReactionAt<.26f;

 bool SetupStudioAnimation(){
  var setting=Environment.GetEnvironmentVariable("YL_CONTENT_ANIMATION");
  var descriptor=Environment.GetEnvironmentVariable("YL_UB_PREVIEW_FILE");
  if(!string.IsNullOrEmpty(descriptor)){
   setting=JObject.Parse(System.IO.File.ReadAllText(descriptor))["animation"].ToString(Newtonsoft.Json.Formatting.None);
  }
  if(string.IsNullOrEmpty(setting))return false;
  studioPreview=JObject.Parse(setting);
  studioLastTime=Time.realtimeSinceStartup;
  if(studioPreview["ubSequence"]!=null){
   battleSound=gameObject.AddComponent<AudioSource>();
   battleSound.playOnAwake=false;
  }else{
   InitBattlePresentation();
   if(bgmSource)bgmSource.Stop();
  }
  StartUbSequencePreview();
  return true;
 }

 MotionFrame MotionFrameAt(MotionFrame[] frames,int tick){
  if(frames==null||frames.Length==0)return null;
  foreach(var frame in frames){if(tick<frame.ticks)return frame;tick-=frame.ticks;}
  return frames[frames.Length-1];
 }

 bool DrawMotionSprite(MotionFrame[] frames,int tick,Vector2 foot,float height,string bundle=null,
                       bool mirror=false,Unit observed=null,string pose=null){
  var selected=MotionFrameAt(frames,tick);
  if(selected==null)return false;
  var texture=MotionTexture(selected.asset,selected.file,bundle);
  if(!texture)return false;
  float scale=height/Mathf.Max(texture.height,1);
  float x=(selected.pivotX??texture.width*.5f)*scale;
  float y=(selected.pivotY??texture.height*.91f)*scale;
  var rect=new Rect(foot.x-(mirror?texture.width*scale-x:x),foot.y-y,texture.width*scale,texture.height*scale);
  if(mirror)UiTextureUV(rect,texture,new Rect(1,0,-1,1));else UiTexture(rect,texture);
  if(observed!=null&&ubCinemaQaDirectory!=null&&Event.current.type==EventType.Repaint)
   WriteRigPoseProof(observed,pose,selected.file,foot);
  return true;
 }

 Texture2D MotionTexture(string id,string file,string bundle){
  if(string.IsNullOrEmpty(bundle)||string.IsNullOrEmpty(file))return ManagedTexture(id);
  string cache=bundle+"|"+file;
  if(managedImages.TryGetValue(cache,out var stored))return stored;
  if(System.IO.Path.GetFileName(file)!=file||!file.EndsWith(".png",StringComparison.Ordinal))return null;
  string location=System.IO.Path.Combine(bundle,"blobs",file);
  try{
   byte[] bytes=System.IO.File.ReadAllBytes(location);
   var texture=new Texture2D(2,2,TextureFormat.RGBA32,false);
   if(!texture.LoadImage(bytes,true)){Destroy(texture);return null;}
   texture.wrapMode=TextureWrapMode.Clamp;
   managedImages[cache]=texture;
   return texture;
  }catch(System.IO.IOException){return null;}
 }

 bool DrawStudioActor(Unit unit,Vector2 foot,int hp){
  if(studioPlaying==null||unit.unit_id!=studioPlaying.actor||hp<=0)return false;
  if(studioPlaying.ordinaryContact>0)return DrawOrdinaryRig(unit,foot);
  float height=BattleActorHeight(unit);
  if(DrawMotionSprite(studioPlaying.frames,studioTick,foot,height,studioPlaying.bundle))return true;
  if(BattleMonster(unit)!=null)return false;
  var rig=Rig(unit);
  string state=studioPlaying.clip=="original:ub"?"ub":"attack";
  if(rig==null||!rig.lookup.TryGetValue(state,out var sequence))return false;
  float at=studioTick/(float)Mathf.Max(1,studioPlaying.duration)*(sequence.count-1);
  DrawRigFrame(rig,state,at,foot,height,unit.side=="PLAYER");
  return true;
 }

 bool DrawStudioPose(Unit unit,Vector2 foot,bool acting,bool hit,int hp,float age,bool stride){
  var owners=session?.admission?.party?.studio_motion;
  if(owners==null||!owners.TryGetValue(unit.unit_id,out var owner)||owner.slots==null)return false;
  string pose=hp<=0?"death":hit?"hurt":acting?(fxUB?"ub":"attack"):"idle";
  if(studioPlaying!=null&&studioPlaying.actor==unit.unit_id)pose=studioPlaying.kind=="ub"?"ub":"attack";
  float impact=BattleTiming.Impact(fxUB);
  if(stride&&pose=="attack"&&(FxTime<impact-.18f*BattleTiming.Scale||FxTime>impact+.20f*BattleTiming.Scale)
    &&owner.slots.ContainsKey("run"))pose="run";
  if(!owner.clips.TryGetValue(StudioPoseSlot(owner,unit,pose),out var data))return false;
  int duration=Math.Max(1,data.frames.Sum(f=>f.ticks));
  float poseTime=Now;
  if(pose=="idle"&&rigGuardRestart.TryGetValue(unit.unit_id,out float guardAt))poseTime=Mathf.Max(0,Now-guardAt);
  int tick=pose=="idle"||pose=="run"?Mathf.FloorToInt(poseTime*60)%duration:
   pose=="hurt"||pose=="death"?Mathf.Clamp(Mathf.FloorToInt(age*60),0,duration-1):
   Mathf.Clamp(studioPlaying==null?Mathf.FloorToInt(FxTime*60):studioTick,0,duration-1);
  bool nativeRig=owner.rig2d!=null;
  return DrawMotionSprite(data.frames,tick,foot,BattleActorHeight(unit),owner.bundle,
   nativeRig&&unit.side=="ENEMY",nativeRig?unit:null,pose);
 }

 string StudioPoseSlot(MotionOwner owner,Unit unit,string pose){
  bool active=studioPlaying?.actor==unit.unit_id&&studioPlaying.ordinaryContact>0 ? studioPlaying.form :
   session?.studio_forms!=null&&session.studio_forms.TryGetValue(unit.unit_id,out int count)&&count>0;
  if(active&&owner.form?.slots!=null&&owner.form.slots.TryGetValue(pose,out var alternate))return alternate;
  return owner.slots?.TryGetValue(pose,out var standard)==true?standard:"";
 }

 Unit StudioVisualTarget(Frame frame,StudioTimeline action,MotionEvent item){
  var actor=frame.units.FirstOrDefault(u=>u.unit_id==action.actor);
  if(actor==null)return null;
  if(item.target=="self")return actor;
  var others=frame.units.Where(u=>u.hp>0&&u.side!=actor.side);
  return item.target=="rear"?others.OrderByDescending(u=>u.slot).FirstOrDefault():others.OrderBy(u=>u.slot).FirstOrDefault();
 }

 void DrawStudioTimelineEffects(Frame frame,HashSet<string> onCinematicActors=null){
  if(studioPlaying==null){DrawStudioSummary(frame);return;}
  foreach(var item in studioPlaying.events){
   if(item.kind!="effect"||studioTick<item.frame||studioTick>=item.frame+Mathf.Max(1,item.ticks))continue;
   var target=StudioVisualTarget(frame,studioPlaying,item);
   var texture=MotionTexture(item.asset,item.file,studioPlaying.bundle);
   if(target!=null&&texture){
    var point=Foot(target)-new Vector2(0,90);
    UiTexture(new Rect(point.x-85,point.y-70,170,140),texture,ScaleMode.ScaleToFit);
   }
  }
  if(StudioShowHits&&Now<=studioFeedbackUntil)foreach(var target in frame.units){
   if(onCinematicActors?.Contains(target.unit_id)==true)continue;
   if(!studioHitText.TryGetValue(target.unit_id,out var receipt))continue;
   var point=Foot(target)-new Vector2(0,125);
   Type(new Rect(point.x-105,point.y-24,210,60),receipt,26,gold);
  }
  DrawStudioSummary(frame);
  Type(new Rect(358,42,484,36),studioPlaying.name+" · "+studioTick+" 帧",23,Color.white);
 }
 void DrawStudioSummary(Frame frame){
  if(studioSummary==null||studioSummaryUntil<Now||studioSummary.Count==0)return;
  if(studioSummaryMode!="targets"){
   var area=new Rect(380,100,440,67);HudPlate(area,hudEdge);
   Type(area,"总伤害 "+studioSummary.Values.Sum(),35,gold);
  }
  if(studioSummaryMode!="total")foreach(var unit in frame.units){
   if(!studioSummary.TryGetValue(unit.unit_id,out var amount))continue;
   var point=Foot(unit)-new Vector2(0,158);
   Type(new Rect(point.x-112,point.y-22,224,48),"合计 "+amount,25,gold);
  }
 }

 readonly List<AudioClip> studioPaintCues=new List<AudioClip>();
 void PlayPresentedStudioCues(){
  if(studioPaintCues.Count==0)return;
  long start=System.Diagnostics.Stopwatch.GetTimestamp();
  if(BattleSoundEnabled&&battleSound)
   foreach(var clip in studioPaintCues){
    float gain=presentationVolume*EffectsVolume;
    if(nativeImpact!=null&&nativeImpact.ThrowCue(clip,gain*battleSound.volume))continue;
    if(!contactCueOutput||!contactCueOutput.QueueCue(clip,gain*battleSound.volume))
     battleSound.PlayOneShot(clip,gain);
   }
  studioPaintCues.Clear();
  if(ubCinemaQaDirectory!=null)RecordProofCue(studioTick,start,System.Diagnostics.Stopwatch.GetTimestamp());
 }

 void PlayStudioSound(MotionEvent item,string bundle=null,bool present=false){
  if(item.kind!="sound"||!BattleSoundEnabled)return;
  if(!battleSound)InitBattlePresentation();
  string cache=bundle+"|"+(item.file??item.asset);
  if(!studioAudio.TryGetValue(cache,out var clip)){
   clip=ManagedAudio(item.asset,item.file,bundle);
   studioAudio[cache]=clip;
  }
  if(!clip)return;
  if(present)studioPaintCues.Add(clip);
  else battleSound.PlayOneShot(clip,presentationVolume*EffectsVolume);
 }

 IEnumerator PlayStudioTimeline(){
  var track=session.timeline;
  var connected=ConnectedStride(track);
  if(connected!=null){
   float budget=Time.realtimeSinceStartup;
   foreach(var frame in StrideTextures(track,connected)){
    MotionTexture(frame.asset,frame.file,connected.bundle);
    if(Time.realtimeSinceStartup-budget>.006f){yield return null;budget=Time.realtimeSinceStartup;}
   }
  }
  string alignedCue=(string)track.scene?["cinema"]?["alignContactSound"];
  ImpactWindowsAudio isolatedContact=null;
  if(!string.IsNullOrEmpty(alignedCue)&&nativeImpact==null&&BattleSoundEnabled)
   isolatedContact=new ImpactWindowsAudio(null);
  if(track.scene!=null){
   // Decode the imported PNG layers before the animation clock starts.
   var loaded=new HashSet<string>();
   float budget=Time.realtimeSinceStartup;
   foreach(var item in track.scene.Descendants().OfType<JObject>()){
    string file=(string)item["file"];
    if(string.IsNullOrEmpty(file)||!file.EndsWith(".png",StringComparison.Ordinal)||!loaded.Add(file))continue;
    MotionTexture((string)item["asset"],file,track.bundle);
    if(Time.realtimeSinceStartup-budget>.006f){yield return null;budget=Time.realtimeSinceStartup;}
   }
  }
  if(nativeImpact!=null){
   foreach(var frame in track.frames??Array.Empty<MotionFrame>())MotionTexture(frame.asset,frame.file,track.bundle);
   if(track.scene!=null)
    foreach(var lane in UbRows(track.scene,"tracks").Where(row=>(string)row["kind"]=="actor"))
     foreach(var clip in UbRows(lane,"clips")){
      UbTexture(clip,track.bundle,false);
      foreach(var frame in UbRows(clip,"images"))UbTexture(frame,track.bundle,false);
      foreach(var part in UbRows(clip,"parts"))UbTexture(part,track.bundle,false);
     }
  }
  studioPlaying=track;studioEarlyHitTick=-1;
  studioVisibleFrame=session.frame;studioSummary=null;studioReacting.Clear();
  var cinema=track.scene?["cinema"];
  // Authored film frames run at 60 Hz on the normal setting. User speed multipliers still apply.
  string clock=(string)cinema?["clock"]??track.clock;
  float motionScale=clock=="authored60"?MotionSpeed/.55f:MotionSpeed;
  if(ubCinemaQaDirectory!=null){
   var timed=new JObject{["owner"]=track.owner,["slot"]=track.id,["duration"]=track.duration,["clock"]=clock??"legacy",
    ["actualMotionSetting"]=MotionSpeed,["durationMultiplier"]=motionScale,["doubleSpeed"]=doubleSpeed,["presentation"]=presentationMotion,
    ["width"]=Screen.width,["height"]=Screen.height,["realStart"]=Time.realtimeSinceStartup};
   System.IO.File.AppendAllText(System.IO.Path.Combine(ubCinemaQaDirectory,"stage-clock.jsonl"),timed.ToString(Newtonsoft.Json.Formatting.None)+Environment.NewLine);
  }
  studioTick=Mathf.Max(0,track.frame);
  float cursor=studioTick;
  var exposures=connected!=null?StrideExposures(track):Array.Empty<int>();
  int guardFrames=UbGuardFrames(track.scene);
  if(guardFrames>0){
   int anchor=UbFieldAt(cinema)-guardFrames;
   exposures=Enumerable.Range(anchor,guardFrames).ToArray();
  }
  try{
   if(connected!=null&&studioTick==0&&!skipSettlement){
    yield return new WaitForEndOfFrame();
    yield return null;
   }
   var goals=track.events.Select(e=>e.frame).Append(track.duration);
   if(cinema!=null)goals=goals.Append((int)cinema["returnAt"]);
   foreach(int goal in goals.Distinct().OrderBy(x=>x)){
    if(goal<=track.frame)continue;
    bool reviewSentry=track.events.Any(e=>e.frame==goal&&e.kind=="review-sentry");
    bool waitForReceipt=reviewSentry||cinema!=null||(track.contactClock=="receipt-v3"&&goal==track.ordinaryContact);
    while(cursor<goal&&!skipSettlement){
     if(ubCinemaQaDirectory!=null&&System.IO.File.Exists(System.IO.Path.Combine(ubCinemaQaDirectory,"close")))yield break;
     ubVideoPaused=LearningPaused;
     if(!LearningPaused&&UbVideoReady(track.scene,studioTick,track.bundle)){
      float step=Time.unscaledDeltaTime*60*(doubleSpeed?2f:1)/motionScale;
      // Keep poses legible after a render stall or an authoritative hit acknowledgement.
      float next=Mathf.Min(goal,cursor+Mathf.Min(step,doubleSpeed?6:3));
      foreach(int key in exposures){
       if(key<=cursor)continue;
       next=Mathf.Min(next,key);break;
      }
      cursor=next;
     }
     studioTick=waitForReceipt?Mathf.Max(0,Mathf.Min(goal-1,Mathf.FloorToInt(cursor))):Mathf.FloorToInt(cursor);
     if(cursor<goal)yield return null;
    }
    cursor=goal;ubVideoPaused=true;
    // An empty return frame can hand the camera back while the service confirms the
    // cast. A return with deferred damage still waits for the authoritative receipt.
    if(guardFrames>0&&goal==(int)cinema["returnAt"]&&
       !UbRows(track.scene,"events").Any(e=>UbEventFrame(track.scene,e)==goal))studioTick=goal;
    var old=session.frame;
    yield return Call(new Cmd{op="timelineStep",battle=session.id,request=track.cast,frame=goal,compactTimeline=clock=="authored60"&&goal<track.duration});
    if(notice!="")yield break;
    // A pause may arrive while the backend is acknowledging this frame.
    while(workshopPaused)yield return null;
    var played=new List<string>();
    if(track.scene==null){
     if(track.ordinaryContact==goal&&BattleSoundEnabled&&attackSound&&battleSound){
      studioPaintCues.Add(attackSound);
      played.Add("normal-sound");
     }else foreach(var item in track.events.Where(e=>e.frame==goal))PlayStudioSound(item,track.bundle,true);
    }else foreach(var item in UbRows(track.scene,"events").Where(e=>(string)e["kind"]=="sound"&&UbEventFrame(track.scene,e)==goal))
     if(PlayUbSound(item,track.bundle,true))played.Add((string)item["id"]);
    bool alignThisCue=played.Contains(alignedCue);
    var contactOutput=nativeImpact??(alignThisCue?isolatedContact:null);
    var feedback=new Dictionary<string,string>();
    var reacting=new HashSet<string>();
    foreach(var now in session.frame.units){
     var before=old.units.FirstOrDefault(u=>u.unit_id==now.unit_id);
     if(before==null)continue;
     int hp=now.hp-before.hp,shield=now.shield-before.shield;
     if(hp!=0)feedback[now.unit_id]=hp>0?"+"+hp:hp.ToString();
     else if(shield!=0)feedback[now.unit_id]="护盾 "+(shield>0?"+":"")+shield;
     if(hp<0||shield<0)reacting.Add(now.unit_id);
    }
    foreach(var marker in session.timeline?.roleProof??new JArray()){
     if((int)marker["frame"]!=goal)continue;
     var kind=(string)marker["kind"];
     foreach(var target in marker["changes"]){
      string id=(string)target["unit"];
      if(kind=="knockup")reacting.Add(id);
      if(!feedback.ContainsKey(id))feedback[id]=kind=="break"?"破甲":kind=="knockup"?"击飞":
       kind=="energy"?"能量 +"+((int)target["after"]-(int)target["before"]):
       (int)target["after"]>0?"武器形态":"回到常态";
     }
    }
    int[] contactArmed=null;
    if(contactOutput!=null&&(alignThisCue||reacting.Count>0||goal==track.ordinaryContact)&&studioPaintCues.Count>0){
     long cueStart=System.Diagnostics.Stopwatch.GetTimestamp();
     var ids=new List<int>();
     for(int cue=0;cue<studioPaintCues.Count;){
      int id=contactOutput.QueueCue(studioPaintCues[cue],presentationVolume*EffectsVolume*battleSound.volume,alignThisCue);
      if(id==0){cue++;continue;}
      ids.Add(id);
      studioPaintCues.RemoveAt(cue);
     }
     if(ids.Count>0){
      int[] armed=ids.ToArray();contactArmed=armed;
      float deadline=Time.realtimeSinceStartup+.15f;
      while(!contactOutput.ReadyForFrame(armed,alignThisCue?.016:(contactOutput.HasPresentedFor(track.actor)?Mathf.Clamp(Time.unscaledDeltaTime+.006f,.015f,.024f):Mathf.Clamp(Time.unscaledDeltaTime+.007f,.018f,.029f)))&&
            Time.realtimeSinceStartup<deadline)yield return null;
      contactOutput.Present(armed,Time.frameCount,track.actor);
      if(ubCinemaQaDirectory!=null)RecordProofCue(goal,cueStart,System.Diagnostics.Stopwatch.GetTimestamp());
     }
    }
    if(reviewSentry&&reacting.Contains(track.actor))studioEarlyHitTick=goal;
    studioVisibleFrame=session.frame;studioTick=goal;ubVideoPaused=false;
    if(feedback.Count>0){
     studioHitText.Clear();
     foreach(var value in feedback)studioHitText[value.Key]=value.Value;
     studioFeedbackUntil=Now+.45f;
    }
    if(reacting.Count>0){studioReacting.Clear();studioReacting.UnionWith(reacting);studioReactionAt=Now;}
    if(cinema!=null&&goal==(int)cinema["returnAt"]){
     studioSummary=session.timeline?.damageTotals;studioSummaryMode=(string)cinema["summary"];
     studioSummaryUntil=Now+1.1f;
    }
    studioPresentedUnity=Time.frameCount;
    if(ubCinemaQaDirectory!=null)WriteUbCinemaProof(goal,played,reacting,old,session.frame);
    yield return new WaitForEndOfFrame();
    if(contactArmed!=null){
     float deadline=Time.realtimeSinceStartup+.06f;
     while(!contactOutput.AllOutputHasStarted(contactArmed)&&Time.realtimeSinceStartup<deadline)
      yield return new WaitForEndOfFrame();
     contactOutput.Release(contactArmed);
    }
    if(track.ordinaryContact==goal&&ubCinemaQaDirectory!=null&&
       System.IO.File.Exists(System.IO.Path.Combine(ubCinemaQaDirectory,"paired-rigs"))){
     int once=session.frame.revision;
     yield return Call(new Cmd{op="timelineStep",battle=session.id,request=track.cast,frame=goal});
     var replay=new JObject{["actor"]=track.actor,["stroke"]=goal,["before"]=once,["after"]=session.frame.revision};
     System.IO.File.AppendAllText(System.IO.Path.Combine(ubCinemaQaDirectory,"duplicate.jsonl"),
      replay.ToString(Newtonsoft.Json.Formatting.None)+Environment.NewLine);
    }
   }
  }finally{isolatedContact?.Dispose();studioPaintCues.Clear();studioEarlyHitTick=-1;studioPlaying=null;studioVisibleFrame=null;studioHitText.Clear();StopUbVideo();skipSettlement=false;}
  if(connected!=null&&cursor>=track.duration&&notice=="")rigGuardRestart[track.actor]=Now;
 }

 void DrawStudioAnimation(){
  if(studioPreview["ubSequence"]!=null){DrawUbPreview();return;}
  string owner=(string)studioPreview["id"],clip=(string)studioPreview["clip"],rigKey=(string)studioPreview["rig"];
  string compare=(string)studioPreview["compareClip"];
  if(studioCompareOriginal)clip=compare;
  var settings=studioCompareOriginal?null:managedContent?["motion"]?[owner];
  var custom=settings?["clips"]?[clip]?["frames"]?.ToObject<MotionFrame[]>();
  string selection=(string)studioPreview["skill"];
  var skill=(settings?["skills"] as JArray)?.FirstOrDefault(s=>(string)s["id"]==selection);
  if(skill!=null){
   clip=(string)skill["clip"];
   custom=settings?["clips"]?[clip]?["frames"]?.ToObject<MotionFrame[]>();
  }
  var originalAction=studioPreview["originalAction"];
  string effect=(string)originalAction?["effect"];
  bool burst=clip=="ub"||clip=="original:ub";
  var events=skill?["events"]?.ToObject<MotionEvent[]>()??Array.Empty<MotionEvent>();
  int duration=(int?)skill?["duration"]??(custom!=null?custom.Sum(f=>f.ticks):burst?190:72);
  if(effect=="charge")duration=105;
  duration=Mathf.Max(1,duration);
  int contact=burst?132:24;
  float now=Time.realtimeSinceStartup;
  if(Event.current.type==EventType.Repaint){
   var previous=studioPreviewTick;
   if(!studioPreviewPaused)studioPreviewTick=(studioPreviewTick+(now-studioLastTime)*60)%duration;
   foreach(var item in events)if(!studioPreviewPaused&&(studioPreviewTick>=previous?
       item.frame>previous&&item.frame<=studioPreviewTick:item.frame>previous||item.frame<=studioPreviewTick))PlayStudioSound(item);
   if(skill==null&&(burst||clip=="attack"||clip=="original:attack")&&!studioPreviewPaused
       &&previous<contact&&studioPreviewTick>=contact&&BattleSoundEnabled){
    var cue=burst?burstSound:attackSound;
    if(cue)battleSound.PlayOneShot(cue,presentationVolume*EffectsVolume);
   }
   studioLastTime=now;
  }
  if(field)UiTexture(new Rect(0,0,1200,800),field,ScaleMode.ScaleAndCrop);
  else Fill(new Rect(0,0,1200,800),ink);
  Fill(new Rect(0,0,1200,74),ink);
  string title=(string)(skill?["name"]??originalAction?["name"])??StudioClipLabel(clip);
  string take=studioCompareOriginal?"原动作对照":(bool?)studioPreview["original"]==true?"原版演出":"草稿演出";
  Type(new Rect(15,12,1170,50),(string)studioPreview["name"]+" · "+title+" · "+take,26,gold);
  var foot=new Vector2(465,552);
  int tile=(int?)studioPreview["tile"]??-1;
  if(!DrawMotionSprite(custom,(int)studioPreviewTick,foot,300)){
   if(tile>=0){
    DrawDawnMonster(tile,foot,310,clip=="death",clip=="hurt"||(studioPreviewTick>=24&&studioPreviewTick<=29));
    if(clip=="attack"||effect=="charge")DrawStudioOriginalContact(foot+new Vector2(-90,-100),effect);
   }else if(animatedRigs.TryGetValue(rigKey,out var rig)){
    string state=clip=="skill"||clip=="original:attack"?"attack":burst?"ub":clip;
    if(burst&&rig.lookup.ContainsKey("ub")&&!string.IsNullOrEmpty((string)studioPreview["battle"])&&owner.StartsWith("characters/")){
     var actor=new Unit{unit_id="studio-actor",side="PLAYER",definition_id=(string)studioPreview["battle"],hp=100,max_hp=100};
     var enemy=new Unit{unit_id="studio-target",side="ENEMY",definition_id="MOCK_P06_ENEMY_001",hp=100,max_hp=100};
     fxBefore=new Frame{units=new[]{actor,enemy}};
     fxAfter=new Frame{units=new[]{actor,new Unit{unit_id=enemy.unit_id,side="ENEMY",definition_id=enemy.definition_id,hp=65,max_hp=100}}};
     sourceIdFx=actor.unit_id;targetIdFx=enemy.unit_id;fxUB=true;fxClock=studioPreviewTick/60*BattleTiming.Scale;fxClockAt=Now;
     DrawNativeBurst();
     fxBefore=fxAfter=null;fxUB=false;
    }else if(rig.lookup.TryGetValue(state,out var existing)){
     DrawRigFrame(rig,state,studioPreviewTick/duration*existing.count,foot,300,!owner.StartsWith("bosses/"));
     if(state=="attack"||effect=="charge")DrawStudioOriginalContact(new Vector2(650,402),effect);
    }
   }
  }
  foreach(var item in events){
   if(item.kind!="effect"||studioPreviewTick<item.frame||studioPreviewTick>item.frame+item.ticks)continue;
   var tex=ManagedTexture(item.asset);
   if(tex)UiTexture(new Rect(610,320,175,175),tex,ScaleMode.ScaleToFit);
  }
  var visibleEffects=events.Where(item=>item.kind!="effect"&&item.kind!="sound"&&studioPreviewTick>=item.frame
       &&studioPreviewTick<item.frame+23).Select(item=>StudioEventLabel(item.kind)).Distinct();
  string eventLabel=string.Join(" · ",visibleEffects);
  if(!string.IsNullOrEmpty(eventLabel))Type(new Rect(660,210,285,50),eventLabel,26,gold);
  Fill(new Rect(0,680,1200,120),ink);
  studioPreviewTick=GUI.HorizontalSlider(new Rect(110,697,980,32),studioPreviewTick,0,duration-1);
  if(UiButton(new Rect(225,742,140,36),"上一帧")){studioPreviewPaused=true;studioPreviewTick=Mathf.Max(0,Mathf.Floor(studioPreviewTick)-1);}
  if(UiButton(new Rect(375,742,140,36),studioPreviewPaused?"播放":"暂停"))studioPreviewPaused=!studioPreviewPaused;
  if(UiButton(new Rect(525,742,140,36),"下一帧")){studioPreviewPaused=true;studioPreviewTick=Mathf.Min(duration-1,Mathf.Floor(studioPreviewTick)+1);}
  Type(new Rect(685,737,210,46),Mathf.FloorToInt(studioPreviewTick)+" / "+(duration-1)+" 帧",22,Color.white);
  if(!string.IsNullOrEmpty(compare)&&UiButton(new Rect(925,742,180,36),studioCompareOriginal?"切回草稿演出":"对照原动作")){
   studioCompareOriginal=!studioCompareOriginal;studioPreviewTick=0;studioLastTime=Time.realtimeSinceStartup;
  }
 }
 static string StudioClipLabel(string clip){
  switch(clip){
   case "idle":return "待机";case "run":return "移动";case "attack":case "original:attack":return "普通攻击";
   case "hurt":return "受击";case "death":return "倒地";case "ub":case "original:ub":return "UB";default:return clip;
  }
 }
 static string StudioEventLabel(string effect){
  switch(effect){
   case "damage":return "伤害";case "heal":return "治疗";case "shield":return "护盾";
   case "strip":return "破盾";case "status":return "附加状态";default:return effect;
  }
 }
 void DrawStudioOriginalContact(Vector2 point,string effect){
  float age=(studioPreviewTick-24)/60;
  if(effect=="charge"){
   float glow=Mathf.PingPong(studioPreviewTick/30,1);
   Flare(point,34+18*glow,gold,"spark");
   Type(new Rect(point.x-95,point.y-90,190,30),"蓄力",23,gold);
   return;
  }
  if(age<0||age>.52f)return;
  if(effect=="self_heal"||effect=="heal"||effect=="party_shield"||effect=="self_shield"){
   var actor=new Unit{unit_id="studio-actor",side="PLAYER",definition_id=(string)studioPreview["battle"],
     hp=effect.Contains("heal")?65:100,max_hp=100,shield=effect.Contains("shield")?20:0};
   var before=new Unit{unit_id=actor.unit_id,side=actor.side,definition_id=actor.definition_id,
     hp=effect.Contains("heal")?50:100,max_hp=100};
   sourceIdFx=actor.unit_id;fxBefore=new Frame{units=new[]{before}};fxUB=false;
   fxClock=BattleTiming.Impact(false)+age*BattleTiming.Scale;fxClockAt=Now;
   fxOld[actor.unit_id]=before;
   DrawRoleEffects(new Frame{units=new[]{actor}});
   fxBefore=null;fxOld.Clear();
   return;
  }
  DrawAnimatedContact(point,age,false);
  if(effect=="sweep")DrawAnimatedContact(point+new Vector2(92,45),age,false);
 }
}
