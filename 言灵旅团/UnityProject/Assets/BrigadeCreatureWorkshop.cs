using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 JObject workshopLink;
 string workshopFolder,workshopAction,workshopTrack,workshopSlot,workshopError;
 bool workshopPaused,workshopPauseWasLive;
 int workshopFrame;
 KeyValuePair<string,string>[] workshopTracks=Array.Empty<KeyValuePair<string,string>>();

 void InitializeWorkshopLink(){
  if(Environment.GetEnvironmentVariable("YL_CANDIDATE_DEMO_ONLY")!="1"||string.IsNullOrEmpty(managedFrame))return;
  workshopFolder=Path.GetDirectoryName(Path.GetFullPath(managedFrame));
  string descriptor=Path.Combine(workshopFolder,"session.json");
  if(!File.Exists(descriptor))return;
  var data=JObject.Parse(File.ReadAllText(descriptor));
  if((string)data["mode"]!="custom"&&(string)data["mode"]!="copy")return;
  workshopLink=data["workshop"] as JObject;
  if(string.IsNullOrWhiteSpace((string)workshopLink?["owner"]))workshopLink=null;
  if(workshopLink!=null&&File.Exists((string)data["pack"])){
   var authored=JObject.Parse(File.ReadAllText((string)data["pack"]))["motion"]?[(string)workshopLink["owner"]];
   if((string)authored?["rig2d"]?["clock"]=="authored60"){
    var audio=AudioSettings.GetConfiguration();
    if(audio.dspBufferSize>256){audio.dspBufferSize=256;AudioSettings.Reset(audio);}
   }
  }
 }

 void TrackWorkshopFrame(){
  if(workshopLink==null||workshopPaused||studioPlaying==null||studioPlaying.owner!=(string)workshopLink["owner"])return;
  workshopFrame=studioTick;
  if(workshopSlot==studioPlaying.id)return;
  workshopSlot=studioPlaying.id;
  workshopAction=studioPlaying.kind=="ub"?"ub":"attack";
  var tracks=studioPlaying.scene?["tracks"] as JArray;
  workshopTracks=tracks!=null?tracks.Select(row=>new KeyValuePair<string,string>((string)row["id"],(string)row["label"]??(string)row["name"]??(string)row["id"])).ToArray():
   new[]{new KeyValuePair<string,string>("actor","动作"),new KeyValuePair<string,string>("impact","命中结算"),new KeyValuePair<string,string>("sound","音效")};
  workshopTrack=workshopTracks.Any(p=>p.Key==(string)workshopLink["track"])?(string)workshopLink["track"]:workshopTracks.FirstOrDefault().Key;
 }

 void ReturnToWorkshop(){
  if(!workshopPaused||workshopSlot==null)return;
  var result=(JObject)workshopLink.DeepClone();
  result["action"]=workshopAction;result["frame"]=workshopFrame;result["track"]=workshopTrack;result["liveSlot"]=workshopSlot;
  result["battle"]=session?.id;result["battleRevision"]=session?.frame?.revision;
  result["onScreenAction"]=workshopPauseWasLive;
  string path=Path.Combine(workshopFolder,"workshop-return.json"),tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
  try {
   File.WriteAllText(tmp,result.ToString());
   if(File.Exists(path))File.Replace(tmp,path,null);else File.Move(tmp,path);
   Application.Quit();
  } catch(IOException e){workshopError=e.Message;}
 }

 void DrawWorkshopLink(){
  if(workshopLink==null)return;
  TrackWorkshopFrame();
  if(workshopSlot==null)return;
  if(Event.current.type==EventType.KeyDown&&Event.current.keyCode==KeyCode.F8){
   workshopPauseWasLive=studioPlaying?.owner==(string)workshopLink["owner"];
   workshopPaused=!workshopPaused;Event.current.Use();
  }
  var previous=GUI.matrix;
  GUI.matrix=Matrix4x4.identity;
  int width=Math.Min(Screen.width-16,490);
  var pos=new Rect(8,Screen.height-(workshopPaused?172:37),width,workshopPaused?164:29);
  try{
   if(!workshopPaused){
    bool live=studioPlaying?.owner==(string)workshopLink["owner"];
    if(GUI.Button(new Rect(pos.x,pos.y,235,pos.height),live?"F8 · 停帧返回制作台":"F8 · 返回上一次动作末帧")){
     workshopPauseWasLive=live;workshopPaused=true;
    }
    return;
   }
   GUI.Box(pos,(workshopPauseWasLive?"实战停帧":"上一次动作")+" · "+(workshopAction=="ub"?"UB":"普攻")+" · 第 "+workshopFrame+" 帧");
   int current=Array.FindIndex(workshopTracks,p=>p.Key==workshopTrack);
   if(workshopTracks.Length>0){
    int cycle=Math.Max(0,current);int total=workshopTracks.Length;
    if(GUI.Button(new Rect(20,pos.y+35,45,32),"◀"))cycle=(cycle+total-1)%total;
    if(GUI.Button(new Rect(width-49,pos.y+35,45,32),"▶"))cycle=(cycle+1)%total;
    workshopTrack=workshopTracks[cycle].Key;
    GUI.Label(new Rect(79,pos.y+39,width-147,30),workshopTracks[cycle].Value+"   "+workshopTrack);
   }
   if(GUI.Button(new Rect(20,pos.y+84,120,38),"继续试玩"))workshopPaused=false;
   if(GUI.Button(new Rect(155,pos.y+84,width-170,38),"返回制作台编辑这一帧"))ReturnToWorkshop();
   if(!string.IsNullOrEmpty(workshopError))GUI.Label(new Rect(20,pos.y+126,width-30,30),workshopError);
  }finally{GUI.matrix=previous;}
 }

 IEnumerator WorkshopBattleQA(string folder){
  var seed=JObject.Parse(Environment.GetEnvironmentVariable("YL_CONTENT_TEST")??"{}");
  var team=(seed["team"] as JArray)?.Values<string>().ToList();
  string stage=(string)seed["stage"];
  bool reopened=File.Exists(Path.Combine(folder,"reopen"));
  int ratings=0;
  ubCinemaQaDirectory=folder;
  InitBattlePresentation();
  if(!reopened){
   JObject configuration=null;
   yield return Fetch("studyAdventure",Op("status"),data=>configuration=(JObject)data["config"].DeepClone());
   if(configuration==null)notice="缺少示例牌组配置";
   else {
    configuration["limit"]=100;configuration["back_seconds"]=1;cfg=configuration;
    var update=Op("config");update["cfg"]=configuration;
    yield return Fetch("studyAdventure",update,_=>{});
   }
   if(notice==""){
    Visit("冒险");while(busy)yield return null;
    int index=Array.FindIndex(stages,r=>r.stage_id==stage);
    if(index<0)notice="找不到所选关卡 "+stage;
    else {
     OpenStageDetails(index);OpenStageFormation();while(busy)yield return null;
     if(entryPhase!=EntryPhase.Ready)notice=entryError??"无法加载编队";
     else {
      EnsureFormationDraft();
      if(team!=null&&team.Count>0)formationDraft=team;
      yield return CommitFormationAndChallenge();
      if(entryPhase==EntryPhase.Failed)notice=entryError??"无法进入战斗";
     }
    }
   }
   while(notice==""&&session?.frame?.outcome=="ONGOING"&&ratings<120){
    if(session.action?.can_ub==true&&!HasOverlay){
     QueueUb(session.action.actor);while(busy)yield return null;
     if(!HasOverlay){notice="UB 未进入队列";break;}
    }
    if(session.hand==null||session.hand.Length==0){notice="示例词卡耗尽";break;}
    picked=session.hand[0];
    yield return Perform("front",null,0);if(notice!="")break;
    yield return Perform("back",null,3);ratings++;
   }
   if(notice==""&&session?.frame?.outcome=="WIN")yield return Perform("settle",null,0);
  }
  File.WriteAllText(Path.Combine(folder,reopened?"reopened.json":"full-battle.json"),
   Newtonsoft.Json.JsonConvert.SerializeObject(new{session=session?.id,revision=session?.frame?.revision,
    stage=session?.admission?.stage_id,source=session?.admission?.party?.members?.Select(m=>m.character_id),
    outcome=session?.frame?.outcome,settlement=session?.settlement?.decision,ratings,notice}));
  Application.Quit();
 }
}
