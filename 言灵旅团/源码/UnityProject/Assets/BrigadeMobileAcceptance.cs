using System;
using System.Collections;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 string AcceptancePath(string name) => Path.Combine(Application.persistentDataPath,"acceptance-"+name);
 void AcceptanceRecord(JObject value){File.WriteAllText(AcceptancePath("result.json"),value.ToString());}
 bool IsAndroidAcceptancePackage(){
#if UNITY_ANDROID && !UNITY_EDITOR
  using(var player=new AndroidJavaClass("com.unity3d.player.UnityPlayer"))
  using(var activity=player.GetStatic<AndroidJavaObject>("currentActivity"))
   return activity.Call<string>("getPackageName")=="com.yanlingbrigade.gameacceptance";
#else
  return false;
#endif
 }
 IEnumerator WatchAndroidAcceptance(){
#if UNITY_ANDROID && !UNITY_EDITOR
  if(!IsAndroidAcceptancePackage())yield break;
  while(true){
   if(!busy&&File.Exists(AcceptancePath("command.txt")))yield return RunAndroidAcceptance();
   yield return new WaitForSecondsRealtime(.5f);
  }
#else
  yield break;
#endif
 }
 IEnumerator RunAndroidAcceptance(){
#if UNITY_ANDROID && !UNITY_EDITOR
  if(!IsAndroidAcceptancePackage()||!File.Exists(AcceptancePath("command.txt")))yield break;
  string command=File.ReadAllText(AcceptancePath("command.txt")).Trim();
  File.Delete(AcceptancePath("command.txt"));
  Screen.sleepTimeout=SleepTimeout.NeverSleep;
  var evidence=new JObject{["baseline"]="20261124-150639",["version"]=Application.version,["kind"]="physical Android Unity isolated example cards",["phase"]="running",["command"]=command};
  AcceptanceRecord(evidence);
  string snapshot=null;
  if(command=="touch"){
   string touchDemo=null;yield return ServiceRequest("acceptance","{\"op\":\"verifyDemo\"}",s=>touchDemo=s);
   if(touchDemo!=null){yield return Perform("start","MOCK_P07_STAGE_001",0,Guid.NewGuid().ToString("N"));mobileTouchQA=notice=="";TouchEvidence("ready");}
   evidence["phase"]=mobileTouchQA?"awaiting_touch":"failed";evidence["error"]=notice;AcceptanceRecord(evidence);yield break;
  }
  if(command=="snapshot"||command=="quit"){
   yield return ServiceRequest("acceptance","{\"op\":\"snapshot\"}",s=>snapshot=s);
   evidence["snapshot"]=snapshot==null?null:JObject.Parse(snapshot);
   evidence["phase"]=snapshot==null?"failed":"complete";evidence["error"]=notice;
   AcceptanceRecord(evidence);
   if(command=="quit"&&snapshot!=null)Application.Quit();
   yield break;
  }
  if(command!="chapter"&&command!="dawn"){evidence["phase"]="unknown-command";AcceptanceRecord(evidence);yield break;}
  string demo=null;
  yield return ServiceRequest("acceptance","{\"op\":\"verifyDemo\"}",s=>demo=s);
  if(demo==null){evidence["phase"]="failed";evidence["error"]=notice;AcceptanceRecord(evidence);yield break;}
  float started=Time.realtimeSinceStartup;
  if(command=="dawn"){
   string dawn=null;
   yield return ServiceRequest("acceptance","{\"op\":\"dawnStart\"}",s=>dawn=s);
   if(dawn!=null){session=Newtonsoft.Json.JsonConvert.DeserializeObject<Reply>(dawn).session;camp=false;desk=false;ClearFace();}
  }else yield return Perform("start","MOCK_P07_STAGE_001",0,Guid.NewGuid().ToString("N"));
  evidence["start_ms"]=(Time.realtimeSinceStartup-started)*1000;
  var timings=new JArray();
  for(int i=0;i<160&&notice==""&&session?.frame?.outcome=="ONGOING";i++){
   if(session.pending_action!=null||session.pending_end!=null){yield return Perform("recover",null,0);continue;}
   if(session.hand==null||session.hand.Length==0){notice="验收：无可用示例卡";break;}
   picked=session.hand[0];
   yield return Perform("front",null,0);
   if(notice!="")break;
   float cardStart=Time.realtimeSinceStartup;
   yield return Perform("back",null,3);
   timings.Add((Time.realtimeSinceStartup-cardStart)*1000);
   evidence["cards"]=timings.Count;AcceptanceRecord(evidence);
  }
  evidence["card_ui_ms"]=timings;evidence["outcome"]=session?.frame?.outcome;
  if(notice==""&&(session?.frame?.outcome=="WIN"||(command=="dawn"&&session?.frame?.outcome!="ONGOING"))){
   yield return Perform("settle",null,0);
   yield return ServiceRequest("acceptance","{\"op\":\"snapshot\"}",s=>snapshot=s);
   string repeated=null;
   yield return Perform("settle",null,0);
   yield return ServiceRequest("acceptance","{\"op\":\"snapshot\"}",s=>repeated=s);
   evidence["reward_idempotent"]=snapshot!=null&&snapshot==repeated;
   evidence["snapshot"]=snapshot==null?null:JObject.Parse(snapshot);
  }
  evidence["error"]=notice;
  evidence["phase"]=notice==""&&(bool?)evidence["reward_idempotent"]==true?"complete":"failed";
  AcceptanceRecord(evidence);
#else
  yield break;
#endif
 }
}
