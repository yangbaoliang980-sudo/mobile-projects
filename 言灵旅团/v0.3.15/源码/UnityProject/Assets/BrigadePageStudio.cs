using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 string pageStudioDirectory, pageStudioRequest, renderedPageKey;
 JObject pageStudioCommand;
 JArray pageStudioLayers;
 readonly Dictionary<string,int> pageStudioOccurrences=new Dictionary<string,int>();
 readonly Dictionary<Texture,string> pageStudioTextureSources=new Dictionary<Texture,string>();
 readonly Dictionary<Texture,string> pageStudioResourceSlots=new Dictionary<Texture,string>();
 readonly Dictionary<string,object> pageStudioConditions=new Dictionary<string,object>();
 readonly List<string> pageStudioGroups=new List<string>();
 readonly List<string> pageStudioClicks=new List<string>();
 string pageStudioApproval, pageStudioConfirmId, pageStudioConfirmLabel, pageStudioClickTarget;
 bool pageStudioConfirmationControls, pageStudioResumeEdits;
 bool pageStudioTracing;
 int pageStudioReplayIndex;
 float pageStudioReplayAt;
 string pageStudioTraceError;
 bool PageStudioActive => pageStudioDirectory!=null || managedContent?["ui_edits"] is JObject edits && edits.HasValues;
 bool PageStudioStudyOpen => BattleStudyExpanded||studyCardExpanded;
 static readonly FieldInfo[] PageStudioScrollFields=typeof(Brigade).GetFields(BindingFlags.Instance|BindingFlags.NonPublic)
  .Where(field=>field.FieldType==typeof(Vector2)&&field.Name.EndsWith("scroll",StringComparison.OrdinalIgnoreCase)).ToArray();

 JObject PageStudioScrollState(){
  var state=new JObject();
  foreach(var field in PageStudioScrollFields){
   var value=(Vector2)field.GetValue(this);
   if(value!=Vector2.zero)state[field.Name]=new JArray(value.x,value.y);
  }
  return state;
 }

 void RestorePageStudioScroll(JObject state){
  foreach(var field in PageStudioScrollFields){
   var coord=state[field.Name] as JArray;
   var value=coord?.Count==2?new Vector2((float)coord[0],(float)coord[1]):Vector2.zero;
   field.SetValue(this,value);
  }
 }
 string PageStudioShopStock {
  get {
   if(!labyrinthOpen||MazePhase!="shop"||!(MazeRun?["stock"] is JArray stock))return null;
   int sold=stock.Count(item=>(bool?)item["sold"]==true);
   return sold==0?"shop-available":sold==stock.Count?"shop-sold-out":"shop-partial";
  }
 }

 void InitializePageStudio(){
  pageStudioDirectory=Environment.GetEnvironmentVariable("YL_PAGE_STUDIO");
  if(string.IsNullOrEmpty(pageStudioDirectory)){pageStudioDirectory=null;return;}
  Application.runInBackground=true;
  StartCoroutine(PageStudioFrames());
 }

 string PageStudioRoute(){
  if(startupVisible)return "startup";
  if(!camp&&!desk&&session?.frame!=null)
   return "battle/"+(watchingBattle?"replay":session.frame.outcome=="ONGOING"?(PageStudioStudyOpen?"study-open":"study-closed"):"result");
  if(labyrinthOpen)return "dawn/"+(string.IsNullOrEmpty(mazePage)?MazePhase:mazePage);
  if(equipmentOpen)return "growth/"+EquipmentSection+"-"+equipmentPageOverlay;
  if(formationReturnStage>=0)return "adventure/formation";
  if(!desk)return viewingHome?"home/viewer":"home/main";
  if(tab=="队伍")return partyLibrary?"characters/parties":rosterOpen?"characters/roster":"characters/detail-"+culturePage;
  if(tab=="冒险")return "adventure/"+questPage;
  if(tab=="词卡")return "study/cards";
  if(tab=="手记")return "study/journal";
  return "records/main";
 }

 void BeginPageStudio(){
  if(!PageStudioActive)return;
  renderedPageKey=PageStudioRoute()+PageStudioOverlay();
  var stockState=PageStudioShopStock;
  if(stockState!=null)renderedPageKey+="@"+stockState;
  pageStudioOccurrences.Clear();
  pageStudioGroups.Clear();
  if(!pageStudioTracing||Event.current.type!=EventType.Repaint)return;
  pageStudioLayers=new JArray();
  pageStudioConditions.Clear();
  pageStudioConditions["studyOpen"]=!camp&&!desk&&session?.frame!=null&&PageStudioStudyOpen;
  pageStudioConditions["busy"]=busy;
  pageStudioConditions["confirmation"]=pageStudioConfirmId!=null;
  if(labyrinthOpen&&MazeRun?["stock"] is JArray stock)
   pageStudioConditions["soldOut"]=stock.Count(item=>(bool?)item["sold"]==true);
  if(labyrinthOpen&&MazeRun!=null)pageStudioConditions["dawnPhase"]=MazePhase;
  if(stockState!=null)pageStudioConditions["shopStock"]=stockState;
 }

 string PageStudioOverlay(){
  if(shortcutsOpen)return "@shortcuts";
  if(settingsHubOpen)return "@settings";
  if(settingsCredits||artCredits)return "@credits";
  if(studyScopeOpen)return "@study-scope";
  if(reviewDeskOpen)return "@review-desk";
  if(companionSheet)return "@companion";
  if(reportCard!=null)return "@report";
  if(battleMenu)return "@battle-menu";
  if(studyCardExpanded)return "@expanded-card";
  if(equipmentConfirm!=null)return "@equipment-confirm-"+(equipmentConfirmOp??"other").ToLowerInvariant();
  if(growthReceiptOpen)return "@growth-receipt";
  if(trainConfirm)return "@training-confirm";
  if(confirmBackup!=null)return "@backup-confirm";
  if(homePanelKind!=HomePanel.None)return "@home-panel-"+((int)homePanelKind);
  if(stageDetails)return "@stage";
  if(statDetails)return "@stats";
  if(skillDetail>=0)return "@skill";
  if(memberGuide>=0)return "@member-guide";
  if(libraryDialog!=0&&partyLibrary)return "@party-dialog-"+libraryDialog;
  if(queryPanel!=RosterPanel.None)return "@roster-filter-"+((int)queryPanel);
  if(labyrinthOpen){
   if(dawnMenuOpen)return "@dawn-menu";
   if(dawnGuideOpen)return "@dawn-guide";
   if(dawnEnemyInfo>=0)return "@dawn-enemy";
   if(mazeModal!=null)return "@dawn-confirm-"+(mazeConfirmAction??"other");
   if(mazeInfo!=null)return "@dawn-info";
  }
  return "";
 }

 string PageStudioID(string file,int line,string kind){
  string site=Path.GetFileNameWithoutExtension(file)+"."+line+"."+kind;
  string prefix=pageStudioGroups.Count==0?"":pageStudioGroups[pageStudioGroups.Count-1]+"/";
  string context=prefix+site;
  pageStudioOccurrences.TryGetValue(context,out int index);
  pageStudioOccurrences[context]=index+1;
  return context+"."+index;
 }

 sealed class PageStudioGroup : IDisposable {
  readonly Brigade client;
  readonly Matrix4x4 matrix;
  public readonly bool visible;
  public PageStudioGroup(Brigade client,Rect rect,string label,string file,int line){
   this.client=client;
   matrix=GUI.matrix;
   var id=client.PageStudioID(file,line,"group");
   visible=client.PageStudioLayer(id,"group",label,ref rect,ref label,null,null,file,line,group:true);
   client.pageStudioGroups.Add(id);
  }
  public void Dispose(){
   GUI.matrix=matrix;
   client.pageStudioGroups.RemoveAt(client.pageStudioGroups.Count-1);
  }
 }

 PageStudioGroup UiGroup(Rect rect,string title,[CallerFilePath]string file="",[CallerLineNumber]int line=0){
  return PageStudioActive?new PageStudioGroup(this,rect,title,file,line):null;
 }

 bool PageStudioLayer(string id,string kind,string display,ref Rect rect,ref string text,
   Texture texture,Rect? uv,string file,int line,bool group=false){
  string route=renderedPageKey??PageStudioRoute();
  var edits=managedContent?["ui_edits"] as JObject;
  var edit=(JObject)(edits?[route+"/"+id]??edits?[id]);
  var resource=PageStudioResourceEdit(texture,route);
  if(resource!=null){
   if(edit==null)edit=(JObject)resource;
   else if(edit["asset"]==null){edit=(JObject)edit.DeepClone();edit["asset"]=resource["asset"];}
  }
  var shown=(string)edit?["visible"];
  var shownNow=!(shown=="never"||shown=="normal"&&busy||shown=="busy"&&!busy||
     shown=="study-open"&&(camp||desk||!PageStudioStudyOpen)||
     shown=="study-closed"&&(camp||desk||PageStudioStudyOpen)||
     shown!=null&&shown.StartsWith("shop-",StringComparison.Ordinal)&&shown!=PageStudioShopStock);
  if(pageStudioLayers!=null&&Event.current.type==EventType.Repaint){
   var a=GUIUtility.GUIToScreenPoint(rect.min);
   var b=GUIUtility.GUIToScreenPoint(rect.max);
   var applied=new Rect(rect.x+((float?)edit?["x"]??0),rect.y+((float?)edit?["y"]??0),
       (float?)edit?["width"]??rect.width,(float?)edit?["height"]??rect.height);
   var first=GUIUtility.GUIToScreenPoint(applied.min);
   var last=GUIUtility.GUIToScreenPoint(applied.max);
   var replacement=(string)edit?["asset"];
   string source=null;
   if(texture!=null)pageStudioTextureSources.TryGetValue(texture,out source);
   if(texture==Texture2D.whiteTexture)source=null;
   if(!string.IsNullOrEmpty(replacement)&&ManagedTexture(replacement))source="content:"+replacement;
   var row=new JObject{
    ["id"]=id,["route"]=route,["parent"]=pageStudioGroups.LastOrDefault(),["kind"]=kind,
    ["label"]=display,["path"]=Path.GetFileName(file),["line"]=line,["asset"]=source,
    ["texture"]=texture!=null&&texture!=Texture2D.whiteTexture?texture.name:null,
    ["enabled"]=GUI.enabled&&shownNow,["visible"]=shownNow,["edit"]=edit?.DeepClone(),
    ["rect"]=new JArray(first.x,first.y,last.x-first.x,last.y-first.y),
    ["local"]=new JArray(rect.x,rect.y,rect.width,rect.height),
    ["scale"]=new JArray(rect.width==0?1:(b.x-a.x)/rect.width,rect.height==0?1:(b.y-a.y)/rect.height)
   };
   if(texture!=null&&pageStudioResourceSlots.TryGetValue(texture,out var slot))row["slot"]=slot;
   if(uv.HasValue){
    Rect u=uv.Value;
    row["uv"]=new JArray(u.x,u.y,u.width,u.height);
   }
   pageStudioLayers.Add(row);
  }
  if(edit==null)return true;
  if(!shownNow)return false;
  float x=(float?)edit["x"]??0,y=(float?)edit["y"]??0;
  if(group)GUI.matrix*=Matrix4x4.Translate(new Vector3(x,y,0));
  else{
   rect.x+=x;rect.y+=y;
   if(edit["width"]!=null)rect.width=(float)edit["width"];
   if(edit["height"]!=null)rect.height=(float)edit["height"];
  }
  if(edit["text"]!=null)text=(string)edit["text"];
  return true;
 }

 bool PageStudioEdit(string site,string kind,ref Rect area,ref string text,ref Texture image,Rect? uv,
    string file,int line,out string id){
  id=null;
  if(!PageStudioActive)return true;
  id=PageStudioID(file,line,site);
   var formatted=string.IsNullOrWhiteSpace(text)?site:text;
  if(!PageStudioLayer(id,kind,formatted,ref area,ref text,image,uv,file,line))return false;
  if(kind=="image"){
   var edits=managedContent?["ui_edits"];
   var replacement=ManagedTexture((string)((edits?[renderedPageKey+"/"+id]??edits?[id])?["asset"]??
       PageStudioResourceEdit(image,renderedPageKey)?["asset"]));
   if(replacement)image=replacement;
  }
  return true;
 }

 void UiTexture(Rect rect,Texture texture,ScaleMode scaleMode=ScaleMode.StretchToFill,bool alphaBlend=true,
   float aspect=0,[CallerFilePath]string file="",[CallerLineNumber]int line=0){
  string label=null;
  if(PageStudioEdit("texture","image",ref rect,ref label,ref texture,null,file,line,out _))
   GUI.DrawTexture(rect,texture,scaleMode,alphaBlend,aspect);
 }

 void UiTexture(Rect rect,Texture texture,ScaleMode scaleMode,bool alphaBlend,float aspect,Color color,
   float border,float radius,[CallerFilePath]string file="",[CallerLineNumber]int line=0){
  string label=null;
  if(PageStudioEdit("rounded","image",ref rect,ref label,ref texture,null,file,line,out _))
   GUI.DrawTexture(rect,texture,scaleMode,alphaBlend,aspect,color,border,radius);
 }

 void UiTextureUV(Rect rect,Texture texture,Rect uv,bool alphaBlend=true,[CallerFilePath]string file="",[CallerLineNumber]int line=0){
  string label=null;
  var original=texture;
  if(PageStudioEdit("atlas","image",ref rect,ref label,ref texture,uv,file,line,out _))
   GUI.DrawTextureWithTexCoords(rect,texture,texture==original?uv:new Rect(0,0,1,1),alphaBlend);
 }

 void UiBox(Rect rect,GUIContent content,GUIStyle style,[CallerFilePath]string file="",[CallerLineNumber]int line=0){
  if(!PageStudioActive){GUI.Box(rect,content,style);return;}
  var original=style.normal.background;
  Texture texture=original;
  string text=content.text;
  if(!PageStudioEdit("box","image",ref rect,ref text,ref texture,null,file,line,out _))return;
  if(texture==original)GUI.Box(rect,content,style);
  else GUI.DrawTexture(rect,texture);
 }

 JToken PageStudioResourceEdit(Texture texture,string route){
  if(texture==null||!pageStudioResourceSlots.TryGetValue(texture,out string resource)||string.IsNullOrEmpty(resource))return null;
  return managedContent?["ui_edits"]?["page/"+route.Split('@')[0]+"/@resource/"+resource];
 }

 static T PageStudioSource<T>(T texture,string source,string slot=null) where T:Texture {
  if(texture&&contentClient?.PageStudioActive==true){
   contentClient.pageStudioTextureSources[texture]=source;
   slot=slot??(source.StartsWith("content:",StringComparison.Ordinal)?null:source);
   if(slot!=null){
    var slots=contentClient.pageStudioResourceSlots;
    if(!slots.TryGetValue(texture,out var prior))slots[texture]=slot;
    else if(prior!=slot)slots[texture]=null;
   }
  }
  return texture;
 }

 Texture PageStudioDerived(Texture texture,Texture original){
  if(PageStudioActive&&texture&&original&&pageStudioTextureSources.TryGetValue(original,out string source)){
   pageStudioResourceSlots.TryGetValue(original,out string slot);
   return PageStudioSource(texture,source,slot);
  }
  return texture;
 }

 bool UiButton(Rect rect,string caption,GUIStyle style=null,[CallerFilePath]string file="",[CallerLineNumber]int line=0){
  if(!PageStudioActive)return style==null?GUI.Button(rect,caption):GUI.Button(rect,caption,style);
  return UiButton(rect,new GUIContent(caption),style,file,line);
 }

 bool UiButton(Rect rect,GUIContent content,GUIStyle style=null,[CallerFilePath]string file="",[CallerLineNumber]int line=0){
  string label=string.IsNullOrEmpty(content.text)?content.tooltip:content.text,original=label;
  Texture unused=null;
  if(!PageStudioEdit("click","button",ref rect,ref label,ref unused,null,file,line,out var id))return false;
  if(guiPageStudioLock)return false;
  var edited=label==original?content:new GUIContent(label,content.image,content.tooltip);
  bool clicked=style==null?GUI.Button(rect,edited):GUI.Button(rect,edited,style);
  if(id==null)return clicked;
  return PageStudioActivate(id,label,clicked);
 }

 bool guiPageStudioLock => pageStudioConfirmId!=null&&!pageStudioConfirmationControls;

 bool PageStudioActivate(string id,string label,bool clicked){
  string target=renderedPageKey+"/"+id;
  if(!clicked&&pageStudioClickTarget==target&&GUI.enabled&&!busy&&Event.current.type==EventType.Repaint){
   clicked=true;
   pageStudioClickTarget=null;
  }
  bool approved=pageStudioApproval==target&&GUI.enabled;
  if(approved)pageStudioApproval=null;
  if(!approved&&GUI.enabled&&!busy&&pageStudioCommand?["replay"] is JArray replay&&
     pageStudioReplayIndex<replay.Count&&Time.realtimeSinceStartup>=pageStudioReplayAt&&
     (string)replay[pageStudioReplayIndex]==target&&Event.current.type==EventType.Repaint){
   pageStudioReplayIndex++;
   pageStudioReplayAt=Time.realtimeSinceStartup+.45f;
   clicked=true;
  }
  if(!approved&&!clicked)return false;
  var edits=managedContent?["ui_edits"];
  var edit=edits?[target]??edits?[id];
  var action=(string)edit?["click"];
  if(!approved&&action=="disabled")return false;
  if(!approved&&pageStudioDirectory!=null&&pageStudioClicks.Count<200)pageStudioClicks.Add(target);
  if(!approved&&action=="confirm"&&!pageStudioConfirmationControls){
   pageStudioConfirmId=target;
   pageStudioConfirmLabel=(string)edit["confirmation"]??label;
   return false;
  }
  return true;
 }

 void DrawPageStudioConfirmation(){
  if(pageStudioConfirmId==null)return;
  var prior=GUI.enabled;GUI.enabled=true;
  var matrix=GUI.matrix;
  GUI.matrix=Matrix4x4.Scale(new Vector3(Screen.width/1200f,Screen.height/800f,1));
  pageStudioConfirmationControls=true;
  GUI.Box(new Rect(350,292,500,202),pageStudioConfirmLabel);
  if(UiButton(new Rect(420,418,160,48),"取消")){pageStudioConfirmId=null;}
  else if(UiButton(new Rect(620,418,160,48),"确认")){
   pageStudioApproval=pageStudioConfirmId;
   pageStudioConfirmId=null;
  }
  pageStudioConfirmationControls=false;
  GUI.matrix=matrix;GUI.enabled=prior;
 }

 IEnumerator PageStudioFrames(){
  while(true){
   yield return new WaitForSecondsRealtime(.16f);
   string input=Path.Combine(pageStudioDirectory,"page-command.json");
   JObject command;
   try{command=JObject.Parse(File.ReadAllText(input));}
   catch(IOException){continue;}
   catch(JsonException){continue;}
   string id=(string)command["stamp"];
   if(string.IsNullOrEmpty(id)||id==pageStudioRequest)continue;
   pageStudioRequest=id;
   if((bool?)command["close"]==true){Application.Quit();yield break;}
   if(pageStudioResumeEdits&&string.IsNullOrEmpty(managedPreview))
    managedPreview=Environment.GetEnvironmentVariable("YL_PAGE_REPLAY_DRAFT");
   RefreshManagedContent();
   pageStudioReplayIndex=0;
   pageStudioTraceError=null;
   pageStudioReplayAt=Time.realtimeSinceStartup;
   pageStudioCommand=command;
   pageStudioClickTarget=(string)command["action"];
   if(pageStudioClickTarget!=null){
    float deadline=Time.realtimeSinceStartup+3;
    while(pageStudioClickTarget!=null&&Time.realtimeSinceStartup<deadline)
     yield return new WaitForSecondsRealtime(.12f);
    if(pageStudioClickTarget!=null)pageStudioTraceError="该控件已离开画面或暂不可用";
    pageStudioClickTarget=null;
    yield return new WaitForSecondsRealtime(.35f);
   }
   if(command["replay"] is JArray replay&&replay.Count>0){
    float deadline=Time.realtimeSinceStartup+Mathf.Min(180,16+replay.Count*3);
    while(pageStudioReplayIndex<replay.Count&&Time.realtimeSinceStartup<deadline)
     yield return new WaitForSecondsRealtime(.16f);
    if(pageStudioReplayIndex!=replay.Count)pageStudioTraceError="复现停在操作 "+(pageStudioReplayIndex+1);
    yield return new WaitForSecondsRealtime(.45f);
   }
   if(pageStudioTraceError==null&&(string)command["route"]==renderedPageKey&&command["scroll"] is JObject scrollState)
    RestorePageStudioScroll(scrollState);
   pageStudioTracing=true;
   yield return null;
   yield return new WaitForEndOfFrame();
   pageStudioTracing=false;
   var layers=pageStudioLayers;
   pageStudioLayers=null;
   pageStudioCommand=null;
   try{
    var conditions=JObject.FromObject(pageStudioConditions);
    string expected=(string)command["route"];
    if(pageStudioTraceError==null&&expected!=null&&expected!=renderedPageKey)
      pageStudioTraceError="复现到 "+renderedPageKey+"，目标是 "+expected;
    if(pageStudioTraceError==null&&command["conditions"]!=null&&!JToken.DeepEquals(command["conditions"],conditions))
      pageStudioTraceError="到达目标页面，页面条件与登记时有差异";
    if(pageStudioTraceError==null&&command["replay"]!=null)pageStudioResumeEdits=true;
    var payload=new JObject{
     ["stamp"]=id,["route"]=renderedPageKey,["width"]=Screen.width,["height"]=Screen.height,
     ["conditions"]=conditions,["layers"]=layers??new JArray(),
     ["scroll"]=PageStudioScrollState(),
     ["clicks"]=new JArray(pageStudioClicks),["error"]=pageStudioTraceError
    };
    var frame=ScreenCapture.CaptureScreenshotAsTexture();
    try{WritePageStudio(Path.Combine(pageStudioDirectory,"page-"+id+".jpg"),frame.EncodeToJPG(86));}
    finally{Destroy(frame);}
    WritePageStudio(Path.Combine(pageStudioDirectory,"page-"+id+".json"),System.Text.Encoding.UTF8.GetBytes(payload.ToString(Formatting.None)));
   }catch(IOException){}
  }
 }

 static void WritePageStudio(string file,byte[] data){
  var tmp=file+".tmp";
  File.WriteAllBytes(tmp,data);
  if(File.Exists(file))File.Replace(tmp,file,null);
  else File.Move(tmp,file);
 }
}
