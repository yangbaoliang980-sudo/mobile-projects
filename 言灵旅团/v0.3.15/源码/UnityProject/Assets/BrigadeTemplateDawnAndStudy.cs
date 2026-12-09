using System;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 JObject DawnLandingTemplateData(bool sample=false){
  string[] names={"累计积分","强化碎片","远征金币"},keys={"score","shards","coins"};
  int tickets=(int?)maze?["tickets"]??(sample?99:0);
  var routes=managedContent?["dawn"] as JArray;
  bool hasRoutes=routes?.Count>0;
  string route=hasRoutes&&managedDawnRoute>=0&&managedDawnRoute<routes.Count?(string)routes[managedDawnRoute]["name"]:"内置路线";
  var previous=maze?["last_departure"] as JObject;
  return new JObject{
   ["resources"]=new JArray(keys.Select((key,i)=>new JObject{
    ["id"]=key,["label"]=names[i],["balance"]=((int?)maze?[key]??0).ToString("N0")
   })),
   ["hasRoutes"]=hasRoutes,["routeLabel"]="路线 · "+route,
   ["guideName"]=heroNames[homeHero]+" · 远征向导",
   ["guide"]=tickets>0?"护照准备好了。\n选择同行公会，探索三个区域，\n带回遗物与成长奖励吧！":
    "护照暂时用完了。\n仍可进行无奖励练习；\n日本时间12:00补充护照。",
   ["ticketsText"]="持有护照 "+tickets+" / 99",["hasPrevious"]=previous!=null,
   ["readyObjectives"]=(maze?["objectives"] as JArray)?.Count(row=>(bool?)row["ready"]==true&&(string)row["kind"]!="score")??0
  };
 }
 bool DawnLandingTemplateAction(string action){
  if(busy)return false;
  switch(action){
   case "dawn-landing.back":MazeBack();return true;
   case "dawn-landing.about":
    mazeInfo="三区域分支远征\n\n选择同行公会后，确认护照与加成，再招募三位初始伙伴。\n遗物和招募仅对本局有效；永久强化、积分与结算奖励会保留。\n每天日本时间12:00补充1张护照，上限99。无奖励练习不消耗护照。";return true;
   case "dawn-landing.history":mazePage="about";return true;
   case "dawn-landing.route":
    var routes=managedContent?["dawn"] as JArray;
    if(routes==null||routes.Count==0)return false;
    managedDawnRoute=managedDawnRoute+1>=routes.Count?-1:managedDawnRoute+1;return true;
   case "dawn-landing.guild":mazeReuseDeparture=false;mazePage="guild";mazeScroll=Vector2.zero;return true;
   case "dawn-landing.previous":
    if(!(maze?["last_departure"] is JObject previous))return false;
    mazeGuild=(string)previous["guild"];mazeDifficulty=(int)previous["difficulty"];mazePractice=(bool)previous["practice"];
    mazeReuseDeparture=true;MazeConfirm("出发确认","depart_preview");return true;
   case "dawn-landing.permanent":mazePage="permanent_shop";return true;
   case "dawn-landing.alpha":mazePage="alpha";return true;
   case "dawn-landing.objectives":mazePage="objectives";mazeScroll=Vector2.zero;return true;
   case "dawn-landing.rewards":mazePage="rewards";mazeScroll=Vector2.zero;return true;
   case "dawn-landing.relics":mazePage="relics";mazeScroll=Vector2.zero;return true;
   case "dawn-landing.warehouse":mazePage="inventory";return true;
   default:return false;
  }
 }
 JObject DawnDepartureTemplateData(bool sample=false,bool noPassport=false){
  var guild=maze?["guilds"]?.FirstOrDefault(row=>(string)row["id"]==mazeGuild);
  string name=(string)guild?["name"]??"同行公会";
  int cost=mazePractice?0:1,tickets=(int?)maze?["tickets"]??(sample&&!noPassport?99:0);
  var relics=new JArray();
  if(guild?["relics"] is JArray choices)
   foreach(string key in choices.Values<string>()){
    var relic=maze?["relic_catalog"]?[key];
    relics.Add(new JObject{["id"]=key,["name"]=(string)relic?["name"]??key,["description"]=(string)relic?["description"]??""});
   }
  if(sample&&relics.Count==0)relics.Add(new JObject{["id"]="sample",["name"]="出发遗物",["description"]="随同行公会提供的本局加成"});
  var prior=maze?["last_departure"]?["members"] as JArray;
  string group=prior==null?"":string.Join("、",prior.Values<string>().Select(MazeName));
  return new JObject{
   ["summary"]=(mazePractice?"不消耗护照，与「":"消耗 1 张护照，与「")+name+"」一起出发。\n"+
    (mazePractice?"可用局内金币、招募与遗物，归还无永久奖励。":"按结算规则领取永久奖励。")+"\n"+
    (qaDemoSource||demoLabel!=""||sample?"旅团示例牌组 · 评分记录在本次试玩":"当前 Anki 资料库 · 评分以实际回执为准"),
   ["relics"]=relics,["passport"]="持有护照     "+tickets+"   →   "+Mathf.Max(0,tickets-cost),
   ["canDepart"]=(guild!=null||sample)&&tickets>=cost&&!busy,["reuse"]=mazeReuseDeparture,
   ["reuseText"]="难度 "+mazeDifficulty+" · "+group,["difficultyText"]="难度 "+mazeDifficulty+" · 更改",
   ["beginLabel"]=mazePractice?"开始练习":"出发"
  };
 }
 bool DawnDepartureTemplateAction(string action,JObject data){
  if(busy)return false;
  switch(action){
   case "departure.cancel":mazeModal=null;return true;
   case "departure.next-difficulty":
    if(mazeReuseDeparture)return false;
    mazeDifficulty=mazeDifficulty%Mathf.Max(1,(int?)maze?["difficulty_unlocked"]??1)+1;return true;
   case "departure.begin":
    if((bool?)data["canDepart"]!=true||MazeRun!=null)return false;
    var request=new JObject{["guild"]=mazeGuild,["difficulty"]=mazeDifficulty,["practice"]=mazePractice};
    if(mazeReuseDeparture)request["reuse"]=true;
    var routes=managedContent?["dawn"] as JArray;
    if(routes!=null&&managedDawnRoute>=0&&managedDawnRoute<routes.Count)request["route"]=routes[managedDawnRoute]["id"];
    mazeModal=null;mazePage="";mazeInitial.Clear();mazeDraftRun=null;
    MazeRequest("depart",null,request);mazeReuseDeparture=false;return true;
   default:return false;
  }
 }
 JObject StudyLayoutTemplateDraft(){
  var o=studyLayoutDraft;
  return new JObject{["rows"]=o.rows,["columns"]=o.columns,["font"]=o.font,["padding"]=o.padding,
   ["party"]=studyPreviewParty,["back"]=studyPreviewBack};
 }
 void RestoreStudyLayoutTemplateDraft(JObject draft){
  var o=studyLayoutDraft;
  o.rows=(int?)draft["rows"]??o.rows;o.columns=(int?)draft["columns"]??o.columns;
  o.font=(int?)draft["font"]??o.font;o.padding=(int?)draft["padding"]??o.padding;
  ClampStudyLayout(o);
  studyPreviewParty=Mathf.Clamp((int?)draft["party"]??5,1,5);
  studyPreviewBack=(bool?)draft["back"]==true;
 }
 JObject StudyLayoutTemplateData(bool sample=false){
  var o=studyLayoutDraft??StudyLayout;
  var r=StudyRect(o);var body=StudyCardBody(r);
  var partyArea=new Rect(24,570,r.x-40,197);
  return new JObject{
   ["height"]="高度："+o.rows+" 行（换行也占一行）",["width"]="宽度：每行约 "+o.columns+" 个汉字",
   ["dimensions"]="整框 "+Mathf.RoundToInt(r.width*Screen.width/1200)+" × "+Mathf.RoundToInt(r.height*Screen.height/800)+
    " 像素 · 屏宽 "+(r.width/12).ToString("0.0")+"% · 屏高 "+(r.height/8).ToString("0.0")+"% · 容量约 "+o.rows*o.columns+" 字",
   ["partyLabel"]="角色数量参照："+studyPreviewParty+" 人",
   ["sampleShell"]=TemplateRectData(r),["sampleBody"]=TemplateRectData(body),["sampleContent"]=TemplateRectData(StudyCardContent(body,o)),
   ["sampleTitle"]=studyPreviewBack?"学习卡片 · 反面":"学习卡片 · 正面",
   ["sampleTitleRect"]=TemplateRectData(new Rect(r.x+16,r.y+8,r.width-32,32)),
   ["flipRect"]=TemplateRectData(new Rect(r.x+18,r.yMax-62,r.width-36,31)),
   ["sampleFooter"]="固定高度 · 超长字段分页阅读",
   ["sampleFooterRect"]=TemplateRectData(new Rect(r.x+16,r.yMax-29,r.width-32,25)),
   ["partyArea"]=TemplateRectData(partyArea),["partyGuide"]=TemplateRectData(new Rect(24,535,partyArea.width,30)),
   ["fontAndPadding"]="字号 "+o.font+" · 内边距 "+o.padding,["error"]=sample?"":studyLayoutError,
   ["rows"]=o.rows,["columns"]=o.columns
  };
 }
 void DrawStudyLayoutTemplateParty(Rect rect){
  float width=136*Screen.height/800f/(Screen.width/1200f);
  for(int i=0;i<studyPreviewParty;i++){
   float x=rect.x+rect.width*(i+.5f)/studyPreviewParty;
   FaceBox(new Rect(x-width/2,rect.y+14,width,124),i);
   Type(new Rect(x-width/2,rect.y+150,width,30),"角色 "+(i+1),17,Color.white);
  }
 }
 void DrawStudyLayoutTemplateSample(Rect rect){
  var o=studyLayoutDraft??StudyLayout;
  string sample=(string)templateContext?["ui"]?["sample"];
  if(string.IsNullOrEmpty(sample))sample=studyPreviewBack?"关闭\n例句：出かける前に窓を閉めてください。":"閉める";
  DrawStudyFace(rect,sample,null,o.font);
 }
 void DrawStudyLayoutTemplateSlider(Rect rect,string property){
  var o=studyLayoutDraft??StudyLayout;
  bool font=property=="font";
  int current=font?o.font:o.padding;
  int next=Mathf.RoundToInt(GUI.HorizontalSlider(rect,current,font?16:6,font?26:18));
  if(templateDesign!=null)return;
  if(font)o.font=next;else o.padding=next;
 }
 bool StudyLayoutTemplateAction(string action,JObject data){
  var o=studyLayoutDraft;
  if(o==null)return false;
  int number=(int?)data["argument"]??0;
  switch(action){
   case "study-layout.rows":o.rows+=number;ClampStudyLayout(o);return true;
   case "study-layout.columns":o.columns+=number;ClampStudyLayout(o);return true;
   case "study-layout.party":studyPreviewParty=Mathf.Clamp(number,1,5);return true;
   case "study-layout.flip":studyPreviewBack=!studyPreviewBack;return true;
   case "study-layout.cancel":studyLayoutPreview=false;templateValues.Remove("settings.study-layout/sample");return true;
   case "study-layout.save":
    try{
     Directory.CreateDirectory(Path.GetDirectoryName(StudyLayoutPath));
     File.WriteAllText(StudyLayoutPath,JsonUtility.ToJson(o,true));
     studyLayout=o;studyLayoutPreview=false;templateValues.Remove("settings.study-layout/sample");return true;
    }catch(IOException e){studyLayoutError="保存失败："+e.Message;return false;}
   default:return false;
  }
 }
}
