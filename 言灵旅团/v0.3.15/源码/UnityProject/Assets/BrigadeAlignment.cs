using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 // Zero means no affinity restriction; each element is independently selectable.
 public static bool AffinitySelected(int mask,int index){return index==0?mask==0:(mask&(1<<(index-1)))!=0;}
 public static int ToggleAffinity(int mask,int index){return index==0?0:mask^(1<<(index-1));}
 string MemberAffinity(string id){return (string)playerProfile?["affinity"]?[id]??(string)equipmentAffinity?[id];}
 bool AffinityMatches(JToken member,int mask){
  if(mask==0)return true;
  string affinity=MemberAffinity((string)member["character_id"]);
  int index=Array.IndexOf(affinityLabels,affinity);
  return index>0&&AffinitySelected(mask,index);
 }
 bool recruitPresentationOpen;
 float recruitRevealStart;
 int recruitHero;
 bool alignmentRenderQA;
 bool alignmentReportQA;
 Texture2D recruitStageArt,recruitGemArt;
 float recruitQaAge=.65f;
 void LoadRecruitArt(){
  if(!recruitStageArt)recruitStageArt=ContentTexture("Alignment/memory-observatory");
  if(!recruitGemArt)recruitGemArt=ContentTexture("UI/gem-icon");
 }
 System.Collections.IEnumerator RunAlignmentRenderQA(){
  LoadRecruitArt();alignmentRenderQA=true;
  string dir=Environment.GetEnvironmentVariable("YL_PRESENTATION_CAPTURE");
  if(string.IsNullOrEmpty(dir)){Application.Quit(2);yield break;}
  System.IO.Directory.CreateDirectory(dir);
  var sample=new JArray();
  for(int i=0;i<10;i++)sample.Add(new JObject{["kind"]=i==2?"five":"shard",["name"]=i==2?"五星记忆":"角色记忆碎片",["amount"]=i==2?1:3+i%4});
  equipmentRecruitResult=new JObject{["results"]=sample};
  recruitHero=0;recruitPresentationOpen=true;recruitRevealStart=Now;
  yield return new WaitForSecondsRealtime(.65f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"summon-stage.png"));
  yield return new WaitForSecondsRealtime(.8f);recruitQaAge=10;
  yield return new WaitForSecondsRealtime(.8f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"summon-results.png"));
  yield return new WaitForSecondsRealtime(.6f);
  session=new Session{id="alignment-report-fixture",frame=new Frame{units=new Unit[9]},final_damage=new System.Collections.Generic.Dictionary<string,int[]>()};
  for(int i=0;i<9;i++){
   string id="qa-"+i;
   session.frame.units[i]=new Unit{unit_id=id,side=i<5?"PLAYER":"ENEMY",definition_id=i<5?Skins[i].battle:"MOCK_ENEMY_003",slot=i%5,hp=20+i,max_hp=100};
   session.final_damage[id]=new[]{120-i*10,25+i*3};
  }
  reportBattle=session.id;alignmentReportQA=true;
  yield return new WaitForSecondsRealtime(.5f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"damage-report-top.png"));
  yield return new WaitForSecondsRealtime(.5f);damageReportScroll=new Vector2(0,400);
  yield return new WaitForSecondsRealtime(.5f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"damage-report-bottom.png"));
  yield return new WaitForSecondsRealtime(.5f);
  Debug.Log("ALIGNMENT_RENDER_QA_PASS: rendering fixture only; no backend connection");
  Application.Quit();
 }
 void OpenRecruitPresentation(){
  var results=equipmentRecruitResult?["results"] as JArray;
  if(results==null||(results.Count!=1&&results.Count!=10))return;
  string resultCharacter=(string)equipmentRecruitResult?["character_id"];
  recruitHero=!string.IsNullOrEmpty(resultCharacter)?IdentityIndex(resultCharacter):equipmentCharacters!=null&&equipmentCharacters.Length>0?IdentityIndex(equipmentCharacters[Mathf.Clamp(equipmentCharacter,0,equipmentCharacters.Length-1)].character_id):0;
  LoadRecruitArt();recruitRevealStart=Now;recruitPresentationOpen=true;
 }
 void RecruitRing(Vector2 center,float radius,float rotation,Color color,int segments=64){
  for(int i=0;i<segments;i++){
   float a=rotation+i*Mathf.PI*2/segments,b=rotation+(i+1)*Mathf.PI*2/segments;
   Stroke(center+new Vector2(Mathf.Cos(a),Mathf.Sin(a))*radius,center+new Vector2(Mathf.Cos(b),Mathf.Sin(b))*radius,2,color);
  }
 }
 void DrawRecruitPresentation(){
  var results=equipmentRecruitResult?["results"] as JArray;
  if(results==null){recruitPresentationOpen=false;return;}
  float age=alignmentRenderQA?recruitQaAge:Now-recruitRevealStart;
  bool reduced=presentationMotion=="none"||presentationMotion=="reduced";
  if(reduced)age=10;
  var ev=Event.current;
  if(ev.type==EventType.KeyDown&&BackShortcut(ev)){
   if(age<3.5f)recruitRevealStart=Now-10;else recruitPresentationOpen=false;
   ev.Use();return;
  }
  Fill(new Rect(0,0,1200,800),new Color(.035f,.075f,.16f));
  LoadRecruitArt();
  if(recruitStageArt)UiTexture(new Rect(0,0,1200,800),recruitStageArt,ScaleMode.ScaleAndCrop);
  if(age<1.8f){
   Vector2 center=new Vector2(600,390);
   for(int i=0;i<5;i++)RecruitRing(center,90+i*39,age*.35f,new Color(.35f,.69f,1,.18f+i*.12f));
   RecruitRing(center,215,-age*.45f,gold,6);
   for(int i=0;i<24;i++){
    float a=i*Mathf.PI*2/24+age*.4f,r=250+Mathf.Sin(age*2+i)*28;
    var p=center+new Vector2(Mathf.Cos(a),Mathf.Sin(a))*r;
    Stroke(p-new Vector2(4,0),p+new Vector2(4,0),2,gold);
    Stroke(p-new Vector2(0,4),p+new Vector2(0,4),2,Color.white);
   }
   Type(new Rect(430,325,340,100),"记忆共鸣",42,Color.white);
   Type(new Rect(300,685,600,40),"将每一次回想，汇成旅团的力量",22,new Color(.7f,.84f,1));
   if(Tile(new Rect(964,35,190,45),"跳过演出"))recruitRevealStart=Now-10;
   return;
  }
  Sheet(new Rect(46,32,1108,728),paper);
  Fill(new Rect(54,40,1092,61),sky);
  Type(new Rect(65,43,1070,55),"记忆召唤 · 获得奖励",30,Color.white);
  int five=results.Count(x=>(string)x["kind"]=="five");
  int shards=results.Where(x=>(string)x["kind"]=="shard").Sum(x=>(int?)x["amount"]??0);
  Type(new Rect(85,110,1030,38),five>0?heroNames[recruitHero]+" · 五星记忆已结算，角色至少达到 ★5":"研习的积累，化作下一次成长",22,navy);
  int visible=reduced?10:Mathf.Clamp(Mathf.FloorToInt((age-1.8f)/.14f)+1,0,10);
  for(int i=0;i<results.Count&&i<10;i++){
   var r=new Rect(results.Count==1?508:106+i%5*201,164+i/5*207,184,190);
   bool rare=(string)results[i]["kind"]=="five";
   Color rim=rare?gold:new Color(.50f,.72f,.90f);
   Sheet(r,i<visible?rim:new Color(.55f,.63f,.73f));
   Fill(new Rect(r.x+5,r.y+5,r.width-10,r.height-10),new Color(.97f,.98f,1));
   if(i>=visible){Type(r,"◆",42,sky);continue;}
   if(rare){FaceBox(new Rect(r.x+39,r.y+13,106,107),recruitHero);}
   else if(recruitGemArt)UiTexture(new Rect(r.x+40,r.y+18,104,104),recruitGemArt,ScaleMode.ScaleToFit);
   else{
    Vector2 c=new Vector2(r.center.x,r.y+68);
    Stroke(c+new Vector2(0,-34),c+new Vector2(29,0),8,rim);
    Stroke(c+new Vector2(29,0),c+new Vector2(0,34),8,rim);
    Stroke(c+new Vector2(0,34),c+new Vector2(-29,0),8,rim);
    Stroke(c+new Vector2(-29,0),c+new Vector2(0,-34),8,rim);
    Stroke(c+new Vector2(0,-24),c+new Vector2(0,24),3,sky);
   }
   Fill(new Rect(r.x+7,r.y+124,r.width-14,28),rare?new Color(.98f,.91f,.69f):new Color(.86f,.93f,1));
   Type(new Rect(r.x+8,r.y+124,r.width-16,28),(string)results[i]["name"]??"记忆奖励",17,navy);
   Type(new Rect(r.x+8,r.y+154,r.width-16,29),"× "+((int?)results[i]["amount"]??0),22,rare?new Color(.65f,.40f,.08f):sky);
  }
  Type(new Rect(85,589,1030,32),"本次获得   角色记忆碎片 +"+shards+"    ·    五星记忆 ×"+five,21,navy);
  var state=equipmentActivities?["recruit"];
  bool single=results.Count==1;
  Type(new Rect(85,626,1030,27),single?"冒险扭蛋机会剩余 "+((int?)state?["tickets"]??0)+" 次":"当前碎片 "+((int?)state?["shards"]??equipmentMemoryShards)+"    ·    今日剩余 "+((int?)state?["remaining"]??0)+" 次",18,sky);
  if(visible<results.Count){if(Tile(new Rect(449,679,302,51),"显示全部奖励",true))recruitRevealStart=Now-10;}
  else{
   if(Tile(new Rect(88,679,320,51),"确认 · 返回招募"))recruitPresentationOpen=false;
   if(shards>0&&equipmentCharacters!=null){
    int best=-1,bestGap=int.MaxValue;
    for(int i=0;i<equipmentCharacters.Length;i++){
     var growth=equipmentGrowth?[equipmentCharacters[i].character_id] as JObject;
     if(growth==null||((int?)growth["star"]??0)>=((int?)growth["star_max"]??6))continue;
     int gap=Mathf.Max(0,((int?)growth["blossom_cost"]??0)-equipmentMemoryShards);
     if(gap<bestGap){best=i;bestGap=gap;}
    }
    if(best>=0&&Tile(new Rect(440,679,320,51),bestGap==0?"查看可开花角色":"查看开花 · 还差 "+bestGap+" 碎片")){
     recruitPresentationOpen=false;equipmentCharacter=best;SetEquipmentSection(2);
    }
   }
   int cost=(int?)state?["cost"]??30;
   bool canRepeat=!equipmentBattlePinned&&((bool?)state?["enabled"]??false)&&(single?((int?)state?["tickets"]??0)>0:((int?)state?["remaining"]??0)>0&&((int?)state?["shards"]??0)>=cost);
   int holdings=(int?)state?["shards"]??0;
   if(Tile(new Rect(792,679,320,51),single?"再次单抽 · 1 次机会":holdings<cost?"还差 "+(cost-holdings)+" 碎片":"再次召唤 · "+cost+" 碎片",true,canRepeat)){
    recruitPresentationOpen=false;
    string resultCharacter=(string)equipmentRecruitResult?["character_id"];
    int target=Array.FindIndex(equipmentCharacters,x=>x.character_id==resultCharacter);
    if(target>=0)equipmentCharacter=target;
    AskEquipment(single?"消耗 1 次冒险扭蛋机会进行单抽。":"消耗角色记忆碎片 "+cost+" 个，再进行一次十连招募。",single?"singlePull":"tenPull");
   }
  }
 }
 void DrawRecruitLobby(){
  LoadRecruitArt();
  if(recruitStageArt)UiTexture(new Rect(0,0,1200,800),recruitStageArt,ScaleMode.ScaleAndCrop);
  Fill(new Rect(0,0,1200,800),new Color(.025f,.055f,.14f,.24f));
  Type(new Rect(46,20,700,65),"旅团活动 · 记忆召唤",32,Color.white,TextAnchor.MiddleLeft);
  bool outer=GUI.enabled;GUI.enabled=outer&&!busy&&equipmentConfirm==null;
  if(Tile(new Rect(963,29,190,46),"返回"))equipmentOpen=false;
  var character=equipmentCharacters[equipmentCharacter];int hero=IdentityIndex(character.character_id);
  Sheet(new Rect(46,100,520,442),paper);
  DrawCultureCard(new Rect(54,108,504,365),hero);
  Fill(new Rect(54,419,504,54),new Color(.025f,.065f,.15f,.82f));
  Type(new Rect(68,425,476,43),heroNames[hero]+" · 本次成长对象",24,Color.white);
  float step=496f/Mathf.Max(1,equipmentCharacters.Length);
  for(int i=0;i<equipmentCharacters.Length;i++){
   int h=IdentityIndex(equipmentCharacters[i].character_id);
   var selector=new Rect(58+i*step,483,step-5,41);
   if(Tile(selector,"",i==equipmentCharacter))equipmentCharacter=i;
   Type(selector,heroNames[h],14,i==equipmentCharacter?Color.white:navy);
  }
  Sheet(new Rect(592,100,562,442),paper);
  Type(new Rect(614,116,518,47),"让回想成为成长的力量",27,navy);
  var rc=equipmentActivities?["recruit"];
  int cost=(int?)rc?["cost"]??30,shards=(int?)rc?["shards"]??0,remaining=(int?)rc?["remaining"]??0;
  int tickets=(int?)rc?["tickets"]??0;
  Type(new Rect(622,179,502,35),"冒险扭蛋机会  "+tickets,24,sky);
  Type(new Rect(622,225,502,32),"每次冒险胜利获得 1 次 · 单抽消耗 1 次",19,navy);
  Type(new Rect(622,265,502,30),"★5 单次 "+Mathf.RoundToInt((float?)rc?["single_rate"]*100??0)+"% · 固定出率",18,sky);
  Type(new Rect(622,310,502,48),"五星记忆：所选角色至少达到 ★5\n其他奖励：角色记忆碎片",18,navy);
  bool can=!equipmentBattlePinned&&((bool?)rc?["enabled"]??false)&&tickets>0;
  if(Tile(new Rect(680,373,385,54),"冒险单抽 · 1 次机会",true,can))AskEquipment("为「"+heroNames[hero]+"」进行一次召唤。\n消耗 1 次冒险扭蛋机会；不消耗体力或记忆碎片。","singlePull");
  if(Tile(new Rect(680,433,385,40),"碎片十连 · "+cost+" 碎片",false,!equipmentBattlePinned&&remaining>0&&shards>=cost))AskEquipment("消耗 "+cost+" 记忆碎片进行十连召唤。","tenPull");
  Type(new Rect(616,481,300,32),equipmentBattlePinned?"请先结束当前战斗":tickets>0?"确认后才会消耗机会":"通关冒险可获得抽卡机会",16,sky);
  if(equipmentRecruitResult?["results"] is JArray&&Tile(new Rect(924,481,205,32),"上次结果")){OpenRecruitPresentation();recruitRevealStart=Now-10;}
  Type(new Rect(48,551,1100,39),"每日研习任务   ·   日本时间 12:00 重置",23,Color.white,TextAnchor.MiddleLeft);
  var missions=equipmentActivities?["missions"]?["missions"] as JArray;
  if(missions!=null)for(int i=0;i<missions.Count&&i<3;i++){
   var m=missions[i];var r=new Rect(46+i*376,598,356,119);Sheet(r,paper);
   bool done=(bool?)m["done"]??false,claimed=(bool?)m["claimed"]??false;
   Type(new Rect(r.x+14,r.y+7,r.width-28,34),(string)m["name"],19,navy,TextAnchor.MiddleLeft);
   Type(new Rect(r.x+14,r.y+42,r.width-28,25),"碎片 +5 · 原石 +5 · 晶石 +10",15,sky,TextAnchor.MiddleLeft);
   if(Tile(new Rect(r.x+140,r.y+76,198,32),claimed?"已领取":done?"领取奖励":"进行中",done&&!claimed,done&&!claimed))AskEquipment("领取每日任务「"+(string)m["name"]+"」\n奖励：记忆碎片 +5 / 属性原石 +5 / 强化晶石 +10","claimMission",(string)m["id"]);
  }
  if(!string.IsNullOrEmpty(notice))Type(new Rect(48,729,1100,40),notice,18,Color.white);
  if(pendingEquipmentCommand!=null&&Tile(new Rect(740,736,390,42),"重试刚才的操作",true,!busy))StartCoroutine(SendEquipmentCommand());
  GUI.enabled=outer;
 }
}
