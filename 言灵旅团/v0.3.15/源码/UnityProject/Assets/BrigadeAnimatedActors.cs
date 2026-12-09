using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using Newtonsoft.Json;
using UnityEngine;

public partial class Brigade {
 [Serializable] class FrameOffset {public int x,y;}
 [Serializable] class FrameClip {public string state;public int width,height,count,peak;public float pivotX,pivotY;public FrameOffset[] offsets;[JsonIgnore] public Texture2D[] frames,originalFrames;}
 [Serializable] class ActorRig {public string key;public bool right;public float height,pixelsHigh;public FrameClip[] clips;[JsonIgnore] public Dictionary<string,FrameClip> lookup;}
 [Serializable] class ActorManifest {public ActorRig[] rigs;}
 readonly Dictionary<string,ActorRig> animatedRigs=new Dictionary<string,ActorRig>();
 readonly Dictionary<string,HashSet<int>> observedFrames=new Dictionary<string,HashSet<int>>();
 readonly List<float> sampledFrameMs=new List<float>();
 Texture2D burstAtlas,hitAtlas;long animationBytes;int animationTextures;bool artCredits;
 void LoadAnimatedActors(bool deferFrames=false){
  var manifest=Resources.Load<TextAsset>("BattleAnimated/manifest");
  if(!manifest)throw new InvalidOperationException("Missing animated character manifest");
  foreach(var rig in JsonConvert.DeserializeObject<ActorManifest>(manifest.text).rigs){
   if(rig.key!="enemy"&&rig.key!="mob200100"&&rig.key!="mob200300"&&!Skins.Any(s=>s.rig==rig.key))continue;
   rig.lookup=new Dictionary<string,FrameClip>();
   foreach(var clip in rig.clips){
    rig.lookup.Add(clip.state,clip);
    if(!deferFrames)LoadRigFrames(rig,clip);
   }
   animatedRigs.Add(rig.key,rig);
  }
  hitAtlas=ContentTexture("BattleAnimated/effect1");burstAtlas=ContentTexture("BattleAnimated/effect3");
  if(!hitAtlas||!burstAtlas)throw new InvalidOperationException("Missing skill effects");
  animationBytes+=UnityEngine.Profiling.Profiler.GetRuntimeMemorySizeLong(hitAtlas)+UnityEngine.Profiling.Profiler.GetRuntimeMemorySizeLong(burstAtlas);animationTextures+=2;
  if(deferFrames)return;
  Debug.Log("ANIMATED_ASSETS_READY: "+animationTextures+" textures; texture profiler "+(animationBytes>0?animationBytes+" bytes":"unavailable in this player"));
  foreach(var rig in animatedRigs.Values)if(rig.lookup.TryGetValue("idle",out var idle)&&idle.frames.Length>0){
   var tex=idle.frames[0];
   Debug.Log("ACTOR_SHARPNESS: "+rig.key+" frame "+tex.width+"x"+tex.height+" filter="+tex.filterMode+" mipmap="+tex.mipmapCount+" (draw ~"+Mathf.RoundToInt(idle.width*rig.height/rig.pixelsHigh)+"px)");
  }
 }
 void LoadRigFrames(ActorRig rig,FrameClip clip){
  if(clip.frames!=null)return;
  string folder="BattleAnimated/"+rig.key+"/"+clip.state;
  var sources=Resources.LoadAll<Texture2D>(folder).OrderBy(t=>t.name,StringComparer.Ordinal).ToArray();
  if(sources.Length!=clip.count)throw new InvalidOperationException("Incomplete animation: "+rig.key+"/"+clip.state);
  clip.originalFrames=sources;
  clip.frames=sources.Select(t=>ContentTexture(folder+"/"+t.name,t)).ToArray();
  foreach(var texture in clip.frames){
   texture.filterMode=FilterMode.Trilinear;texture.wrapMode=TextureWrapMode.Clamp;texture.anisoLevel=4;
   animationBytes+=UnityEngine.Profiling.Profiler.GetRuntimeMemorySizeLong(texture);animationTextures++;
  }
 }
 ActorRig Rig(Unit u){if(u.side=="ENEMY")return animatedRigs[u.definition_id=="MOCK_P06_ENEMY_003"?"mob200300":u.definition_id=="MOCK_P06_ENEMY_001"?"mob200100":"enemy"];var key=Skins[IdentityIndex(u.definition_id)].rig;return key!=null && animatedRigs.TryGetValue(key,out var rig)?rig:null;}
 void DrawRigFrame(ActorRig rig,string state,float index,Vector2 foot,float height,bool faceRight){
  var clip=rig.lookup[state];int frame=Mathf.Clamp(Mathf.FloorToInt(index),0,clip.count-1);
  LoadRigFrames(rig,clip);
  var texture=(studioCompareOriginal?clip.originalFrames:clip.frames)[frame];
  float scale=height/rig.pixelsHigh;bool flip=faceRight!=rig.right;
  float horizontal=scale*(Screen.height/800f)/(Screen.width/1200f);
  var offset=clip.offsets!=null&&frame<clip.offsets.Length?clip.offsets[frame]:null;
  float px=clip.pivotX-(offset?.x??0),py=clip.pivotY-(offset?.y??0);
  float w=offset==null?clip.width:texture.width,h=offset==null?clip.height:texture.height;
  var rect=new Rect(foot.x-(flip?w-px:px)*horizontal,foot.y-py*scale,w*horizontal,h*scale);
  UiTextureUV(rect,texture,new Rect(flip?1:0,0,flip?-1:1,1));
  if(!string.IsNullOrEmpty(qaCaptureDirectory)){
   string key=rig.key+"/"+state;if(!observedFrames.TryGetValue(key,out var frames)){frames=new HashSet<int>();observedFrames[key]=frames;}frames.Add(frame);
  }
 }
 void DrawAnimatedActor(Unit u,Vector2 foot,bool acting,bool hit,int hp,bool newlyDead,float age,bool stride=false){
  if(DrawStudioActor(u,foot,hp))return;
  if(DrawStudioPose(u,foot,acting,hit,hp,age,stride))return;
  var monster=u.side=="ENEMY"?BattleMonster(u):null;
  string authoredPose=hp<=0?"death":hit&&age<.28f?"hurt":acting?"attack":"idle";
  var authored=monster!=null?ManagedTexture(SummonAppearance(monster,authoredPose)):ManagedMemberArt(IdentityIndex(u.definition_id),acting?"attack":"idle");
  if(authored){
   var authoredHeight=BattleActorHeight(u);
   var old=GUI.color;
   if(hp<=0)GUI.color=new Color(old.r,old.g,old.b,old.a*.25f);
   if(hit&&age<.28f)GUI.color=old*new Color(1,.55f,.55f,1);
   UiTexture(new Rect(foot.x-authoredHeight*.66f,foot.y-authoredHeight,authoredHeight*1.32f,authoredHeight),authored,ScaleMode.ScaleToFit);
   GUI.color=old;
   return;
  }
  if(monster!=null){DrawDawnMonster(monster.art,foot,BattleActorHeight(u),hp<=0,hit&&age<.28f);return;}
  var rig=Rig(u);if(rig==null){DrawIdentityPortrait(u,foot,180);return;}
  bool dense=rig.lookup["idle"].count>12;
  string state="idle";float index=dense?(Now/1.2f+u.slot/6f)*rig.lookup["idle"].count:Now*10+u.slot*2;
  bool movingBack=false;
  if(hp<=0){state="death";index=newlyDead?Mathf.Max(0,age)/.42f*(rig.lookup[state].count-1):rig.lookup[state].count-1;}
  else if(hit&&age<.28f){state="hurt";index=Mathf.Clamp01(age/.28f)*(rig.lookup[state].count-1);}
  else if(acting&&!miss){
   bool playerUb=fxUB&&rig.lookup.ContainsKey("ub");float scale=BattleTiming.Scale,hitTime=BattleTiming.Impact(fxUB),start=playerUb?1.8f*scale:hitTime-.18f*scale,end=hitTime+(playerUb?.48f:.20f)*scale;
   if(FxTime>=start&&FxTime<end){
    state=fxUB&&rig.lookup.ContainsKey("ub")?"ub":"attack";var clip=rig.lookup[state];
    index=FxTime<hitTime?Mathf.Lerp(0,clip.peak,(FxTime-start)/(hitTime-start)):Mathf.Lerp(clip.peak,clip.count-1,(FxTime-hitTime)/(end-hitTime));
   }else if(!IsCaster(u.definition_id)&&FxTime>=(fxUB?1.8f:.12f)*scale&&FxTime<fxDuration-.08f*scale){state="run";movingBack=FxTime>=end;index=dense?FxTime/scale/(12f/18f)*rig.lookup[state].count:FxTime/scale*18;}
  }
  var sequence=rig.lookup[state];if(state=="idle"||state=="run")index%=sequence.count;
  if(presentationMotion=="none")index=state=="death"?sequence.count-1:0;
  float height=BattleActorHeight(u);
  DrawRigFrame(rig,state,index,foot,height,(u.side=="PLAYER")!=movingBack);
 }
 void DrawAnimatedContact(Vector2 center,float age,bool ub){
  float duration=ub?.62f:.38f;if(age<0||age>duration)return;
  // Original 8x8 author atlas; start at its first visible flash, only on contact.
  int frame=Mathf.Clamp(3+Mathf.FloorToInt(age/duration*61),3,63);int x=frame%8,y=frame/8;
  if(!string.IsNullOrEmpty(qaCaptureDirectory)){string key=ub?"effect/ub":"effect/hit";if(!observedFrames.TryGetValue(key,out var seen)){seen=new HashSet<int>();observedFrames[key]=seen;}seen.Add(frame);}
  float size=ub?250:155;var tint=GUI.color;GUI.color=Color.white;
  UiTextureUV(new Rect(center.x-size/2,center.y-size/2,size,size),ub?burstAtlas:hitAtlas,new Rect(x/8f,1-(y+1)/8f,1/8f,1/8f));
  GUI.color=tint;
 }
 void Update(){if(LearningPaused)pausedPresentationTime+=Time.unscaledDeltaTime;if(!Application.isFocused)shortcutHeld.Clear();if(!string.IsNullOrEmpty(qaCaptureDirectory)&&!camp&&session?.frame.outcome=="ONGOING")sampledFrameMs.Add(Time.unscaledDeltaTime*1000);}
 void WriteAnimationEvidence(){
  if(string.IsNullOrEmpty(qaCaptureDirectory))return;
  var times=sampledFrameMs.OrderBy(x=>x).ToArray();
  var stats=new {textures=animationTextures,runtime_texture_bytes=animationBytes>0?(long?)animationBytes:null,process_working_set_bytes=System.Diagnostics.Process.GetCurrentProcess().WorkingSet64,frames=observedFrames.ToDictionary(x=>x.Key,x=>x.Value.OrderBy(n=>n).ToArray()),samples=times.Length,median_ms=times.Length>0?times[times.Length/2]:0,p95_ms=times.Length>0?times[(int)((times.Length-1)*.95f)]:0,max_ms=times.Length>0?times.Last():0};
  File.WriteAllText(Path.Combine(qaCaptureDirectory,"animation-evidence.json"),JsonConvert.SerializeObject(stats,Formatting.Indented));
 }
 void DrawArtCredits(){
  Fill(new Rect(175,170,850,440),ink);Panel(new Rect(175,170,850,440),gold);
  Type(new Rect(205,185,790,50),"角色动画与特效 · 素材署名",28,gold);
  Type(new Rect(215,250,770,260),"佩可莉姆、可可萝、凯露：Cygames · 普通装 Q 版战斗动作\n立绘来自 Cygames 官方 Shadowverse 联动展示页面\n动作档案：LinXueyuanStdio/AnimPlayer\n广场魔物 200100 / 塔守卫 200300：Cygames\n敌方命中特效图集：Sinestesia · CC0",19,Color.white);
  if(HudButton(new Rect(475,530,250,50),"返回设置")){artCredits=false;if(settingsCredits){settingsCredits=false;settingsHubOpen=true;}else{battleMenu=true;battleSettings=true;}}
 }
}


