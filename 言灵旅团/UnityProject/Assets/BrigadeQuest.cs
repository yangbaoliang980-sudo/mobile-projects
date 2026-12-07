using System;
using System.Linq;
using UnityEngine;

public partial class Brigade {
 int questPage;
 int mapRegion;
 bool mapFromOverview;
 Vector2 regionScroll;
 string RegionName(int region){return region>=0&&region<mapRegions.Length?mapRegions[region]:"区域 "+(region+1);}
 void OpenRegionMap(int region,bool fromOverview){mapRegion=region;mapFromOverview=fromOverview;questPage=1;stageDetails=false;}
 static readonly string[] mapRegions={"字隙边境","森境古道","旧都星灯","月影霜庭","天穹终章"};
 static readonly string[] routeStories={
  "中央广场的碎字在晨光里散去，商人终于能推开店门。旅团从石阶下找到一页磨损的记录，上面画着通往观测塔的箭头。把能辨认的字抄进手记后，队伍沿箭头继续出发。",
  "古道的树根把里程碑顶出了泥土。一旁的驿站只剩半扇门，门框内却挂着一盏亮着的灯。守路人给了旅团一张新地图，叮嘱大家沿着刻有同一词语的石牌前进。",
  "旧都的灯每隔一条街才亮一盏。旅团把找回的灯芯一一归位，墙上的指路文字终于连成句子。原来最后一笔藏在夜市的钟声里，只有全城的灯重新亮起才能听见。",
  "霜庭的屋檐冻住了昨天的雨。旅团跟随脚印走进温室，在枝叶间发现一叠被雪水浸透的信。大家念出还能认出的词，把它们留给仍守在庭院里的寄信人。",
  "升上天穹前，旅团最后一次摊开地图。每次复习记下的词汇都在路线上留下微光。队伍分头核对最后几段记录，准备在黎明前把完整的手记带回。"
 };
 const string TowerStory="箭头末端没有指向塔门，而是指向观测台的镜架。旅团把广场拾得的纸翻过来，让背面的缺笔贴住镜架上的刻痕。两处图案拼成一个完整的开字。\n\n封印松开，墙里掉出一枚指针。它经过失落的字牌就会轻响。旅团记下第一声钟响的方向，沿塔外的回廊继续寻找。";
 int routeStoryPage;
 int clearTeamIndex;
 bool stageDetails;
 int stageKeyboardChoice=-1;
 enum StagePanel { Main, Party, Guide, Cleared, Enemy, Drop }
 string progressFrom;
 StagePanel stagePanel;
 EquipmentDrop selectedStageDrop;
 Texture2D mapBack,mapTitle,mapTown,mapCitadel,mapNext,mapLock,mapClear,mapStep,mapAction,mapCancel,mapDiamond;
 GUIStyle stageActionStyle,stageCancelStyle;
 static readonly Vector2[] nodeFeet={new Vector2(325,377),new Vector2(208,550),new Vector2(504,542),new Vector2(730,400),new Vector2(986,522)};
 void LoadMapArt(){
  mapBack=MapArt("back");mapTitle=MapArt("title");mapTown=MapArt("town");mapCitadel=MapArt("citadel");
  mapNext=MapArt("next");mapLock=MapArt("lock");mapClear=MapArt("clear");mapStep=MapArt("step");
  mapAction=MapArt("action");mapCancel=MapArt("cancel");mapDiamond=MapArt("diamond");
  stageActionStyle=new GUIStyle{border=new RectOffset(14,14,14,14)};
  stageActionStyle.normal.background=mapAction;
  stageCancelStyle=new GUIStyle{border=new RectOffset(14,14,14,14)};
  stageCancelStyle.normal.background=mapCancel;
 }
 Texture2D MapArt(string name){return ContentTexture("MapNodes/"+name);}
 bool HasExpedition(){return session?.id!=null&&!session.closed&&session.settlement?.decision==null;}
 void ResumeExpedition(){
  if(busy||!HasExpedition())return;
  stageDetails=false;desk=camp=false;
  battleMenu=confirmLeaveBattle=false;dragging=picked=null;
  ClearFace();selected=session.selected;
  StartCoroutine(ResumeStudySession());
 }
 System.Collections.IEnumerator ResumeStudySession(){
  RestoreLocalUbRequests();
  if(selected?.flipped==true&&session.pending==null&&session.pending_action==null&&session.pending_end==null)
   yield return Perform("resumeCard",null,0);
  else yield return SendUbRequests();
 }
 string StageName(int index){if(stages!=null&&index>=0&&index<stages.Length&&!string.IsNullOrEmpty(stages[index].name))return stages[index].name;return index<places.Length?places[index]:"关卡 "+(index+1);}
 void OpenStageDetails(int index){chosenStage=index;stagePanel=StagePanel.Main;stageKeyboardChoice=-1;stageDetails=true;}
 void CloseQuestLayer(){
  if(stageDetails&&stagePanel!=StagePanel.Main){stagePanel=StagePanel.Main;return;}
  if(stageDetails){stageDetails=false;return;}
  if(ReturnToGrowthSource())return;
  if(questPage==1&&mapFromOverview){questPage=3;mapFromOverview=false;return;}
  if(questPage==4){questPage=1;return;}
  if(questPage!=0)questPage=0;else Visit("主页");
 }
 void DrawQuest(){
  if(equipmentOpen){DrawEquipmentInventory();return;}
  if(questPage!=0&&questPage!=2&&questPage!=3)UiTexture(new Rect(0,0,1200,718),chapter,ScaleMode.ScaleAndCrop);
  if(Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)&&!busy&&(questPage==1||questPage==4||questPage==5||Event.current.keyCode!=KeyCode.Escape)){
   CloseQuestLayer();Event.current.Use();return;
  }
  if(questPage==0){DrawQuestHub();return;}
  if(questPage==2){DrawAdventureStageList();return;}
  if(questPage==3){DrawRegionOverview();return;}
  if(questPage==4){DrawRouteStory();return;}
  if(questPage==5){DrawManagedAdventure();return;}
  DrawMapHeader();
  if(Tile(new Rect(223,635,190,48),"装备仓库"))OpenEquipmentInventory();
  if(Tile(new Rect(795,635,190,48),"独立到期复习",false,!busy))OpenReviewDesk();
  if(stages==null||stages.Length==0){Type(new Rect(300,300,600,60),busy?"正在读取地图…":"暂未读取到关卡",24,navy);return;}
  int pages=(Mathf.Min(stages.Length,25)+4)/5;
  mapRegion=Mathf.Clamp(mapRegion,0,pages-1);
  int first=mapRegion*5,count=Mathf.Min(Mathf.Min(stages.Length,25)-first,nodeFeet.Length);
  bool storyUnlocked=stages[first].valid_confirmed_clear;
  if(Tile(new Rect(46,151,243,64),storyUnlocked?"▤  旅团手记":"▤  首通本区首站后开放",false,storyUnlocked)){
   routeStoryPage=0;questPage=4;
  }
  chosenStage=Mathf.Clamp(chosenStage,0,stages.Length-1);
  if(Tile(new Rect(30,635,170,48),"‹ 上一区",false,mapRegion>0))mapRegion--;
  if(Tile(new Rect(1000,635,170,48),"下一区 ›",false,mapRegion<pages-1))mapRegion++;
  MapLabel(new Rect(460,639,280,40),(first+1)+" — "+(first+count)+" / "+stages.Length,20);
  for(int link=1;link<count;link++){
   Vector2 from=nodeFeet[link-1],direction=nodeFeet[link]-from;
   var previous=GUI.matrix;
   GUI.matrix=previous*Matrix4x4.TRS(from,Quaternion.Euler(0,0,Mathf.Atan2(direction.y,direction.x)*Mathf.Rad2Deg),Vector3.one);
   Fill(new Rect(0,-7,direction.magnitude,14),new Color(.38f,.29f,.17f));
   var nextStage=stages[first+link];
   if(nextStage.unlocked)
    Fill(new Rect(0,-4,direction.magnitude,8),nextStage.valid_confirmed_clear?new Color(.48f,.85f,.70f):new Color(1,.85f,.54f));
   else for(float dash=0;dash<direction.magnitude;dash+=17)
    Fill(new Rect(dash,-3,Mathf.Min(9,direction.magnitude-dash),6),new Color(.63f,.64f,.73f));
   GUI.matrix=previous;
  }
  int next=Array.FindIndex(stages,s=>s.unlocked&&!s.valid_confirmed_clear);
  for(int i=0;i<count;i++)DrawMapNode(first+i,first+i==next);
 }
 void DrawRouteStory(){
  DrawMapHeader();
  Sheet(new Rect(226,164,748,441),paper);
  bool towerUnlocked=mapRegion==0&&stages?.Length>1&&stages[1].valid_confirmed_clear;
  string narrative=towerUnlocked&&routeStoryPage==1?TowerStory:routeStories[mapRegion];
  Type(new Rect(255,191,690,54),"旅团手记 · "+(towerUnlocked&&routeStoryPage==1?"观测塔破封":RegionName(mapRegion)),29,navy);
  var story=new GUIStyle(label){alignment=TextAnchor.UpperLeft,wordWrap=true,font=UiFontFor(narrative),fontSize=22};
  story.normal.textColor=navy;
  GUI.Label(new Rect(286,268,628,225),narrative,story);
  if(towerUnlocked&&Tile(new Rect(284,518,276,54),routeStoryPage==0?"读后续 · 观测塔":"读前篇 · 中央广场"))routeStoryPage=1-routeStoryPage;
  if(Tile(new Rect(towerUnlocked?645:463,518,274,54),"返回路线",true))questPage=1;
 }
 void MapLabel(Rect rect,string labelText,int size,TextAnchor anchor=TextAnchor.MiddleCenter){
  var shadow=rect;shadow.position+=new Vector2(1,2);
  Type(shadow,labelText,size,new Color(.08f,.12f,.2f),anchor);
  Type(rect,labelText,size,Color.white,anchor);
 }
 void DrawMapHeader(){
  using(var studioGroup=UiGroup(new Rect(0,0,1200,92),"冒险地图顶栏")){
   if(studioGroup!=null&&!studioGroup.visible)return;
  var back=new Rect(5,12,69,64);
  UiTexture(back,mapBack);
  if(HubHit(back,EquipmentHuntActive?"返回装备槽":growthSourceCharacter>=0?"返回材料来源":mapFromOverview?"返回区域总览":"返回冒险入口"))CloseQuestLayer();
  UiTexture(new Rect(77,19,239,61),mapTitle);
  Sheet(new Rect(77,19,239,61),paper);Type(new Rect(77,19,239,61),"主线地图",26,navy);
  MapLabel(new Rect(75,78,350,43),(mapRegion+1)+". "+RegionName(mapRegion),23,TextAnchor.MiddleLeft);
  DrawQuestResources();
  if(Tile(new Rect(1000,95,175,50),"区域总览")){questPage=3;mapFromOverview=false;}
  var mode=new Rect(661,102,136,50);
  UiTexture(mode,rosterSelected);Type(mode,"NORMAL",20,Color.white);
  }
 }
 void DrawMapNode(int i,bool current){
  var stage=stages[i];var foot=nodeFeet[i%5];var marker=new Rect(foot.x-51,foot.y-82,102,89);
  var tint=GUI.color;
  if(!stage.unlocked)GUI.color=new Color(.59f,.60f,.65f);
  VisualMapNodeBase(new Rect(foot.x-54,foot.y-52,108,60));
  UiTexture(marker,BossField(stage.stage_id)?mapCitadel:mapTown,ScaleMode.ScaleToFit);
  GUI.color=tint;
  if(current){
   var member=Party().FirstOrDefault();
   if(member!=null){
    var key=Skins[HeroIndex(member)].rig;
    if(key!=null && animatedRigs.TryGetValue(key,out var rig)){
     var idle=rig.lookup["idle"];
     DrawRigFrame(rig,"idle",presentationMotion=="none"?0:(Now*10)%idle.count,foot,133,true);
    }
   }
   float bob=presentationMotion=="normal"?Mathf.Sin(Now*3)*3:0;
   UiTexture(new Rect(foot.x-39,foot.y-161+bob,78,55),mapNext,ScaleMode.ScaleToFit);
  }
  if(!stage.unlocked)UiTexture(new Rect(marker.x-4,marker.y-11,49,58),mapLock,ScaleMode.ScaleToFit);
  if(stage.valid_confirmed_clear)UiTexture(new Rect(foot.x-13,foot.y-7,26,27),mapClear,ScaleMode.ScaleToFit);
  var name=new Rect(foot.x-93,foot.y+12,186,32);
  Fill(name,new Color(.10f,.16f,.28f,.91f));
  Type(name,"1-"+(i+1)+"  "+StageName(i),20,Color.white);
  string status=(BossField(stage.stage_id)?"首领":"普通战")+" · "+(current?"下一站":!stage.unlocked?"锁定":stage.valid_confirmed_clear?"已通":"可挑战");
  var note=new Rect(foot.x-68,foot.y+43,136,24);
  Fill(note,current?new Color(.72f,.35f,.12f,.94f):stage.valid_confirmed_clear?new Color(.12f,.46f,.40f,.92f):new Color(.10f,.16f,.28f,.92f));
  Type(note,status,14,Color.white);
  if(HubHit(new Rect(foot.x-93,foot.y-(current?162:95),186,current?210:144),"查看"+StageName(i)))OpenStageDetails(i);
 }
 void EnterStage(Stage stage){stageDetails=false;stagePanel=StagePanel.Main;if(stage.unlocked&&!busy)Act("start",stage.stage_id);}
 bool StageButton(Rect rect,string caption,bool primary,bool available=true){
  using(var studioGroup=UiGroup(rect,caption)){
   if(studioGroup!=null&&!studioGroup.visible)return false;
  Color saved=GUI.color;var style=primary?stageActionStyle:stageCancelStyle;
  bool enabled=GUI.enabled&&!busy&&available;
  bool hot=enabled&&rect.Contains(Event.current.mousePosition);
  bool pressed=hot&&Input.GetMouseButton(0);
  GUI.color=saved*(enabled?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.70f,.72f,.76f,.82f));
  if(Event.current.type==EventType.Repaint)style.Draw(rect,GUIContent.none,false,false,false,false);
  if(hot&&!pressed)Fill(new Rect(rect.x+6,rect.y+6,Mathf.Max(0,rect.width-12),Mathf.Max(0,rect.height-12)),new Color(1,1,1,.16f));
  Type(rect,caption,22,primary?Color.white:navy);
  GUI.color=saved;
  return enabled&&UiButton(rect,new GUIContent("",caption),GUIStyle.none);
  }
 }
 void StageDialog(){
  if(!stageDetails||stages==null||chosenStage<0||chosenStage>=stages.Length)return;
  var stage=stages[chosenStage];
  bool active=HasExpedition(),sameStage=active&&string.IsNullOrEmpty(session.labyrinth)&&stage.stage_id==ActiveStageId;
  var key=Event.current;
  if(GUI.enabled&&!busy&&stagePanel==StagePanel.Main&&key.type==EventType.KeyDown){
   if(key.keyCode==KeyCode.Tab){stageKeyboardChoice=(stageKeyboardChoice+1)%2;key.Use();}
   else if(key.keyCode==KeyCode.Return&&stageKeyboardChoice>=0){
    if(stageKeyboardChoice==0)stagePanel=StagePanel.Enemy;
    else if(active)ResumeExpedition();
    else if(stage.unlocked)OpenStageFormation();
    key.Use();
    if(!stageDetails)return;
   }
  }
  Fill(new Rect(0,0,1200,800),new Color(.02f,.05f,.1f,.68f));
  Sheet(new Rect(30,22,1140,741),paper);
  if(mapDiamond)UiTextureUV(new Rect(34,403,1132,351),mapDiamond,new Rect(0,0,26,8));
  DrawStageView(new Rect(34,27,1132,370),stage.stage_id);
  Fill(new Rect(34,28,1132,79),new Color(.04f,.08f,.16f,.58f));
  string heading=stage.route_name!=null?stage.route_name+" · "+StageName(chosenStage):RegionName(chosenStage/5)+"  1-"+(chosenStage+1)+"  "+StageName(chosenStage);
  MapLabel(new Rect(52,40,650,59),heading,29,TextAnchor.MiddleLeft);
  Fill(new Rect(60,103,631,2),ivory);
  Caption(new Rect(900,37,230,48),stage.valid_confirmed_clear?"已首通":stage.unlocked?"关卡已解锁":"尚未解锁",22);
  bool wasEnabled=GUI.enabled;GUI.enabled=wasEnabled&&stagePanel==StagePanel.Main;
  if(StageButton(new Rect(953,116,194,45),"出战队伍",false))stagePanel=StagePanel.Party;
  if(StageButton(new Rect(953,177,194,45),"关卡指南",true))stagePanel=StagePanel.Guide;
  if(StageButton(new Rect(953,238,194,45),"通关队伍",false)){stagePanel=StagePanel.Cleared;clearTeamIndex=0;}
  var authored=ManagedTexture(stage.enemies?.FirstOrDefault()?.art_asset);
  if(authored)UiTexture(new Rect(550,113,236,222),authored,ScaleMode.ScaleToFit);
  else{
   var enemy=animatedRigs[BossField(stage.stage_id)?"mob200300":"mob200100"];
   DrawRigFrame(enemy,"idle",0,new Vector2(668,332),223,true);
  }
  if(HubHit(new Rect(540,125,245,210),"查看敌方详情"))stagePanel=StagePanel.Enemy;
  Sheet(new Rect(61,164,431,147),paper);
  Type(new Rect(77,174,398,40),stage.enemy??"游离字屑",26,navy,TextAnchor.MiddleLeft);
  Type(new Rect(77,217,398,28),(stage.hp>0?"生命 "+stage.hp:"生命待读取")+(string.IsNullOrEmpty(stage.enemy_affinity)?"":" · "+stage.enemy_affinity+"属性"),18,sky,TextAnchor.MiddleLeft);
  if(stageKeyboardChoice==0)Fill(new Rect(72,251,401,49),gold);
  if(StageButton(new Rect(77,256,391,39),"查看敌方详情",false))stagePanel=StagePanel.Enemy;
  Fill(new Rect(45,355,725,347),paper);
  Type(new Rect(52,365,140,42),"战术提示",22,navy,TextAnchor.MiddleLeft);
  Type(new Rect(201,363,552,74),stage.guide??"先查看敌方动作与目标，再决定何时使用UB。",17,navy,TextAnchor.MiddleLeft);
  Fill(new Rect(54,447,710,1),gold);
  Type(new Rect(52,470,140,42),"可能获得",21,navy,TextAnchor.MiddleLeft);
  var drops=stage.possible_drops??Array.Empty<EquipmentDrop>();
  for(int i=0;i<drops.Length&&i<6;i++){
   var r=new Rect(201+i*91,459,82,82);EquipmentPageIcon(r,drops[i],i);
   if(HubHit(r,drops[i].name)){selectedStageDrop=drops[i];stagePanel=StagePanel.Drop;}
  }
  if(drops.Length==0)Type(new Rect(201,432,520,65),"当前未读取到掉落信息",18,sky);
  Type(new Rect(201,544,550,28),"可能获得的装备 · 实际数量以胜利结算为准",16,sky);
  Fill(new Rect(54,561,710,1),gold);
  Type(new Rect(52,588,140,42),"首通",21,navy,TextAnchor.MiddleLeft);
  Type(new Rect(201,588,550,42),stage.valid_confirmed_clear?"已首通 · 再次通关仍可获得奖励":"首次通关解锁后续关卡",19,navy,TextAnchor.MiddleLeft);
  Type(new Rect(815,385,310,38),"挑战奖励",24,navy);
  Type(new Rect(815,435,310,58),"每次通关：扭蛋机会 ×1",21,sky);
  Type(new Rect(815,493,310,52),"体力 ∞ · 无挑战次数限制",19,navy);
  if(EquipmentHuntActive)Type(new Rect(815,540,310,31),"寻找 "+huntName+" · 胜利后查看实得",16,sky);
  if(active&&!sameStage)Type(new Rect(810,545,321,70),"已有进行中的战斗。\n结束后可挑战本关。",17,navy);
  if(chosenStage+1<stages.Length&&stage.unlocked&&!active){
   bool progress=progressFrom==stage.stage_id;
   if(StageButton(new Rect(810,571,321,50),progress?"✓ 胜利后前往下一关":"□ 胜利后前往下一关",false))progressFrom=progress?null:stage.stage_id;
  }
  if(StageButton(new Rect(731,636,205,74),"取消",false))stageDetails=false;
  string action=active?(sameStage?"继续本关":!string.IsNullOrEmpty(session.labyrinth)?"返回黎明界战斗":"返回原战斗"):stage.unlocked?"挑战":"尚未解锁";
  if(stageKeyboardChoice==1)Fill(new Rect(943,631,214,84),gold);
  if(StageButton(new Rect(948,636,204,74),action,true,active||stage.unlocked)){
   if(active)ResumeExpedition();else OpenStageFormation();
  }
  if(chosenStage>0 && StageArrow(new Rect(8,371,44,76),false))OpenStageDetails(chosenStage-1);
  if(chosenStage+1<stages.Length && StageArrow(new Rect(1147,371,44,76),true))OpenStageDetails(chosenStage+1);
  GUI.enabled=wasEnabled;
  if(stageDetails&&stagePanel!=StagePanel.Main)DrawStageInfo(stage);
 }
 string ActiveStageLabel(){
  if(!string.IsNullOrEmpty(session?.labyrinth_label))return session.labyrinth_label;
  int active=stages==null?-1:Array.FindIndex(stages,s=>s.stage_id==ActiveStageId);
  return active<0?"返回已保存的战斗":"1-"+(active+1)+"  "+StageName(active);
 }
 bool StageArrow(Rect rect,bool right){
  UiTextureUV(rect,mapStep,right?new Rect(1,0,-1,1):new Rect(0,0,1,1));
  return HubHit(rect,right?"下一关":"上一关");
 }
 void DrawStageInfo(Stage stage){
  Fill(new Rect(0,0,1200,800),new Color(.025f,.035f,.08f,.60f));
  var area=new Rect(223,169,754,454);Sheet(area,ivory);
  bool party=stagePanel==StagePanel.Party;
  Fill(new Rect(229,175,742,54),sky);Type(new Rect(230,178,740,45),party?"出战队伍":stagePanel==StagePanel.Cleared?"最近通关队伍":stagePanel==StagePanel.Enemy?"敌方详情":stagePanel==StagePanel.Drop?selectedStageDrop?.name??"掉落详情":"关卡指南",26,Color.white);
  if(party){
   var members=Party();
   Type(new Rect(262,235,676,25),"后排  ←                         当前成员 "+members.Length+" / 5                         →  前排",17,sky);
   for(int col=0;col<5;col++){var empty=new Rect(270+col*133,262,110,112);Fill(empty,new Color(.8f,.8f,.84f));Fill(new Rect(empty.x+2,empty.y+2,106,108),new Color(.92f,.92f,.94f));}
   for(int i=0;i<members.Length;i++){
    int key=HeroIndex(members[i]);float x=270+FormationColumn(i)*133;
    FaceBox(new Rect(x,262,110,112),key);
    Type(new Rect(x-32,387,174,44),heroNames[key],23,navy);
    Type(new Rect(x-38,434,186,44),"第 "+(i+1)+" 阵位 · Lv."+members[i]["level"],17,sky);
   }
  }else if(stagePanel==StagePanel.Enemy){
   bool bossStage=BossField(stage.stage_id);
   var rig=animatedRigs[bossStage?"mob200300":"mob200100"];
   DrawRigFrame(rig,"idle",presentationMotion=="none"?0:(Now*10)%rig.lookup["idle"].count,new Vector2(424,462),172,true);
   Type(new Rect(555,279,384,55),stage.enemy??"游离字屑",25,navy,TextAnchor.MiddleLeft);
   Type(new Rect(555,335,384,40),(bossStage?"首领":"普通敌人")+" · "+(stage.hp>0?"HP "+stage.hp:"生命待读取"),21,sky,TextAnchor.MiddleLeft);
   Type(new Rect(555,408,384,108),stage.guide??"",16,navy,TextAnchor.UpperLeft);
   if(!string.IsNullOrEmpty(stage.enemy_affinity))
    Type(new Rect(555,375,384,30),"敌方属性 · "+stage.enemy_affinity+"（五属性克制）",19,new Color(.86f,.60f,.14f),TextAnchor.MiddleLeft);
  }else if(stagePanel==StagePanel.Cleared){
   var teams=stage.clear_teams??Array.Empty<ClearTeam>();
   int chosen=Mathf.Clamp(clearTeamIndex,0,Mathf.Max(0,teams.Length-1));
   var snapshot=teams.Length>0?teams[chosen]:null;
   var ids=snapshot?.members??stage.clear_party??Array.Empty<string>();
   if(ids.Length==0)Type(new Rect(255,291,690,90),"本存档还没有此关的通关队伍",21,navy);
   if(teams.Length>1){
    if(Tile(new Rect(255,234,130,36),"‹ 更新",false,chosen>0))clearTeamIndex=chosen-1;
    if(Tile(new Rect(815,234,130,36),"更早 ›",false,chosen+1<teams.Length))clearTeamIndex=chosen+1;
    Type(new Rect(395,233,410,38),(chosen+1)+" / "+teams.Length+" 个不同阵容",17,sky);
   }
   for(int i=0;i<ids.Length;i++){
    int k=IdentityIndex(ids[i]);float x=270+i*133;
    if(k<Skins.Length-1)FaceBox(new Rect(x,284,110,112),k);
    Type(new Rect(x-10,399,130,32),heroNames[k],19,navy);
    int star=snapshot?.stars!=null&&i<snapshot.stars.Length?snapshot.stars[i]:0;
    int slot=snapshot?.slots!=null&&i<snapshot.slots.Length?snapshot.slots[i]:i+1;
    Type(new Rect(x-12,432,134,28),"第 "+slot+" 位"+(star>0?" · ★"+star:""),16,sky);
   }
   if(snapshot!=null){
    string date=snapshot.date!=null&&snapshot.date.Length>=10?snapshot.date.Substring(0,10):"日期未记录";
    Type(new Rect(254,468,692,42),date+(snapshot.turn.HasValue?" · "+snapshot.turn+" 回合":"")+
     (snapshot.reviews.HasValue?" · 评分 "+snapshot.reviews+" 次":"")+(snapshot.mode!=null?" · "+snapshot.mode:"")+
     (snapshot.rating_ceiling.HasValue?" · 新卡上限 "+snapshot.rating_ceiling:""),17,navy);
   }
   if(StageButton(new Rect(250,533,315,61),"返回关卡",false)){stagePanel=StagePanel.Main;return;}
   if(StageButton(new Rect(630,533,315,61),"载入此编队草稿",true,ids.Length>0&&stage.unlocked))OpenStageFormation(ids);
   return;
  }else if(stagePanel==StagePanel.Drop){
   var drop=selectedStageDrop;
   EquipmentPageIcon(new Rect(291,260,105,105),drop,0);
   string slot=string.IsNullOrEmpty(drop?.slot)?"对应装备槽":EquipmentSlotName(drop.slot);
   string quantity=drop?.min_amount>0?"命中时 "+drop.min_amount+"–"+drop.max_amount+" 件":"数量以胜利回执为准";
   Type(new Rect(427,259,488,43),slot+" · "+quantity,23,navy,TextAnchor.MiddleLeft);
   Type(new Rect(427,309,488,35),"适用角色 · 全部已招募角色",20,sky,TextAnchor.MiddleLeft);
   Type(new Rect(427,349,488,64),"可穿戴至角色的任一"+slot+"槽。",19,navy,TextAnchor.UpperLeft);
   var stats=drop?.bonuses5;
   if(stats!=null){
    int attack=stats.atk_phys+stats.atk_magic;
    Type(new Rect(277,417,646,40),"穿戴后生命 +"+stats.max_hp+" · 角色对应攻击 +"+attack+" · 防御 +"+(stats.def_phys+stats.def_magic),19,navy);
   }
   Type(new Rect(277,468,646,36),"本关胜利后随机发放，实际数量可在结算中查看。",18,sky);
  }else{
   Type(new Rect(255,251,690,48),"1-"+(chosenStage+1)+"  "+StageName(chosenStage),24,navy);
   Type(new Rect(260,306,680,140),"敌方："+(stage.enemy??"游离字屑")+(stage.hp>0?" · 生命 "+stage.hp:"")+"\n"+(stage.guide??"")+"\n已编队 "+Party().Length+" / 5；入场前会核对可用词卡。",20,navy);
   Type(new Rect(260,452,680,46),stage.unlocked?"本关已开放":"完成"+StageName(chosenStage-1)+"首通后解锁",19,sky);
  }
  if(party){
   if(StageButton(new Rect(249,533,213,61),"返回关卡",false))stagePanel=StagePanel.Main;
   if(StageButton(new Rect(482,533,213,61),"调整编队",false)){
    OpenStageFormation();
   }
   if(StageButton(new Rect(715,533,213,61),"开始挑战",true,stage.unlocked&&!HasExpedition()))OpenStageFormation();
  }else if(StageButton(new Rect(477,533,246,61),"返回关卡",false))stagePanel=StagePanel.Main;
 }
}

