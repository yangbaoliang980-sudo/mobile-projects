using System;
using System.Collections;
using System.Linq;
using System.Text;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.Networking;

public partial class Brigade {
 bool desk;string tab,confirmBackup;Vector2 deskScroll;JObject view,cfg,info;string sourceId,accountFeedback;JArray profiles;
 void OpenDesk(){desk=true;SetTab("词卡");}
 bool changingDesk;
 void SetTab(string t){changingDesk=true;tab=t;detail=null;view=null;confirmBackup=null;deskScroll=Vector2.zero;StartCoroutine(LoadDesk());}
 string ServiceFailure(UnityWebRequest request){
  if(request.result==UnityWebRequest.Result.ConnectionError)return "连接中断，操作结果尚未确认。恢复连接后可重试。";
  try{
   string detail=(string)JObject.Parse(request.downloadHandler.text)["error"];
   if(!string.IsNullOrWhiteSpace(detail))return detail;
  }catch(Newtonsoft.Json.JsonException){}
  return request.error;
 }
 IEnumerator Fetch(string route,JObject body,Action<JObject> accept,Action<long> rejected=null){
  if(qaDemoSource&&Environment.GetEnvironmentVariable("YL_LOADING_QA")=="1")yield return new WaitForSecondsRealtime(1.5f);
  if(route=="studyAdventure"&&body!=null){body=(JObject)body.DeepClone();body["unity_view"]=true;}
  string response=null;
  yield return ServiceRequest(route,body?.ToString(),value=>response=value,rejected);
  if(response!=null)yield return DecodeJson<JObject>(response,accept);
 }
 JObject Op(string op){return new JObject{["op"]=op};}
 IEnumerator LoadDesk(){
  busy=true;notice="";
  if(tab=="冒险"){
   equipmentActivities=null;
   yield return Call(new Cmd{op="status"});
   if(notice=="")yield return Fetch("studyAdventure",Op("equipmentInventory"),ReadEquipment);
  }
  else if(tab=="词卡"){
   searchFeedback=null;searchFingerprint=null;
   profiles=null;info=null;
   yield return Fetch("studyAdventure",Op("status"),j=>{view=j;if(sourceId!=(string)j["source_id"])ResetDeckBrowser();sourceId=(string)j["source_id"];cfg=(JObject)j["config"].DeepClone();});
   if(notice=="")yield return Fetch("studyAdventure",Op("profiles"),j=>profiles=(JArray)j["profiles"]);
   if(notice=="")yield return Fetch("studyAdventure",new JObject{["op"]="info",["source_id"]=sourceId},j=>info=j);
  }else if(tab=="队伍"){
   yield return Fetch("partyView",new JObject(),j=>{
   view=j;
   if(residenceState==null)residenceState=new JObject();
   foreach(string key in new[]{"party","roster","economy","home_member","home_slots","party_presets","roster_pins"})residenceState[key]=j[key]?.DeepClone();
   });
   if(notice=="")yield return Fetch("studyAdventure",Op("equipmentInventory"),ReadEquipment);
  }
  else if(tab=="存档")yield return Fetch("backupList",new JObject(),j=>view=j);
  else{
   var query=Op(tab=="手记"?"historyPage":"learningReport");
   if(tab=="学习报告"&&reportDay!=null)query["day"]=reportDay;
   yield return Fetch("studyAdventure",query,j=>view=j);
  }
  changingDesk=false;  busy=false;
 }
 void Submit(string route,JObject body){if(!busy)StartCoroutine(SaveDesk(route,body));}
 IEnumerator SaveDesk(string route,JObject body){
  busy=true;notice="";JObject result=null;yield return Fetch(route,body,j=>result=j);if(notice==""){if((string)body["op"]=="config")configSavedAt=Now;yield return LoadDesk();if(route=="train")CommitTrainPower("等级强化");
   if(route=="train"&&body["pack"]!=null&&notice==""){
    var growth=result?["receipt"]?["result"]?["growth"];
    if(growth!=null){equipmentInfoTitle="等级强化完成";equipmentInfo="Lv."+growth["from_level"]+" → Lv."+growth["to_level"]+"\n\n累计 EXP  "+growth["xp_before"]+" → "+growth["xp_after"]+"\n\n消耗训练代币 "+growth["cost"]+"\n\n经验、等级和属性已保存。";}
   }
   if(route=="restore"&&notice=="")notice="已从所选备份恢复旅团进度。";
  }
  else if((string)body["op"]=="config"){configPage=3;deskScroll=Vector2.zero;searchFingerprint=SearchFingerprint();searchFeedback=notice;}
  else if(route=="train"&&body["pack"]!=null){equipmentInfoTitle="等级强化未完成";equipmentInfo=notice+"\n\n请重新打开经验预览核对最新状态。";}
  busy=false;
 }
 void TextLine(string t){label.font=UiFontFor(t);GUILayout.Label(t,label);}
 IEnumerator SyncAccount(){
  busy=true;accountFeedback="正在与 AnkiWeb 同步牌组、评分和媒体…";notice="";
  searchFeedback=null;searchFingerprint=null;
  yield return Fetch("studyAdventure",new JObject{["op"]="accountSync",["source_id"]=sourceId},j=>{
   string collection=(string)j["state"]=="current"?"牌组与评分已是最新。":"牌组与评分已同步。";
   string media=(string)j["media"];
   accountFeedback=collection+(media=="pending"?"图片和音频尚未完成，恢复连接后重试同步。":
    media=="disabled"?"桌面 Anki 已关闭媒体同步。":"图片和音频同步已完成。");
  });
  if(notice!="")accountFeedback=notice;
  yield return LoadDesk();
  busy=false;
 }
 bool showOldRules;
 string searchFeedback,searchFingerprint;
 string SearchFingerprint(){
  return sourceId+"|"+cfg["decks"]+"|"+cfg["children"]+"|"+cfg["search_whole_collection"]+"|"+cfg["battle_search"];
 }
 IEnumerator PreviewSearch(){
  busy=true;notice="";searchFeedback=null;searchFingerprint=SearchFingerprint();
  yield return Fetch("studyAdventure",new JObject{["op"]="searchCount",["source_id"]=sourceId,["cfg"]=cfg.DeepClone()},j=>{
   int red=(int)j["learning"],green=(int)j["review"],notes=(int)j["notes"];
   searchFeedback="当前可抽 "+(red+green)+" 张 · 学习 "+red+" ＋ 复习 "+green+"。"+(notes<4?"不足四条不同笔记。":"");
  });
  if(notice!="")searchFeedback=notice;
  busy=false;
 }
 void DrawSearchScope(){
  bool whole=(bool?)cfg["search_whole_collection"]??false;
  GUILayout.BeginHorizontal();
  if(ConfigChoice((whole?"":"✓ ")+"已勾选的牌组",!whole,36))cfg["search_whole_collection"]=false;
  if(ConfigChoice((whole?"✓ ":"")+"整个账户",whole,36))cfg["search_whole_collection"]=true;
  GUILayout.EndHorizontal();
  TextLine("仅抽今天可学习的红卡和绿卡。搜索留空表示全部。");
  TextLine("Anki 搜索式　（支持 * 和 _ 通配符）");
  var input=new GUIStyle(GUI.skin.textField){font=label.font,fontSize=label.fontSize};
  string old=(string)cfg["battle_search"]??"";
  string query=GUILayout.TextField(old,2048,input,GUILayout.Height(40*layoutHeightScale));
  if(old!=query)cfg["battle_search"]=query;
  string half=query.Replace('：',':').Replace('＊','*').Replace('＿','_').Replace('（','(').Replace('）',')').Replace('“','"').Replace('”','"');
  if(half!=query && Btn("把搜索符号转为半角",32))cfg["battle_search"]=half;
  if(Btn("仅今日红卡＋绿卡（清除附加条件）",32))cfg["battle_search"]="";
  TextLine("例如：tag:N2*　或　VocabDefSC:*旅行*");
  if(Btn("预览可抽数量",38))StartCoroutine(PreviewSearch());
  if(searchFingerprint==SearchFingerprint()&&searchFeedback!=null)TextLine(searchFeedback);
  TextLine("保存后用于新战斗，每次从符合条件的不同笔记中随机发四张。");
 }
 void DrawConfig(){
#if UNITY_ANDROID && !UNITY_EDITOR
  if(configPage==2){DrawMobileAccount();return;}
#endif
  if(configPage==2){TextLine("当前资料库   "+view["source"]);
  string linked=(string)view["linked_profile"];
  // While the example deck is loaded the linked profile is not the active source, so the
  // row has to stay clickable; otherwise the only way back is the disabled profile button.
  bool onDemo=view["demo"]!=null&&view["demo"].Type==JTokenType.Boolean&&(bool)view["demo"];
  bool cloudLinked=(bool?)view["cloud_linked"]==true;
  bool linkedSignedIn=false;
  if(profiles!=null)foreach(var profile in profiles){
   string name=(string)profile["name"];bool signed=(bool)profile["signed_in"];
   bool active=name==linked&&!onDemo;
   if(active)linkedSignedIn=signed&&cloudLinked;
   bool needsLink=active&&signed&&!cloudLinked;
   string caption=(needsLink?"关联当前 AnkiWeb 档案 · ":active?"当前资料库 · ":"选择资料库 · ")+name+(signed?"":"（本地）");
   if(Btn(caption)&&!busy&&(!active||needsLink)){
    accountFeedback="";Submit("studyAdventure",new JObject{["op"]="source",["demo"]=false,["profile"]=name,["source_id"]=sourceId});
   }
  }
  if(profiles==null||profiles.Count==0)TextLine("在桌面 Anki 打开一次资料库并正常关闭，然后重新打开此页。");
  if(linked!=null){
   bool pending=(bool?)view["sync_media_pending"]==true;
   TextLine(linkedSignedIn?"同步牌组、词卡、评分和启用的媒体。使用期间请关闭桌面 Anki。":"评分写入当前本地资料库。使用期间请关闭桌面 Anki。");
   if(pending)TextLine("上次图片和音频未同步完成，恢复连接后可重试。");
   if(linkedSignedIn&&Btn(pending?"重试 AnkiWeb 同步":"与 AnkiWeb 同步")&&!busy)StartCoroutine(SyncAccount());
   if(view["last_sync"]?.Type==JTokenType.String)TextLine("上次同步   "+(string)view["last_sync"]);
   if(!string.IsNullOrEmpty(accountFeedback))TextLine(accountFeedback);
   if(Btn("选择学习牌组　›")){configPage=0;inspectedDeck=null;deskScroll=Vector2.zero;return;}
  }
  GUILayout.BeginHorizontal();
  foreach(bool demo in new[]{true,false})if(Btn(demo?"独立示例库":"选择已关闭的个人 Anki 库"))Submit("studyAdventure",new JObject{["op"]="source",["demo"]=demo,["source_id"]=sourceId});GUILayout.EndHorizontal();
  }if(configPage==0)DrawDeckBrowser();
  if(configPage==1)DrawBattleFields();
  if(configPage==3){DrawSearchScope();}
  if(configPage==3){if(!GUILayout.Toggle(showOldRules," 展开旧版词性规则",button,GUILayout.Height(36*layoutHeightScale))){showOldRules=false;return;}showOldRules=true;if(info==null){TextLine(notice);return;}
  foreach(var model in ((JObject)info["models"]).Properties()){
   foreach(string key in new[]{"fields"}){
    if(cfg[key]==null)cfg[key]=new JObject();TextLine(model.Name+"   "+(key=="fields"?"词性字段":key=="word_fields"?"单词字段":key=="meaning_fields"?"释义字段":"声调字段")+"   "+cfg[key][model.Name]);
    GUILayout.BeginHorizontal();if((key=="meaning_fields"||key=="pitch_fields")&&Btn("自动识别"))cfg[key][model.Name]="";foreach(string f in model.Value.Values<string>())if(Btn(f))cfg[key][model.Name]=f;GUILayout.EndHorizontal();
   }
  }
  var rules=(JArray)cfg["rules"];TextLine("以下为旧版词性映射，保留设置；新版战斗不使用词性决定行动。");
  foreach(var rule in rules.ToArray()){
   GUILayout.BeginHorizontal();var ops=new[]{"eq","has","tag"};var captions=new[]{"字段等于","字段包含","标签等于"};int mode=Array.IndexOf(ops,(string)rule["op"]);if(Btn(captions[Math.Max(0,mode)]))rule["op"]=ops[(mode+1)%ops.Length];rule["value"]=GUILayout.TextField((string)rule["value"],label,GUILayout.Width(175*layoutWidthScale));
   foreach(var pair in new[]{("attack","攻击"),("shield","防御"),("heal","治疗")})if(Btn(((string)rule["action"]==pair.Item1?"✓ ":"")+pair.Item2))rule["action"]=pair.Item1;
   if(Btn("删除"))rule.Remove();GUILayout.EndHorizontal();
  }
  if(Btn("新增词性规则"))rules.Add(new JObject{["op"]="eq",["value"]="词性",["action"]="attack"});
  }
 }
}

