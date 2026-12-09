using System;
using System.Linq;
using UnityEngine;

public partial class Brigade {
 int dawnEnemyInfo=-1,dawnEnemyPage;
 Texture2D dawnScenes,dawnPlatform,dawnFade;
 void DawnScene(Rect r,int index){
  if(!dawnScenes)dawnScenes=ContentTexture("Dawn/dawn-scenes-v2");
  if(dawnScenes)UiTextureUV(r,dawnScenes,new Rect(index%2*.5f,index<2?.5f:0,.5f,.5f));
 }
 void DawnSoftPanel(Rect r,Color c,float radius=18){
  UiTexture(r,Texture2D.whiteTexture,ScaleMode.StretchToFill,true,0,c,0,radius);
 }
 void DawnOptionPanel(Rect r){
  DawnSoftPanel(r,new Color(.64f,.76f,1,.83f),18);
  DawnSoftPanel(new Rect(r.x+4,r.y+4,r.width-8,r.height-8),new Color(.24f,.35f,.63f,.32f),15);
  DawnFade(new Rect(r.x+5,r.y+r.height*.46f,r.width-10,r.height*.54f-5));
 }
 void DawnFade(Rect r){
  if(!dawnFade){dawnFade=new Texture2D(1,128,TextureFormat.RGBA32,false);dawnFade.wrapMode=TextureWrapMode.Clamp;for(int i=0;i<128;i++)dawnFade.SetPixel(0,i,new Color(1,1,1,Mathf.Lerp(.98f,.1f,i/127f)));dawnFade.Apply();}
  UiTexture(r,dawnFade);
 }
 void DawnPlatform(Vector2 p,bool active){
  if(!dawnPlatform)dawnPlatform=ContentTexture("Dawn/route-platform-v2");
  var c=GUI.color;if(active)GUI.color=c*new Color(.75f,1.25f,1.4f,1);
  if(dawnPlatform)UiTexture(new Rect(p.x-105,p.y-28,210,112),dawnPlatform);
  GUI.color=c;
 }
 void DawnReward(Rect r,string title,string kind,int amount=0){
  DawnSoftPanel(r,new Color(.90f,.94f,1,.96f),10);
  var art=new Rect(r.x+12,r.y+8,r.width-24,r.height-36);
  if(kind=="coins"){
   DawnSoftPanel(new Rect(art.center.x-25,art.y+6,50,50),gold,25);
   DawnSoftPanel(new Rect(art.center.x-19,art.y+12,38,38),new Color(.95f,.66f,.18f),19);
   Type(new Rect(art.center.x-25,art.y+5,50,50),"G",29,paper);
  }else if(kind=="chest"){
   DawnSoftPanel(new Rect(art.x+3,art.y+12,art.width-6,38),new Color(.2f,.31f,.54f),7);
   Fill(new Rect(art.x+3,art.y+12,art.width-6,5),gold);Fill(new Rect(art.center.x-5,art.y+12,10,38),gold);
   Type(new Rect(art.x+20,art.y+33,art.width-10,25),"×"+amount,20,Color.white);
  }else DawnItem(art,kind=="recruit"?"sign":"study_hourglass");
  Type(new Rect(r.x+3,r.yMax-29,r.width-6,26),title,17,navy);
 }
 void DrawDawnEnemyInfo(){
  var preview=MazeRun?["enemy_preview"];var entries=preview?["enemies"];
  if(entries==null||dawnEnemyInfo>=entries.Count()){dawnEnemyInfo=-1;return;}
  var e=entries[dawnEnemyInfo];bool boss=(int)e["enrage_turn"]>0;
  Fill(new Rect(0,0,1200,800),new Color(0,0,0,.68f));DawnWindow(new Rect(215,95,770,610),"敌人详情");
  DawnScene(new Rect(243,170,225,240),3);
  if(e["art"]!=null)DrawDawnMonster((int)e["art"],new Vector2(355,384),175);
  else if(animatedRigs.TryGetValue(boss?"mob200300":"mob200100",out var rig))DrawRigFrame(rig,"idle",0,new Vector2(355,384),175,false);
  Type(new Rect(491,177,455,55),(string)e["name"],28,navy,TextAnchor.MiddleLeft);
  Type(new Rect(493,239,440,42),"难度 "+preview["difficulty"],22,sky,TextAnchor.MiddleLeft);
  Type(new Rect(493,289,440,43),"生命 "+e["hp"]+" / "+e["max_hp"],23,navy,TextAnchor.MiddleLeft);
  Fill(new Rect(494,346,430,14),new Color(.75f,.78f,.83f));Fill(new Rect(494,346,430*(float)e["hp"]/(float)e["max_hp"],14),mint);
  Type(new Rect(493,375,440,40),e["attack"]!=null?(boss?"初阶段普攻 ":"基础攻击 ")+e["attack"]+"　护甲减伤 "+e["armour_percent"]+"%":boss?"初阶段护甲减伤 "+e["armour_percent"]+"%":"依次行动 · 单体攻击",21,navy,TextAnchor.MiddleLeft);
  var entriesText=e["traits"].Select(t=>t["tag"]+"　"+t["note"]).ToList();
  if(entries.Count()>1){
   string targeting=dawnEnemyInfo==0?"普通行动先攻击这个敌人。":
    dawnEnemyInfo==entries.Count()-1?"前排存活时普通行动够不到它。凯露的 UB 可直接命中存活的最后排。":"普通行动按前排顺序击破。凯露的 UB 只会直击存活的最后排。";
   entriesText.Insert(0,"选敌　"+targeting);
  }
  if(boss){
   entriesText.Insert(0,"护甲与狂暴　"+e["guide"]);
   if(!string.IsNullOrEmpty((string)e["counterplay"]))entriesText.Insert(0,"应对　"+e["counterplay"]);
  }
  int pages=Mathf.Max(1,(entriesText.Count+1)/2);
  dawnEnemyPage=Mathf.Clamp(dawnEnemyPage,0,pages-1);
  foreach(var row in entriesText.Skip(dawnEnemyPage*2).Take(2).Select((line,i)=>new {line,i}))
   Type(new Rect(250,425+row.i*68,696,66),row.line,18,navy,TextAnchor.MiddleLeft);
  Type(new Rect(247,587,700,32),(bool?)preview["fixed_stats"]==true?"固定关卡属性 · 调整队伍不会改变敌人强度":(bool)preview["provisional"]?"当前为名册前五人估算；编队后更新敌方生命。":"以保存队伍计算；调整编队后更新敌方生命。",17,sky);
  if(pages>1){
   if(Tile(new Rect(252,630,160,55),"上一页",false,dawnEnemyPage>0))dawnEnemyPage--;
   if(Tile(new Rect(789,630,160,55),"下一页",false,dawnEnemyPage+1<pages))dawnEnemyPage++;
  }
  if(Tile(new Rect(450,630,300,55),pages>1?"关闭　"+(dawnEnemyPage+1)+"/"+pages:"关闭"))dawnEnemyInfo=-1;
 }
 void DawnEncounterStage(){
  string kind=(string)MazeRun["event_battle"]??(string)MazeNode["kind"];
  bool boss=kind=="boss",group=kind=="normal"&&(string)MazeRun["combat_version"]=="labyrinth-group-v1";
  bool input=GUI.enabled;GUI.enabled=false;DawnRouteBackground();DawnRoute(false);GUI.enabled=input;
  Fill(new Rect(0,0,1200,800),new Color(.03f,.04f,.13f,.64f));
  DawnSoftPanel(new Rect(35,37,1130,720),gold,22);DrawDawnCombatField(new Rect(40,42,1120,710),kind);
  DawnSoftPanel(new Rect(53,54,1094,65),new Color(.06f,.1f,.23f,.65f),14);
  Type(new Rect(75,58,537,54),"战斗地点　"+MazeKind(kind),31,Color.white,TextAnchor.MiddleLeft);
  DawnCardBudgetButton(new Rect(680,62,235,46));
  var preview=MazeRun["enemy_preview"];
  if(Tile(new Rect(946,62,183,46),"敌方情报"))mazeInfo=preview!=null?string.Join("\n\n",preview["enemies"].Select(e=>e["name"]+"　生命 "+e["max_hp"]+(e["attack"]!=null?"　基础攻击 "+e["attack"]:"")+"\n"+string.Join("；",e["traits"].Select(t=>(string)t["note"])))):MazeNodeReward(kind);
  int count=preview?["enemies"]?.Count()??(group?3:1);
  for(int i=0;i<count;i++){
   float x=count==1?600:260+i*340,y=490+(i%2==0?20:-10);
   var entry=preview?["enemies"]?[i];
   if(entry?["art"]!=null)DrawDawnMonster((int)entry["art"],new Vector2(x,y),boss?265:205);
   else if(animatedRigs.TryGetValue(boss?"mob200300":"mob200100",out var enemy))DrawRigFrame(enemy,"idle",(Now*18+i*7)%enemy.lookup["idle"].count,new Vector2(x,y),boss?265:205,false);
  }
  if(preview!=null){
   var enemies=preview["enemies"].ToArray();
   for(int i=0;i<enemies.Length;i++){
    var e=enemies[i];float x=count==1?600:260+i*340;
    DawnSoftPanel(new Rect(x-140,468,280,66),new Color(.05f,.08f,.2f,.9f),12);
    Type(new Rect(x-132,470,205,30),(string)e["name"],19,Color.white);
    Type(new Rect(x-132,500,205,27),"HP "+e["hp"]+" / "+e["max_hp"],17,Color.white);
    if(Tile(new Rect(x+78,479,52,43),"ⓘ")){dawnEnemyInfo=i;dawnEnemyPage=0;}
   }
   string counter=boss&&enemies.Length>0?(string)enemies[0]["counterplay"]:null;
   if(!string.IsNullOrEmpty(counter))DawnSoftPanel(new Rect(61,123,710,82),new Color(.065f,.085f,.16f,.94f),12);
   Type(new Rect(80,126,1000,37),"难度 "+preview["difficulty"]+" · "+((bool?)preview["fixed_stats"]==true?"固定属性 · 可打开逐敌详情":(bool)preview["provisional"]?"名册前五人预估 · 编队后更新":"当前保存队伍预览"),20,Color.white,TextAnchor.MiddleLeft);
   if(count>1){
    DawnSoftPanel(new Rect(61,166,740,38),new Color(.065f,.085f,.16f,.94f),10);
    Type(new Rect(80,166,708,38),"普攻先打前排。凯露 UB 直击最后排；未带凯露时，先击破前排再推进。",17,Color.white,TextAnchor.MiddleLeft);
   }
   else if(!string.IsNullOrEmpty(counter))
    Type(new Rect(80,163,681,33),counter,18,new Color(1,.92f,.67f),TextAnchor.MiddleLeft);
  }
  DawnFade(new Rect(41,525,1118,224));
  Type(new Rect(67,562,90,54),"胜利\n奖励",22,navy);
  var rewards=MazeRun["victory_rewards"];
  DawnReward(new Rect(167,558,97,101),"金币 "+(rewards?["coins"]?.ToString()??"待读取"),"coins");
  DawnReward(new Rect(278,558,97,101),"宝箱","chest",(int?)rewards?["chests"]??0);
  if((bool?)rewards?["recruit"]==true)DawnReward(new Rect(389,558,97,101),"招募机会","recruit");
  if((bool?)rewards?["relic"]==true)DawnReward(new Rect(500,558,97,101),"遗物选择","relic");
  string note=boss?"首领不可跳过 · 最多三队接力":MazeRun["event_money"]!=null?"跳过保留事件约定报酬；不发战斗奖励":"跳过不获得战斗奖励";
  Type(new Rect(70,678,510,46),note,18,navy,TextAnchor.MiddleLeft);
  if(Tile(new Rect(623,621,115,65),"地图"))mazePage="route_preview";
  if(Tile(new Rect(755,621,165,65),"跳过",false,!boss))MazeConfirm("跳过本次战斗，不获得积分、金币和宝箱。"+(MazeRun["event_money"]!=null?"\n事件约定报酬仍保留。":""),"pass");
  if(Tile(new Rect(938,621,190,65),"挑战",true))MazeRequest("formation");
 }
 void DrawDawnCombatField(Rect area,string kind){
  DawnScene(area,3);
  if(kind!="normal")Fill(area,kind=="extreme"?new Color(.38f,.10f,.18f,.27f):new Color(.18f,.07f,.36f,.30f));
 }
}
