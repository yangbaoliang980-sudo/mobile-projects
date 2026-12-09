using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.Video;

public partial class Brigade {
 VideoPlayer ubVideo;
 string ubVideoKey;
 bool ubVideoFailed,ubVideoSeeking,ubVideoPaused,ubVideoScrubMode,ubVideoDecoded;
 long ubVideoDecodedFrame=-1;
 double ubVideoSeekTo;
 float ubVideoDeadline;
 string ubCinemaQaDirectory;
 long firstVideoClock;
 IEnumerator RunUbCinemaQa(string directory){
  if(!Directory.Exists(directory)||session?.frame==null)yield break;
  ubCinemaQaDirectory=directory;
  camp=desk=false;busy=true;InitBattlePresentation();
  bool stand=File.Exists(Path.Combine(directory,"stand-only"));
  bool native=File.Exists(Path.Combine(directory,"native-action"));
  bool duel=Environment.GetEnvironmentVariable("YL_CANDIDATE_DEMO_ONLY")=="1" &&
    File.Exists(Path.Combine(directory,"continuous-duel"));
  if(!stand&&!native&&!duel&&session.timeline==null)yield return Call(new Cmd{op="recover",battle=session.id});
  if(!stand&&!native&&!duel&&session.timeline==null){
   File.WriteAllText(Path.Combine(directory,"done.json"),new JObject{["notice"]=notice,["error"]="UB was not admitted"}.ToString());
   Application.Quit();yield break;
  }
  File.WriteAllText(Path.Combine(directory,"ready.json"),new JObject{["title"]=session.timeline?.name??(stand?"待机":"原战斗动作")}.ToString());
  float limit=Time.realtimeSinceStartup+180f;
  while(!File.Exists(Path.Combine(directory,"play"))&&Time.realtimeSinceStartup<limit)yield return null;
  if(!File.Exists(Path.Combine(directory,"play"))){Application.Quit();yield break;}
  bool capture=File.Exists(Path.Combine(directory,"capture"));
  Coroutine video=null;
  BrigadeUbProofAudio sound=null;
  AudioListener previousListener=null;
  if(capture){
   Application.runInBackground=true;
   previousListener=FindFirstObjectByType<AudioListener>();
   var recorder=new GameObject("Isolated UB recording listener");
   if(previousListener){
    recorder.transform.SetPositionAndRotation(previousListener.transform.position,previousListener.transform.rotation);
    previousListener.enabled=false;
   }
   recorder.AddComponent<AudioListener>();
   sound=recorder.AddComponent<BrigadeUbProofAudio>();sound.Begin();
   video=StartCoroutine(CaptureUbProof(directory));
   yield return new WaitForSecondsRealtime(.45f);
  }
  if(duel)yield return RecordContinuousSideDuel();
  else if(stand)yield return new WaitForSecondsRealtime(2.2f);
  else if(native)yield return Call(new Cmd{op="recover",battle=session.id});
  else yield return PlayStudioTimeline();
  if(File.Exists(Path.Combine(directory,"paired-rigs"))){
   yield return new WaitForSecondsRealtime(.52f);
   if(session.timeline==null)yield return Call(new Cmd{op="recover",battle=session.id});
   if(session.timeline!=null)yield return PlayStudioTimeline();
  }
  yield return new WaitForSecondsRealtime(1.25f);
  if(capture){
   if(video!=null)StopCoroutine(video);
   var audioChannels=sound?sound.Save(Path.Combine(directory,"audio.f32")):0;
   AudioSettings.GetDSPBufferSize(out int bufferSize,out int bufferCount);
   var cap=new JObject{["channels"]=audioChannels,["rate"]=AudioSettings.outputSampleRate,
    ["firstAudioDsp"]=sound.FirstDsp,["firstAudioClock"]=sound.FirstCallbackClock,["firstVideoClock"]=firstVideoClock,
    ["clockHz"]=System.Diagnostics.Stopwatch.Frequency,["dspBufferFrames"]=bufferSize,["dspBuffers"]=bufferCount,
    ["capturedBufferFrames"]=sound.FirstBufferFrames};
   if(sound)Destroy(sound.gameObject);
   if(previousListener)previousListener.enabled=true;
   File.WriteAllText(Path.Combine(directory,"capture-audio.json"),cap.ToString());
  }
  File.WriteAllText(Path.Combine(directory,"done.json"),new JObject{["notice"]=notice,["battle"]=session.id}.ToString());
  limit=Time.realtimeSinceStartup+30f;
  while(!File.Exists(Path.Combine(directory,"close"))&&Time.realtimeSinceStartup<limit){
   if(workshopPaused)limit=Time.realtimeSinceStartup+30f;
   yield return null;
  }
  Application.Quit();
 }

