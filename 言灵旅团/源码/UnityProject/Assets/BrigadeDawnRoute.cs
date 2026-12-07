using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 bool dawnGuideOpen,dawnMenuOpen;
 // GUI.matrix rotation inside a scroll view clips route edges against the wrong origin.
 // Draw in scroll-local coordinates so lines remain attached while panning.
 void DawnRouteStroke(Vector2 a,Vector2 b,float width,Color color){
  int steps=Mathf.CeilToInt(Mathf.Abs(b.x-a.x)/3f);for(int i=0;i<steps;i++){var p=Vector2.Lerp(a,b,(float)i/steps);var q=Vector2.Lerp(a,b,(float)(i+1)/steps);Fill(new Rect(p.x,Mathf.Min(p.y,q.y)-width/2,Mathf.Max(1,q.x-p.x+1),Mathf.Abs(q.y-p.y)+width),color);}
 }
 bool DawnRouteScreen=>MazeRun!=null&&(mazePage=="route_preview"||(mazePage==""&&(MazePhase=="map"||MazePhase=="event"||MazePhase=="sign")));
 void DawnRouteHeader(){
  using(var studioGroup=UiGroup(new Rect(0,0,1200,140),"黎明界路线顶栏")){
   if(studioGroup!=null&&!studioGroup.visible)return;
  bool map=mazePage=="route_preview"||MazePhase=="map";
  if(map){
   if(Tile(new Rect(15,18,86,55),"返回"))MazeBack();
   if(mazePage!="route_preview")DawnCardBudgetButton(new Rect(123,20,223,48));
   DawnSoftPanel(new Rect(405,18,290,60),new Color(1,1,1,.85f),30);
   Type(new Rect(414,19,75,56),"区域\n"+((int)MazeRun["area"]+1)+" / 3",19,navy);
   for(int i=0;i<3;i++){float x=510+i*70;if(i<2)Stroke(new Vector2(x,47),new Vector2(x+70,47),5,i<(int)MazeRun["area"]?rose:new Color(.65f,.67f,.74f));Type(new Rect(x-22,25,44,44),i==2?"首领":i<(int)MazeRun["area"]?"✓":"●",i==2?17:26,i<=(int)MazeRun["area"]?rose:navy);}
  }
  if(mazePage!="route_preview"){DawnSoftPanel(new Rect(745,20,300,48),new Color(1,1,1,.9f),24);Type(new Rect(753,22,284,43),"宝箱 "+MazeRun["chests"]+"　金币 "+MazeRun["money"],20,navy);}
  if(Tile(new Rect(1075,16,110,57),"菜单"))dawnMenuOpen=true;
  if(!map&&Tile(new Rect(615,18,110,50),"地图"))mazePage="route_preview";
  }
 }
 void DrawDawnMenu(){DrawAuthoredTemplate("dawn.menu",new JObject());}
 void DrawDawnGuide(){
  var guide=MazeRun?["guide"];
  bool has=guide!=null&&guide.Type==JTokenType.Object;
  string description=has?guide["title"]+"\n\n"+guide["body"]:
   "沿亮起的路线前进；选择后同列其他分支关闭。\n节点标明可获得的奖励，战斗跳过不发放战斗奖励。\n拖动地图或滚动鼠标滚轮查看路线；菜单内「当前位置」重新定位。";
  DrawAuthoredTemplate("dawn.guide",new JObject{["guide"]=description,["hasSteps"]=has});
 }
 Texture2D dawnItems,dawnRouteField,dawnNodeProps;
 void DawnRouteBackground(){DrawAuthoredTemplate("dawn.route-background",new JObject());}
 void PaintDawnRouteBackground(){
  if(!dawnRouteField)dawnRouteField=ContentTexture("Dawn/route-depth-v3");
  if(dawnRouteField)UiTexture(new Rect(0,0,1200,800),dawnRouteField,ScaleMode.ScaleAndCrop);else DawnScene(new Rect(0,0,1200,800),0);
 }

 readonly string[] dawnItemKeys={"princess_force","princess_enchant","engage","noble","fist","gauntlet","axe","ring","staff","green_staff","robe","war_banner","war_crown","camp_lantern","study_hourglass","citadel","red_blade","fortress_oath","iron_banner","sign"};
 void DawnItem(Rect r,string key){
  if(!dawnItems)dawnItems=ContentTexture("Dawn/relic-atlas");
  if(key=="poison_blade")key="red_blade";else if(key=="curse_staff")key="staff";else if(key=="venom_crown")key="war_crown";
  int i=Array.IndexOf(dawnItemKeys,key);if(i<0)i=19;
  if(dawnItems)UiTextureUV(r,dawnItems,new Rect((i%5)/5f+.012f,1-(i/5+1)/4f+.009f,.176f,.232f));
 }
 void DawnRelicTile(Rect r,string key,bool selected=false){
  using(var studioGroup=UiGroup(r,key)){
   if(studioGroup!=null&&!studioGroup.visible)return;
  var relic=maze?["relic_catalog"]?[key];
  Sheet(r,selected?gold:new Color(.74f,.79f,.88f));
  Fill(new Rect(r.x+5,r.y+5,r.width-10,r.height-10),new Color(.17f,.23f,.47f));
  DawnItem(new Rect(r.x+7,r.y+7,r.width-14,r.height-14),key);
  if(relic!=null){Type(new Rect(r.x+7,r.y+4,r.width-14,22),new string('★',(int)relic["stars"]),16,gold,TextAnchor.UpperLeft);
   string series=(string)relic["series"];Color c=series=="guard"?mint:series=="acceleration"?sky:series=="critical"?rose:gold;
   Fill(new Rect(r.x+4,r.yMax-25,32,22),c);Type(new Rect(r.x+4,r.yMax-25,32,22),"+"+relic["points"],15,navy);
  }
  }
 }
 void DawnNodeArt(Vector2 p,string kind,bool current,bool available=false,int monsterArt=-1){
  EnsureVisualArt();
  DawnPlatform(p,current||available);
  // Route pieces are location markers, not combatants. Keep a planted pose instead
  // of replaying the short battle idle clip at 18 fps on every map node.
  if(current){var id=MazeRun["members"].Values<string>().FirstOrDefault();if(id!=null&&animatedRigs.TryGetValue(Skins[IdentityIndex(id)].rig,out var hero))DrawRigFrame(hero,"idle",0,new Vector2(p.x,p.y+11),120,true);}
  else if(kind=="normal"||kind=="extreme"||kind=="hell"||kind=="boss"){
   if(monsterArt>=0)DrawDawnMonster(monsterArt,new Vector2(p.x,p.y+10),110);
   else if(animatedRigs.TryGetValue(kind=="boss"?"mob200300":"mob200100",out var rig))DrawRigFrame(rig,"idle",0,new Vector2(p.x,p.y+10),110,false);
  }else {
   if(!dawnNodeProps)dawnNodeProps=ContentTexture("Dawn/node-props-v3");
   int cell=kind=="sign"?1:kind=="shop"?2:kind=="relic"?3:0;
   if(dawnNodeProps)UiTextureUV(new Rect(p.x-72,p.y-145,144,160),dawnNodeProps,new Rect(cell*.25f,0,.25f,1));
  }
 }
 void DrawDawnNodeConfirm(){
  DrawTemplateDawnNode();
 }
 void DrawDawnRunShop(){
  DrawTemplateDawnShop();
 }
 void DrawDawnBuy(){
  DrawTemplateDawnBuy();
 }
 void DrawDawnEvent(){
  if((string)MazeRun["event_variant"]=="studio"&&MazePhase=="event"){
   var authored=MazeNode["managed"];
   var artwork=ManagedTexture((string)authored["art"]);
   if(artwork)UiTexture(new Rect(0,84,1200,625),artwork,ScaleMode.ScaleAndCrop);
   else DawnScene(new Rect(0,84,1200,625),2);
   DawnSoftPanel(new Rect(134,120,932,554),new Color(.95f,.97f,1,.97f),16);
   Type(new Rect(160,140,880,58),(string)authored["name"],35,navy);
   Type(new Rect(162,216,877,129),(string)authored["text"]??"",23,navy);
   int idx=0;
   foreach(var row in MazeRun["event_options"]){
    int cost=(int)row["cost"],reward=(int)row["reward"];
    if(Tile(new Rect(228,360+idx*77,740,63),(string)row["label"]+" · 支付 "+cost+" / 获得 "+reward+" 金币",
      false,(int)MazeRun["money"]>=cost))MazeConfirm((string)row["label"]+"\\n"+(string)row["note"],"event",idx.ToString());
    idx++;
   }
   return;
  }
  bool sign=MazePhase=="sign",tablet=!sign&&(string)MazeRun["event_variant"]=="tablet",arena=!sign&&(string)MazeRun["event_variant"]=="arena",roles=!sign&&!tablet&&!arena&&(string)MazeRun["event_rule"]=="role-recruit-v2";
  string title=sign?"连接印记":tablet?"神秘石板":arena?"竞技场":"公会管理协会";
  DawnScene(new Rect(0,115,1200,570),tablet?2:arena?3:1);
  Fill(new Rect(0,110,1200,6),Color.white);Fill(new Rect(0,685,1200,6),Color.white);
  Type(new Rect(65,14,500,65),title,36,new Color(.34f,.18f,.65f));
  DawnSoftPanel(new Rect(220,146,760,65),new Color(1,1,1,.88f),30);Type(new Rect(235,153,730,50),tablet?"触碰神秘石板，选择你期望的回应":arena?"接受哪一种竞技场委托？":sign?"补充伙伴，还是带上旅途资金？":"公会管理协会：你需要什么样的伙伴？",25,navy);
  int count=sign||tablet?3:2;float w=count==3?310:310,start=(1200-count*(w+28)+28)/2;
  for(int i=0;i<count;i++){
   var r=new Rect(start+i*(w+28),235,w,468);DawnOptionPanel(r);
   string label,detail;int cost=0;
   if(tablet){var o=MazeRun["event_options"][i];label=(string)o["label"];detail=(string)o["odds"]+"\n"+(string)o["note"];cost=(int)o["cost"];if(i==0)DawnReward(new Rect(r.center.x-60,r.y+110,120,120),"随机金币","coins");else DawnItem(new Rect(r.center.x-80,r.y+103,160,160),i==1?"war_crown":"sign");}
   else if(roles){label=i==0?"需要前卫守护！":"需要治疗支援！";var ids=MazeRun["event_candidates"][i.ToString()].Values<string>().ToArray();detail=(ids.Length==0?"该定位的伙伴均已加入":string.Join(" · ",ids.Select(MazeName)))+"\n加入 "+ids.Length+" 人　金币 +"+(200+(2-ids.Length)*100);for(int n=0;n<ids.Length;n++)DawnActor(IdentityIndex(ids[n]),new Vector2(r.center.x+(n-(ids.Length-1)/2f)*108,r.y+266),194);if(ids.Length==0)Type(new Rect(r.x+20,r.y+95,r.width-40,125),"名册已齐\n转为金币补偿",28,navy);}
   else if(arena){label=i==0?"普通挑战":"高难挑战";detail="约定报酬　金币 +"+(i==0?300:450);if(animatedRigs.TryGetValue(i==0?"mob200100":"mob200300",out var rig))DrawRigFrame(rig,"idle",(Now*18)%rig.lookup["idle"].count,new Vector2(r.center.x,r.y+221),145,false);}
   else{label=sign?(i==0?"招募三名伙伴":i==1?"伙伴与金币":"金币补给"):(i==0?"伙伴援助":"商旅资金");int n=sign?(i==0?3:i==1?1:0):i==0?2:0;int available=MazeRoster.Length-MazeRun["members"].Count();detail="招募 "+Math.Min(n,available)+" 人\n金币 +"+((sign?(i==0?0:i==1?500:900):i==0?200:800)+Math.Max(0,n-available)*100);if(n>0)DawnItem(new Rect(r.center.x-80,r.y+103,160,160),"sign");else DawnReward(new Rect(r.center.x-60,r.y+110,120,120),"金币补给","coins");}
   DawnSoftPanel(new Rect(r.x+9,r.y+12,r.width-18,66),new Color(1,1,1,.95f),30);Type(new Rect(r.x+15,r.y+14,r.width-30,60),label,24,navy);
   Type(new Rect(r.x+15,r.y+273,r.width-30,113),detail,18,navy);
   if(Tile(new Rect(r.x+42,r.y+393,r.width-84,59),cost>0?"金币 "+cost+" · 选择":"选择",true)){
    int money=(int)MazeRun["money"];
    string preview=cost==0?"\n无需支付金币":money>=cost?"\n支付 "+cost+" 金币 · "+money+" → "+(money-cost):"\n需要 "+cost+" 金币，当前 "+money;
    if(tablet&&cost>0&&money>=cost){
     int before=(int?)MazeRun["build_bonuses"]?["money_normal_bp"]??0;
     int after=(int?)MazeRun["event_options"][i]["money_normal_after"]??0;
     if(before!=after)preview+="\n金币带来的普攻增伤 "+(before/100f).ToString("0.##")+"% → "+(after/100f).ToString("0.##")+"%";
     var possible=MazeRun["event_options"][i]["relic_candidates"];
     if(possible!=null)preview+="\n候选如 "+string.Join("、",possible.Values<string>().Take(3));
    }
    MazeConfirm(label+"\n\n"+detail+preview,sign?"sign":"event",i.ToString());
   }
  }
  Type(new Rect(200,730,800,38),"选择后确认才会生效 · 查看地图不会结束本事件",19,Color.white);
 }
 void DrawDawnEventConfirm(){
  var options=MazeRun?["event_options"] as JArray;
  int cost=0;
  if(mazeConfirmAction=="event"&&int.TryParse(mazeConfirmChoice,out int pick)&&options!=null&&pick>=0&&pick<options.Count)
   cost=(int?)options[pick]["cost"]??0;
  bool afford=((int?)MazeRun?["money"]??0)>=cost;
  DrawAuthoredTemplate("dawn.event-confirm",new JObject{
   ["summary"]=mazeModal,["affordable"]=afford,["confirmLabel"]=afford?"确认选择":"金币不足",
   ["notice"]=afford?"确认后执行该选项，其他选项将关闭":"金币不足，可返回选择免费选项"
  });
 }

}

