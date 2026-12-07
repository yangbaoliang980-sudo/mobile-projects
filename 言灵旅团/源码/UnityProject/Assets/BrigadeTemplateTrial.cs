using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Globalization;
using System.Linq;
using System.Text;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 string templateTrialDirectory,templateTrialRequest,templateTrialError;
 JObject templateDesign;
 string templateDesignOutcome;
 readonly List<JObject> templateInputs=new List<JObject>();
 TemplateControl[] templatePreviousControls=Array.Empty<TemplateControl>();
 JArray templateReplay;
 int templateReplayIndex;
 float templateReplayReady;
 JObject templatePendingObservation;
 int templateRecordFrame;
 int templateCheckedStep;
 JObject templateStepExpected,templateStepActual;
 string TemplateMemoryPath=>Path.Combine(templateTrialDirectory??Application.persistentDataPath,"template-page-state.json");

 void InitializeTemplateRuntime(){
  templateTrialDirectory=Environment.GetEnvironmentVariable("YL_TEMPLATE_STUDIO");
  if(string.IsNullOrEmpty(templateTrialDirectory))templateTrialDirectory=null;
  try{
   var data=JObject.Parse(File.ReadAllText(TemplateMemoryPath));
   foreach(var value in data)if(value.Value.Type==JTokenType.String)templateValues[value.Key]=(string)value.Value;
  }catch(IOException){}catch(JsonException){}
  if(templateTrialDirectory==null)return;
  var design=Environment.GetEnvironmentVariable("YL_TEMPLATE_DESIGN");
  if(!string.IsNullOrEmpty(design))templateDesign=JObject.Parse(design);
  Application.runInBackground=true;
  StartCoroutine(TemplateTrialCommands());
 }
 void SaveTemplateMemory(){
  try{WritePageStudio(TemplateMemoryPath,Encoding.UTF8.GetBytes(JObject.FromObject(templateValues).ToString(Formatting.None)));}
  catch(IOException){}
 }
 void EndTemplateDrawing(){
  if(Event.current.type!=EventType.Repaint||templateTrialDirectory==null&&templateDefinition==null)return;
  templatePreviousControls=templateControls.ToArray();
  if(templatePendingObservation!=null&&!busy&&Time.frameCount>templateRecordFrame){
   templatePendingObservation["expect"]=TemplateTrialObservation();
   templatePendingObservation=null;
  }
  if(templateTrialDirectory==null||templateTrialError!=null||templateReplay==null||templateReplayIndex>=templateReplay.Count||
     busy||Time.realtimeSinceStartup<templateReplayReady)return;
  if(!CompareTemplateStep())return;
  var step=templateReplay[templateReplayIndex] as JObject;
  string target=(string)step?["target"];
  var control=templatePreviousControls.FirstOrDefault(value=>value.target==target&&value.enabled&&
       TemplateTrialControlVisible(value));
  if(control==null)return;
  string kind=(string)step["type"],value=(string)step["value"];
  {
   if(kind=="text"&&control.kind=="input"){
    templateValues[control.target]=value??"";
    SaveTemplateMemory();
    RecordTemplateInput(kind,target,value);
   }else if(kind=="scroll"&&(control.kind=="scroll"||control.kind=="scroll-x")&&float.TryParse(value,NumberStyles.Float,CultureInfo.InvariantCulture,out var y)){
    templateScroll[target]=control.kind=="scroll-x"?new Vector2(Mathf.Max(0,y),0):new Vector2(0,Mathf.Max(0,y));RecordTemplateInput(kind,target,value);
   }else if(kind=="gesture"&&control.kind=="gesture"){
    InvokeTemplateGesture(control,value);
   }else if(control.kind=="button"&&(kind=="click"||kind=="key")){
    if(kind=="key"&&!TemplateButtonMatchesKey(control,value)){
     templateTrialError="快捷键与登记时不同："+value;return;
    }
    if(!InvokeTemplateControl(control,kind,value)){
     templateTrialError="操作未执行："+target;return;
    }
   }else {templateTrialError="输入类型与目标元素不符："+target;return;}
   templateReplayIndex++;
   templateReplayReady=Time.realtimeSinceStartup+.28f;
  }
 }
 bool CompareTemplateStep(){
  if(templateCheckedStep>=templateReplayIndex)return true;
  var expected=templateReplay[templateCheckedStep]?["expect"] as JObject;
  templateCheckedStep++;
  if(expected==null)return true;
  var actual=TemplateTrialObservation();
  foreach(var field in expected)if(!TemplateEquivalent(field.Value,actual[field.Key])){
   templateTrialError="步骤 "+templateCheckedStep+" 结果不一致："+field.Key;
   templateStepExpected=expected;templateStepActual=actual;return false;
  }
  return true;
 }
 static bool TemplateNull(JToken value){
  return value==null||value.Type==JTokenType.Null||value.Type==JTokenType.Undefined||
   value.Type==JTokenType.String&&(string)value==null;
 }
 static bool TemplateEquivalent(JToken expected,JToken actual){
  if(JToken.DeepEquals(expected,actual)||TemplateNull(expected)&&TemplateNull(actual))return true;
  bool expectedNumber=expected?.Type==JTokenType.Float||expected?.Type==JTokenType.Integer;
  bool actualNumber=actual?.Type==JTokenType.Float||actual?.Type==JTokenType.Integer;
  if(expectedNumber&&actualNumber)return TemplateNumber(expected)==TemplateNumber(actual);
  if(expected is JObject before&&actual is JObject after)
   return before.Count==after.Count&&before.Properties().All(field=>after.ContainsKey(field.Name)&&TemplateEquivalent(field.Value,after[field.Name]));
  if(expected is JArray prior&&actual is JArray next)
   return prior.Count==next.Count&&Enumerable.Range(0,prior.Count).All(i=>TemplateEquivalent(prior[i],next[i]));
  return false;
 }
 bool TemplateButtonMatchesKey(TemplateControl control,string key){
  if(key==null)return false;
  return (string)templateDefinition?["keys"]?[key]==control.id||
   ((key=="Return"||key=="KeypadEnter")&&templateFocus==control.target);
 }
 void RecordTemplateInput(string kind,string target,string value=null){
  if(templateTrialDirectory==null||templateInputs.Count>=512)return;
  var step=new JObject{["type"]=kind,["target"]=target};
  if(value!=null)step["value"]=value;
  templateInputs.Add(step);
  templatePendingObservation=step;templateRecordFrame=Time.frameCount;
 }
 bool InvokeTemplateControl(TemplateControl control,string kind,string value=null){
  if(!control.enabled)return false;
  if(control.node["argument"] is JValue argument){
   control.data=(JObject)control.data.DeepClone();
   control.data["argument"]=argument.DeepClone();
  }
  bool applied=!string.IsNullOrEmpty((string)control.node["flow"])?StartTemplateFlow(control):
    !string.IsNullOrEmpty(control.action)&&RunTemplateAction(control.action,control.data);
  if(applied)RecordTemplateInput(kind,control.target,value);
  return applied;
 }
 bool RunTemplateAction(string action,JObject data,Action<string> result=null){
  if(templateDesign!=null){
   if(action=="study.open"){templateDesign["state"]="expanded";return true;}
   if(action=="study.close"){templateDesign["state"]="collapsed";return true;}
   if(action=="study.next"||action=="study.previous"){
    ChangeTemplateStudyPage(action=="study.next"?1:-1);return true;
   }
   templateDesignOutcome=(string)templateDesign["branch"];
   result?.Invoke(templateDesignOutcome);return true;
  }
  if(action.StartsWith("open:",StringComparison.Ordinal))return OpenTemplateOverlay(action.Substring(5),data,result);
  if(action=="template.close"){
   bool closed=CloseTemplateOverlay("cancel");
   if(closed)result?.Invoke("success");
   return closed;
  }
  if(action.StartsWith("study.",StringComparison.Ordinal)){
   bool applied=TemplateStudyAction(action);
   if(applied)result?.Invoke("success");
   return applied;
  }
  if(action.StartsWith("settings.",StringComparison.Ordinal)||action.StartsWith("shortcuts.",StringComparison.Ordinal)){
   bool applied=action.StartsWith("settings.",StringComparison.Ordinal)?SettingsTemplateAction(action,data):ShortcutsTemplateAction(action,data);
   if(applied)result?.Invoke("success");
   return applied;
  }
  if(action.StartsWith("home.",StringComparison.Ordinal)||action.StartsWith("board.",StringComparison.Ordinal)||
     action.StartsWith("adventure.",StringComparison.Ordinal)||action.StartsWith("growth.",StringComparison.Ordinal)||
     action.StartsWith("dawn-menu.",StringComparison.Ordinal)){
   bool applied=action.StartsWith("home.",StringComparison.Ordinal)?HomeTemplateAction(action,data):
    action.StartsWith("board.",StringComparison.Ordinal)?BoardTemplateAction(action,data):
    action.StartsWith("adventure.",StringComparison.Ordinal)?AdventureTemplateAction(action,data):
    action.StartsWith("growth.",StringComparison.Ordinal)?GrowthDetailsTemplateAction(action,data):DawnMenuTemplateAction(action);
   if(applied)result?.Invoke("success");
   return applied;
  }
  if(action.StartsWith("dawn-landing.",StringComparison.Ordinal)||action.StartsWith("departure.",StringComparison.Ordinal)||
     action.StartsWith("study-layout.",StringComparison.Ordinal)){
   bool applied=action.StartsWith("dawn-landing.",StringComparison.Ordinal)?DawnLandingTemplateAction(action):
    action.StartsWith("departure.",StringComparison.Ordinal)?DawnDepartureTemplateAction(action,data):StudyLayoutTemplateAction(action,data);
   if(applied)result?.Invoke("success");
   return applied;
  }
  if(action.StartsWith("route.",StringComparison.Ordinal)){
   bool applied=DawnRouteTemplateAction(action,data);
   if(applied)result?.Invoke("success");
   return applied;
  }
  if(action.StartsWith("training.",StringComparison.Ordinal)){
   bool applied=CharacterTrainingTemplateAction(action,data);
   if(applied)result?.Invoke("success");
   return applied;
  }
  if(action.StartsWith("battle-hud.",StringComparison.Ordinal)||action.StartsWith("battle-menu.",StringComparison.Ordinal)||action.StartsWith("battle-relics.",StringComparison.Ordinal)){
   bool applied=BattleTemplateAction(action);
   if(applied)result?.Invoke("success");
   return applied;
  }
  if(action.StartsWith("skills.",StringComparison.Ordinal)||action.StartsWith("growth-confirm.",StringComparison.Ordinal)||
     action.StartsWith("experience.",StringComparison.Ordinal)){
   bool applied=TrainingConfirmationTemplateAction(action,data);
   if(applied)result?.Invoke("success");
   return applied;
  }
  return TemplateDawnAction(action,data,result);
 }
 void DrawTemplateGesture(TemplateControl control){
  if(!control.enabled)return;
  var e=Event.current;
  if(e.type==EventType.MouseDown&&e.button==0&&control.area.Contains(e.mousePosition)){
   templatePointerHeld=true;templatePointerTarget=control.target;templatePress=e.mousePosition;e.Use();
  }else if(templatePointerHeld&&templatePointerTarget==control.target){
   if(e.type==EventType.MouseUp&&e.button==0){
    float delta=e.mousePosition.y-templatePress.y;
    templatePointerHeld=false;
    InvokeTemplateGesture(control,Mathf.Abs(delta)<28?"tap":delta<0?"up":"down");
    e.Use();
   }else if(e.type==EventType.MouseDrag)e.Use();
  }
 }
 void InvokeTemplateGesture(TemplateControl control,string direction){
  string route=(string)control.node["gestures"]?[direction];
  if(route==null||!RunTemplateAction(route,control.data))return;
  RecordTemplateInput("gesture",control.target,direction);
 }
 IEnumerator TemplateTrialCommands(){
  while(true){
   yield return new WaitForSecondsRealtime(.1f);
   JObject command;
   try{command=JObject.Parse(File.ReadAllText(Path.Combine(templateTrialDirectory,"template-command.json")));}
   catch(IOException){continue;}
   catch(JsonException){continue;}
   string stamp=(string)command["stamp"];
   if(stamp==null||stamp==templateTrialRequest)continue;
   templateTrialRequest=stamp;
   if((bool?)command["close"]==true){Application.Quit();yield break;}
   if((bool?)command["reload"]==true)RefreshManagedContent();
   templateTrialError=null;
   templateReplay=command["steps"] as JArray??new JArray();
   templateReplayIndex=0;templateReplayReady=Time.realtimeSinceStartup;
   templateCheckedStep=0;templateStepExpected=templateStepActual=null;
   float deadline=Time.realtimeSinceStartup+Mathf.Min(180,6+templateReplay.Count*3);
   while(templateReplayIndex<templateReplay.Count&&templateTrialError==null&&Time.realtimeSinceStartup<deadline)
    yield return new WaitForSecondsRealtime(.1f);
   if(templateReplayIndex<templateReplay.Count&&templateTrialError==null)
    templateTrialError="步骤 "+(templateReplayIndex+1)+" 无法定位可用模板控件";
   if(templateReplay.Count>0){
    while(busy&&Time.realtimeSinceStartup<deadline)yield return new WaitForSecondsRealtime(.15f);
    yield return new WaitForSecondsRealtime(.28f);
   }
   if(templateTrialError==null)CompareTemplateStep();
   templateReplay=null;
   yield return new WaitForEndOfFrame();
   var expected=command["expect"] as JObject;
   var actual=TemplateTrialState();
   if(templateTrialError==null&&expected!=null)
    foreach(var entry in expected)if(!TemplateEquivalent(entry.Value,actual[entry.Key])){templateTrialError="结果不一致："+entry.Key;break;}
   var result=new JObject{
    ["stamp"]=stamp,["actual"]=templateStepActual??actual,["expected"]=templateStepExpected??expected,["error"]=templateTrialError,
    ["step"]=templateReplayIndex,["inputs"]=new JArray(templateInputs),
    ["controls"]=new JArray(templatePreviousControls.Where(TemplateTrialControlVisible).Select(c=>new JObject{
     ["id"]=c.id,["target"]=c.target,["kind"]=c.kind,["enabled"]=c.enabled,["rect"]=TemplateRectData(c.area)
    }))
   };
   try{WritePageStudio(Path.Combine(templateTrialDirectory,"template-"+stamp+".json"),Encoding.UTF8.GetBytes(result.ToString(Formatting.None)));}
   catch(IOException){}
  }
 }
 bool TemplateTrialControlVisible(TemplateControl control){
  return control.target.StartsWith(templateId+"/",StringComparison.Ordinal)||
   templateId=="battle.study"&&!studyCardExpanded&&!battleMenu&&!relicPanel&&
    control.target.StartsWith("battle.hud/",StringComparison.Ordinal);
 }
 JObject TemplateTrialState(){
  var presence=templateDefinition!=null;
  return new JObject{
   ["template"]=presence?templateId:null,["state"]=presence?templateState:null,["width"]=presence?templateWidth:null,
   ["designOutcome"]=templateDesignOutcome,
   ["drawnTemplates"]=new JArray(declaredTemplatesDrawn.OrderBy(id=>id)),
   ["homeSlots"]=residenceState?["home_slots"]?.DeepClone(),["bgmEnabled"]=BgmEnabled,["settingsCategory"]=settingsCategory,
   ["growthTab"]=characterDetailTab,["growthSection"]=EquipmentSection,
   ["skillLevels"]=equipmentCharacters?.ElementAtOrDefault(equipmentCharacter) is EquipmentCharacter activeCharacter?
     equipmentGrowth?[activeCharacter.character_id]?["skills"]?.DeepClone():null,
   ["growthRank"]=equipmentCharacters?.ElementAtOrDefault(equipmentCharacter) is EquipmentCharacter rankedCharacter?((int?)equipmentGrowth?[rankedCharacter.character_id]?["rank"]??1):1,
   ["growthCrystals"]=MaterialCount("远征强化晶石"),
   ["mapPan"]=templateScroll.TryGetValue("dawn.route/map-canvas",out Vector2 location)?location.x:0,
   ["dawnTickets"]=maze?["tickets"],["studyLayoutDraft"]=studyLayoutPreview?StudyLayoutTemplateDraft():null,
   ["route"]=PageStudioRoute()+PageStudioOverlay(),["busy"]=busy,["modal"]=mazeConfirmAction=="buy"&&mazeModal!=null,
   ["shopSelection"]=mazeConfirmAction=="buy"&&mazeModal!=null?mazeConfirmChoice:null,
   ["dawnMoney"]=MazeRun?["money"],["dawnStock"]=MazeRun?["stock"]?.DeepClone(),
   ["dawnGuideStep"]=MazeRun?["guide"]?["step"],["dawnPaid"]=MazeRun?["paid"],
   ["permanentCoins"]=maze?["coins"],["permanentInventory"]=maze?["inventory"]?.DeepClone(),
   ["cardOpen"]=studyCardExpanded,["cardPage"]=templateStudyPage+1,["cardPages"]=templateStudyCount,
   ["cardOffset"]=templateStudyOffset,["cardToken"]=VisibleStudyCard()?.token,["cardAnswer"]=!string.IsNullOrEmpty(answer),
   ["turn"]=session?.frame?.turn,["notice"]=templateId=="dawn.buy"?(string)templateContext?["notice"]??notice:notice,
   ["inputs"]=JObject.FromObject(templateValues)
  };
 }
 JObject TemplateTrialObservation(){
  var snapshot=TemplateTrialState();
  var output=new JObject();
  foreach(string key in new[]{"template","state","route","modal","shopSelection","dawnMoney","dawnStock",
       "cardOpen","cardPage","cardOffset","cardToken","cardAnswer","turn","notice","inputs","studyLayoutDraft"})
   output[key]=snapshot[key]?.DeepClone();
  if(templateId=="dawn.route")output["mapPan"]=snapshot["mapPan"]?.DeepClone();
  return output;
 }
}