 IEnumerator RecordContinuousSideDuel(){
  string battleId=session.id;
  var party=session.frame.units;
  var hero=party.Single(u=>u.side=="PLAYER").unit_id;
  var target=party.Single(u=>u.side=="ENEMY").unit_id;
  doubleSpeed=false;presentationMotion="normal";
  yield return new WaitForSecondsRealtime(1.0f);
  // First round, then a queued player burst, then the second normal round.
  for(int group=0;group<3&&notice=="";group++){
   if(group==1){
    yield return Call(new Cmd{op="ub",battle=battleId,request=Guid.NewGuid().ToString("N"),actor=hero});
    yield return DrainContinuousDuel(battleId);
    if(session?.action?.kind!="ub"){notice="隔离验收：UB 没有进入队列";yield break;}
   }
   int cards=0;
   while(session?.action!=null&&cards<session.action.Required&&notice==""){
    if(session.hand==null||session.hand.Length==0){notice="隔离验收：示例牌组耗尽";yield break;}
    var card=session.hand[0];
    yield return Call(new Cmd{op="front",battle=battleId,token=card.token,target=target,revision=session.frame.revision});
    if(notice!=""||selected==null)yield break;
    yield return Call(new Cmd{op="back",battle=battleId,token=card.token,target=target,request=selected.request,rating=0});
    if(notice!=""||selected==null)yield break;
    yield return new WaitForSecondsRealtime(.13f);
    yield return Call(new Cmd{op="rate",battle=battleId,token=card.token,target=target,request=selected.request,rating=3});
    ClearFace();cards++;
   }
   yield return DrainContinuousDuel(battleId);
   yield return new WaitForSecondsRealtime(.44f);
  }
 }

