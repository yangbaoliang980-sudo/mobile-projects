using System;
using System.Collections;
using UnityEngine;
using UnityEngine.Networking;

public partial class Brigade {
 bool startupVisible=true,startupConnecting;
 string startupPhase="正在准备旅团",startupFailure;
 IEnumerator ConnectResidence(){
  if(startupConnecting)yield break;
  startupVisible=startupConnecting=busy=true;startupFailure=null;notice="";
  try{
#if UNITY_ANDROID && !UNITY_EDITOR
   url="local-in-process";
#else
   url=Environment.GetEnvironmentVariable("YL_UNITY_ENDPOINT");
#endif
   if(string.IsNullOrWhiteSpace(url)){
    startupFailure="请关闭此窗口，从项目文件夹中的「启动Unity对标版.cmd」进入游戏。";yield break;
   }
   startupPhase="正在连接旅团";
   Reply bootstrap=null;
   string response=null;
   yield return ServiceRequest("bootstrap",null,value=>response=value);
   if(response==null){startupFailure=notice;yield break;}
   yield return DecodeJson<Reply>(response,value=>bootstrap=value);
   if(string.IsNullOrEmpty(bootstrap?.token)){
    startupFailure="连接未完成，请重试。持续失败时，请重新运行启动入口。";yield break;
   }
   auth=bootstrap.token;notice="";startupPhase="正在读取冒险进度";
   yield return Call(new Cmd{op="status"});
   if(notice!=""){startupFailure="冒险进度读取失败，请重试。";yield break;}
   startupPhase="正在读取旅团记录";bool received=false;
   yield return Fetch("state",null,state=>{residenceState=state;received=state!=null;});
   if(!received||notice!=""){startupFailure="旅团记录读取失败，请重试。";yield break;}
   var member=(string)residenceState?["home_member"];
   if(member!=null&&IdentityIndex(member)<Skins.Length-1)homeHero=previousHero=IdentityIndex(member);
   GreetHome();
   RestoreLocalUbRequests();startupVisible=false;
   string fixture=Environment.GetEnvironmentVariable("YL_CONTENT_TEST");
   if(!string.IsNullOrWhiteSpace(fixture)){
    var spec=Newtonsoft.Json.Linq.JObject.Parse(fixture);
    string sid=(string)spec["stage"];
    if(!string.IsNullOrWhiteSpace(sid)&&stages!=null){
     int index=Array.FindIndex(stages,stage=>stage.stage_id==sid);
     if(index>=0){Visit("冒险");questPage=stages[index].route_id==null?1:5;OpenStageDetails(index);}
    }
   }
   yield return ReadQuickReview();
  }finally{
   startupConnecting=busy=false;
   if(startupVisible&&startupFailure==null)startupFailure="进入旅团时遇到问题，请重试。";
  }
 }
 void DrawStartup(){
  LobbyArt();
  Fill(new Rect(0,0,1200,800),new Color(.04f,.08f,.17f,.48f));
  Type(new Rect(120,130,960,70),"言灵旅团",44,Color.white);
  Type(new Rect(120,206,960,40),"学习成长体验版",23,Color.white);
  Sheet(new Rect(260,323,680,300),paper);
  Type(new Rect(290,346,620,48),startupFailure==null?startupPhase:"暂时无法进入旅团",27,navy);
  Type(new Rect(306,405,588,96),startupFailure??"正在准备你的角色、冒险进度与学习记录…",20,navy);
  if(startupConnecting){
   Meter(new Rect(330,542,540,7),.25f+.5f*Mathf.PingPong(Time.realtimeSinceStartup*.35f,1),sky);
  }else{
#if UNITY_ANDROID && !UNITY_EDITOR
   bool endpoint=true;
#else
   bool endpoint=!string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("YL_UNITY_ENDPOINT"));
#endif
   if(Tile(new Rect(310,538,270,52),"关闭游戏"))Application.Quit();
   if(Tile(new Rect(620,538,270,52),"重试连接",true,endpoint))StartCoroutine(ConnectResidence());
  }
 }
}
