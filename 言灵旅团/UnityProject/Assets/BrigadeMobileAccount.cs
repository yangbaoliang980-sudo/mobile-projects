using System.Collections;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 JObject mobileSyncChoice;
 string mobileSyncDirection;
 IEnumerator LoginMobileAccount(){
  busy=true;notice="";accountFeedback="请在手机登录框中登录 AnkiWeb。";
  string response=null;
  yield return ServiceRequest("mobileLogin",null,value=>response=value);
  if(response!=null){
   var result=JObject.Parse(response);
   if((string)result["state"]=="signed_in"){
    mobileSyncChoice=null;mobileSyncDirection=null;
    accountFeedback="登录成功。请选择下方账户，再点击同步。";
    yield return LoadDesk();
   }else accountFeedback="已取消登录。";
  }else accountFeedback=notice;
  busy=false;
 }
 IEnumerator SyncMobileAccount(string direction=null){
  busy=true;notice="";accountFeedback="正在同步牌组、学习记录和媒体，请保持应用在前台…";
  var request=new JObject{["op"]="accountSync",["source_id"]=sourceId};
  if(direction!=null){request["direction"]=direction;request["confirmation"]=mobileSyncChoice?["confirmation"];}
  JObject result=null;
  yield return Fetch("studyAdventure",request,value=>result=value);
  mobileSyncDirection=null;
  if(result!=null&&(string)result["state"]=="full"){
   mobileSyncChoice=result;accountFeedback="需要选择全量同步方向，尚未执行覆盖。";
  }else if(result!=null&&(string)result["state"]=="error"){
   mobileSyncChoice=null;accountFeedback=(string)result["message"]??"同步未完成，可再次重试。";
  }else if(result!=null){
   mobileSyncChoice=null;accountFeedback="牌组、学习记录和媒体同步完成。请选择学习牌组后离线使用。";
   yield return LoadDesk();
  }else{mobileSyncChoice=null;accountFeedback=notice;}
  busy=false;
 }
 void DrawMobileAccount(){
  TextLine("AnkiWeb · 手机独立同步");
  TextLine("登录信息加密保存在本机。已下载的牌组可离线学习；同步需要联网。");
  bool previous=GUI.enabled;GUI.enabled=previous&&!busy;
  if(Btn(profiles!=null&&profiles.Count>0?"重新登录 / 更换 AnkiWeb 账户":"在手机登录 AnkiWeb"))StartCoroutine(LoginMobileAccount());
  string linked=(string)view?["linked_profile"];
  bool demo=(bool?)view?["demo"]??true;
  if(profiles!=null)foreach(var profile in profiles){
   string name=(string)profile["name"];
   bool selected=linked==name&&!demo;
   if(Btn((selected?"当前账户 · ":"使用此账户 · ")+name)&&!selected){
    mobileSyncChoice=null;mobileSyncDirection=null;
    Submit("studyAdventure",new JObject{["op"]="source",["demo"]=false,["profile"]=name,["source_id"]=sourceId});
   }
  }
  if(!demo&&linked!=null){
   if(mobileSyncChoice==null){
    if(Btn("同步牌组、学习记录与媒体"))StartCoroutine(SyncMobileAccount());
   }else{
    TextLine("手机当前词卡："+mobileSyncChoice["local_cards"]+" 张");
    TextLine((string)mobileSyncChoice["message"]);
    if(mobileSyncDirection==null){
     foreach(var value in (JArray)mobileSyncChoice["directions"]){
      string direction=(string)value;
      if(Btn(direction=="download"?"选择：从 AnkiWeb 下载到手机":"选择：从手机上传到 AnkiWeb"))mobileSyncDirection=direction;
     }
    }else{
     TextLine(mobileSyncDirection=="download"?"将以 AnkiWeb 为准，替换本机词卡和复习历史。":"将以手机为准，替换 AnkiWeb 词卡和复习历史。其他设备随后需下载。");
     if(Btn("确认以上方向并执行全量同步"))StartCoroutine(SyncMobileAccount(mobileSyncDirection));
    }
    if(Btn("取消全量同步")){mobileSyncChoice=null;mobileSyncDirection=null;accountFeedback="已取消全量同步。";}
   }
   if(Btn("选择学习牌组")){configPage=0;deskScroll=Vector2.zero;}
  }
  if(Btn("返回独立示例牌组"))Submit("studyAdventure",new JObject{["op"]="source",["demo"]=true,["source_id"]=sourceId});
  GUI.enabled=previous;
  if(!string.IsNullOrEmpty(accountFeedback))TextLine(accountFeedback);
 }
}