 IEnumerator DrainContinuousDuel(string battleId){
  for(int count=0;count<14&&session?.id==battleId&&notice=="";count++){
   if(session.timeline!=null){yield return PlayStudioTimeline();continue;}
   bool queued=(session.ub_requests??Array.Empty<UbRequest>()).Any(u=>u.state=="queued");
   if(session.pending_end==null&&session.pending_action==null&&string.IsNullOrEmpty(session.overlay_exit)&&!queued)
    yield break;
   yield return Call(new Cmd{op="recover",battle=battleId});
  }
 }
 void WriteNativeComparison(string beat,float at,bool sound=false){
  if(ubCinemaQaDirectory==null||!File.Exists(Path.Combine(ubCinemaQaDirectory,"native-action")))return;
  var row=new JObject{["beat"]=beat,["seconds"]=at,["unityFrame"]=Time.frameCount,["sound"]=sound};
  File.AppendAllText(Path.Combine(ubCinemaQaDirectory,"native-beats.jsonl"),
   row.ToString(Newtonsoft.Json.Formatting.None)+Environment.NewLine);
 }
 IEnumerator CaptureUbProof(string directory){
  const int width=960,height=600;
  var source=RenderTexture.GetTemporary(Screen.width,Screen.height,0,RenderTextureFormat.ARGB32);
  var reduced=RenderTexture.GetTemporary(width,height,0,RenderTextureFormat.ARGB32);
  var image=new Texture2D(width,height,TextureFormat.RGB24,false);
  var folder=Path.Combine(directory,"recording");Directory.CreateDirectory(folder);
  float start=Time.realtimeSinceStartup,next=start;
  float rate=File.Exists(Path.Combine(directory,"cinema-proof-v2"))?60:32;
  int count=0;
  try{
   using(var index=new StreamWriter(Path.Combine(folder,"frames.csv"))){
    index.AutoFlush=true;
    // RunUbCinemaQa stops the recorder after the actual return, including any backend waits.
    while(true){
     yield return new WaitForEndOfFrame();
     float now=Time.realtimeSinceStartup;
     if(now<next&&Time.frameCount!=studioPresentedUnity)continue;
     if(count==0)firstVideoClock=System.Diagnostics.Stopwatch.GetTimestamp();
     next=now+1f/rate;
     ScreenCapture.CaptureScreenshotIntoRenderTexture(source);
     Graphics.Blit(source,reduced);
     var target=RenderTexture.active;
     RenderTexture.active=reduced;
     image.ReadPixels(new Rect(0,0,width,height),0,0);image.Apply();
     RenderTexture.active=target;
     string name=(count++).ToString("D4")+".jpg";
     File.WriteAllBytes(Path.Combine(folder,name),image.EncodeToJPG(86));
     index.WriteLine($"{name},{(now-start).ToString("F5",System.Globalization.CultureInfo.InvariantCulture)},{Time.frameCount},{studioTick}");
    }
   }
  }finally{
   Destroy(image);
   RenderTexture.ReleaseTemporary(reduced);RenderTexture.ReleaseTemporary(source);
  }
 }
 void WriteUbCinemaProof(int frame,List<string> played,HashSet<string> reacting,Frame before,Frame after){
  var payload=new JObject{["logicalFrame"]=frame,["unityFrame"]=Time.frameCount,["displayFrame"]=studioTick,
   ["owner"]=studioPlaying?.owner,["skill"]=studioPlaying?.id,["cast"]=studioPlaying?.cast,["actor"]=studioPlaying?.actor,
   ["sounds"]=JArray.FromObject(played),["reacting"]=JArray.FromObject(reacting),
   ["receipts"]=new JArray((session.timeline?.impactProof??new JArray()).Where(item=>(int)item["frame"]==frame)),
   ["roleEffects"]=new JArray((session.timeline?.roleProof??new JArray()).Where(item=>(int)item["frame"]==frame)),
   ["beforeRevision"]=before.revision,["afterRevision"]=after.revision,
   ["summary"]=studioSummary==null?null:JObject.FromObject(studioSummary)};
  var stage=studioPlaying?.scene?["cinema"];
  if(stage!=null){
   payload["stageMirrored"]=(string)stage["facing"]=="caster-side"&&before.units.Any(u=>u.unit_id==studioPlaying.actor&&u.side=="ENEMY");
   payload["fieldAt"]=(int?)stage["fieldAt"]??(int)stage["returnAt"];
   payload["onRealField"]=UbPresentationOpacity(studioPlaying.scene,frame)==0;
  }
  File.AppendAllText(Path.Combine(ubCinemaQaDirectory,"unity-events.jsonl"),payload.ToString(Newtonsoft.Json.Formatting.None)+Environment.NewLine);
 }

