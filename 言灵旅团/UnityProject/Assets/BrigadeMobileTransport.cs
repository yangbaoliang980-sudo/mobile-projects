using System;
using System.Collections;
using System.Text;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.Networking;

public partial class Brigade {
 IEnumerator ServiceRequest(string route,string body,Action<string> accept,Action<long> rejected=null){
#if UNITY_ANDROID && !UNITY_EDITOR
  AndroidJavaClass bridge=null;long requestId=0;string failure=null;
  try{
   bridge=new AndroidJavaClass("com.yanlingbrigade.mobile.UnityBridge");
   using(var player=new AndroidJavaClass("com.unity3d.player.UnityPlayer"))
   using(var activity=player.GetStatic<AndroidJavaObject>("currentActivity"))
    requestId=route=="mobileLogin"?bridge.CallStatic<long>("login",activity):bridge.CallStatic<long>("submit",activity,route,body??"");
  }catch(Exception error){failure=error.Message;}
  if(failure!=null){bridge?.Dispose();notice="本地操作失败："+failure;yield break;}
  using(bridge){
   string response=null;
   float nextProgress=Time.realtimeSinceStartup+1;
   bool syncing=route=="studyAdventure"&&body!=null&&body.Contains("accountSync");
   while(response==null){
    try{response=bridge.CallStatic<string>("poll",requestId);}catch(Exception error){failure=error.Message;}
    if(failure!=null){notice="本地操作结果尚未确认："+failure;yield break;}
    if(syncing&&Time.realtimeSinceStartup>=nextProgress){
     nextProgress=Time.realtimeSinceStartup+1;
     try{string progress=bridge.CallStatic<string>("syncProgress");if(progress!=null)accountFeedback=(string)JObject.Parse(progress)["message"];}catch(Exception){}
    }
    if(response==null)yield return null;
   }
   JObject envelope=null;
   try{envelope=JObject.Parse(response);}catch(Exception error){failure=error.Message;}
   if(failure!=null){notice="读取本地结果失败："+failure;yield break;}
   if((bool?)envelope["ok"]!=true){notice=(string)envelope["error"]??"本地操作未完成";rejected?.Invoke((long?)envelope["status_code"]??409);yield break;}
   accept(envelope["value"].ToString(Newtonsoft.Json.Formatting.None));
  }
#else
  using(var request=new UnityWebRequest(url+"/api/"+route,body==null?"GET":"POST")){
   if(body!=null){request.uploadHandler=new UploadHandlerRaw(Encoding.UTF8.GetBytes(body));request.SetRequestHeader("Content-Type","application/json");request.SetRequestHeader("X-Portal-Token",auth);}
   request.downloadHandler=new DownloadHandlerBuffer();request.timeout=route=="studyAdventure"&&body!=null&&body.Contains("accountSync")?920:120;
   yield return request.SendWebRequest();
   if(request.result!=UnityWebRequest.Result.Success){notice=ServiceFailure(request);if(request.result==UnityWebRequest.Result.ProtocolError)rejected?.Invoke(request.responseCode);yield break;}
   accept(request.downloadHandler.text);
  }
#endif
 }
}