 JToken UbVideoClip(JToken scene,int frame){
  var track=UbRows(scene,"tracks").FirstOrDefault(row=>(string)row["kind"]=="video");
  return track==null?null:UbActive(track,frame);
 }
 void StopUbVideo(){
  if(!ubVideo||ubVideoKey==null)return;
  ubVideo.Stop();ubVideoKey=null;ubVideoSeeking=ubVideoDecoded=false;ubVideoDecodedFrame=-1;
 }
 bool UbVideoReady(JToken scene,int frame,string bundle,bool scrub=false){
  var clip=UbVideoClip(scene,frame);
  if(clip==null){StopUbVideo();return true;}
  string filename=(string)clip["file"];
  if(string.IsNullOrEmpty(filename)||!System.Text.RegularExpressions.Regex.IsMatch(filename,@"\A[0-9a-f]{64}\.mp4\z"))return true;
  string root=bundle??Path.GetDirectoryName(string.IsNullOrEmpty(managedPreview)?managedPack:managedPreview);
  if(root==null)return true;
  string path=Path.Combine(root,"blobs",filename);
  if(!File.Exists(path))return true;
  if(!ubVideo){
   ubVideo=gameObject.AddComponent<VideoPlayer>();
   ubVideo.playOnAwake=false;ubVideo.source=VideoSource.Url;ubVideo.waitForFirstFrame=true;
   ubVideo.renderMode=VideoRenderMode.APIOnly;
   ubVideo.audioOutputMode=VideoAudioOutputMode.Direct;
   ubVideo.seekCompleted+=_=>ubVideoSeeking=false;
   ubVideo.frameReady+=(video,index)=>{
    ubVideoDecoded=true;ubVideoDecodedFrame=index;
    if(ubVideoScrubMode&&Math.Abs(index-ubVideoSeekTo*video.frameRate)<=1.5)video.Pause();
   };
   ubVideo.errorReceived+=(_,message)=>{ubVideoFailed=true;Debug.LogWarning("UB 视频播放失败 "+message);};
  }
  string key=(string)clip["id"]+"|"+path;
  if(ubVideoKey!=key){
   StopUbVideo();ubVideoKey=key;ubVideoFailed=false;
   ubVideoScrubMode=scrub;
   ubVideo.sendFrameReadyEvents=true;
   ubVideo.url=new Uri(path).AbsoluteUri;ubVideo.Prepare();
   ubVideoSeekTo=-1;ubVideoDeadline=Time.realtimeSinceStartup+4f;
  }
  if((!ubVideo.isPrepared||ubVideoSeeking||!ubVideoDecoded)&&Time.realtimeSinceStartup>ubVideoDeadline)ubVideoFailed=true;
  if(ubVideoFailed)return true;
  if(!ubVideo.isPrepared)return false;
  double wanted=(frame-UbNumber(clip,"start")+UbNumber(clip,"inFrame"))/60d;
  bool play=!scrub&&!ubVideoPaused;
  if(ubVideo.audioTrackCount>0){
   ubVideo.SetDirectAudioMute(0,!play||!BattleSoundEnabled||(bool?)clip["videoAudio"]!=true);
   if(ubVideo.canSetDirectAudioVolume)ubVideo.SetDirectAudioVolume(0,Mathf.Clamp01(presentationVolume*EffectsVolume));
  }
  if(scrub){
   if(ubVideoSeekTo!=wanted){
    ubVideoSeekTo=wanted;ubVideoDecoded=false;ubVideoSeeking=true;
    ubVideoDeadline=Time.realtimeSinceStartup+4f;
    ubVideo.frame=(long)Math.Floor(wanted*ubVideo.frameRate);
    if(!ubVideo.isPlaying)ubVideo.Play();
   }
   return ubVideoDecoded&&Math.Abs(ubVideoDecodedFrame-wanted*ubVideo.frameRate)<=1.5&&ubVideo.texture!=null;
  }
  if(ubVideoSeekTo<0){
   ubVideoSeekTo=wanted;ubVideoDeadline=Time.realtimeSinceStartup+4f;
   ubVideo.frame=(long)Math.Floor(wanted*ubVideo.frameRate);
   ubVideo.Play();
  }
  if(play||!ubVideoDecoded){
   if(!ubVideo.isPlaying)ubVideo.Play();
  }else if(ubVideo.isPlaying)ubVideo.Pause();
  return ubVideoDecoded&&ubVideo.texture!=null;
 }
 void UbCinemaVideo(JToken scene,int frame,string bundle,Rect? viewport=null){
  if(UbVideoClip(scene,frame)==null){StopUbVideo();return;}
  bool scrub=!string.IsNullOrEmpty(ubEditorDirectory);
  if(UbVideoReady(scene,frame,bundle,scrub)&&ubVideo){
   if(!ubVideoFailed&&ubVideo.texture)GUI.DrawTexture(viewport??new Rect(0,0,UbWidth,UbHeight),ubVideo.texture,ScaleMode.ScaleAndCrop);
   else if(ubVideoFailed)Type(new Rect(335,332,530,42),"视频解码失败 · 已恢复分轨画面",22,gold);
  }
 }
}
