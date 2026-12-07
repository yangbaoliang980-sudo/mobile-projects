using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 readonly Color paper=new Color(.99f,.98f,.95f,.98f),navy=new Color(.16f,.25f,.36f),sky=new Color(.22f,.48f,.76f);
 string[] heroNames=Skins.Select(s=>s.name).ToArray(),roles=Enumerable.Range(0,Skins.Length).Select(i=>i==Skins.Length-1?"未配置":rosterRoles[RoleIndex(i)+1]).ToArray();
 readonly string[]
  // 培养必须先选择角色；装备属于角色详情，不再占一级导航。
  destinations={"主页","角色","强化","冒险","词卡","学习","设置"};
 Texture2D[] portraits;Texture2D chapter;GUIStyle gilded;int featured,culturePage,roleFilter;bool rosterOpen,trainConfirm,sortByLevel;JObject residenceState;
 void SectionDivider(Rect r){
  float y=r.center.y;
  Fill(new Rect(r.x,y-1,r.width,2),new Color(gold.r,gold.g,gold.b,.65f));
  Fill(new Rect(r.center.x-15,y-2,30,4),gold);
 }
 void LobbyArt(){if(portraits!=null)return;portraits=heroes;chapter=background;gilded=new GUIStyle();gilded.normal.background=ContentTexture("Lobby/gilt");gilded.border=new RectOffset(15,15,15,15);}
 void Sheet(Rect r,Color color){Fill(new Rect(r.x+2,r.y+3,r.width,r.height),new Color(0,0,0,.19f));Fill(r,color);VisualGlassPanel(r);var tint=GUI.color;GUI.color=new Color(.82f,.73f,.56f);UiBox(r,GUIContent.none,gilded);GUI.color=tint;}
 bool Tile(Rect r,string text,bool primary=false,bool available=true,bool inConfirmation=false){
  using(var studioGroup=UiGroup(r,text)){
   if(studioGroup!=null&&!studioGroup.visible)return false;
  bool enabled=GUI.enabled&&!busy&&(!trainConfirm||inConfirmation)&&available;
  bool hovered=enabled&&r.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  var oldColor=GUI.color;
  GUI.color=oldColor*(enabled?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.70f,.72f,.76f,.82f));
  Slice(r,primary?"common_btn_middle_main":"common_btn_middle_sub");
  if(Event.current.type==EventType.Repaint&&r.width>8&&r.height>8){
   Fill(new Rect(r.x+3,r.y+2,r.width-6,1),new Color(1,1,1,.38f));
   Fill(new Rect(r.x+2,r.y+3,1,r.height-6),new Color(1,1,1,.24f));
   Fill(new Rect(r.x+3,r.yMax-3,r.width-6,1),new Color(0,0,0,.16f));
  }
  if(hovered&&!pressed)Fill(new Rect(r.x+6,r.y+6,Mathf.Max(0,r.width-12),Mathf.Max(0,r.height-12)),new Color(1,1,1,.16f));
  Type(r,text,21,primary?Color.white:navy);
  GUI.color=oldColor;
  return enabled&&UiButton(r,new GUIContent("",text),GUIStyle.none);
  }
 }
 void Visit(string name,string day=null){if(name=="卡牌对决"){OpenCardDuel();return;}if(studyScopeDestination!=name)studyScopeDestination=null;if(name=="设置"){OpenSettingsHub();return;}reportDay=day;reportCard=null;trainingFromDock=false;string previous=desk?(tab=="队伍"?"角色":tab):"主页";if(previous!=name)pageChanged=Now;trainConfirm=false;stageDetails=false;if(name=="冒险"){questPage=0;mapFromOverview=false;}if(name=="角色"){cultureEntryStart=-1;rosterOpen=true;culturePage=0;}if(name=="主页"){kyaruStarted=Now;desk=false;camp=true;Act("status");}else{desk=camp=true;SetTab(name=="角色"?"队伍":name);}}
 void Header(string name,string subtitle){Sheet(new Rect(18,14,430,68),paper);Type(new Rect(36,18,175,58),name,29,navy);Type(new Rect(214,25,215,44),subtitle,16,sky);}
 JToken[] Party(){return (residenceState?["party"]?["members"] as JArray)?.OrderBy(m=>(int)m["slot"]).ToArray()??new JToken[0];}
 JToken[] Roster(){return ((view?["roster"]??residenceState?["roster"]) as JArray)?.ToArray()??Party();}
 void ResourceBar(){var members=Party();int levels=members.Sum(m=>(int)m["level"]);Sheet(new Rect(660,18,238,45),paper);Type(new Rect(670,20,218,40),"旅团等级合计   "+(members.Length==0?"—":levels.ToString()),17,navy);Sheet(new Rect(910,18,270,45),paper);Type(new Rect(920,20,250,40),"训练代币   "+(residenceState?["economy"]?["balance"]?.ToString()??"—"),18,navy);}
 bool Banner(Rect r,Texture2D art,string top,string bottom){Sheet(r,paper);UiTexture(new Rect(r.x+5,r.y+5,r.width-10,r.height-10),art,ScaleMode.ScaleAndCrop);Fill(new Rect(r.x+5,r.yMax-68,r.width-10,63),new Color(.08f,.17f,.28f,.82f));Type(new Rect(r.x+15,r.yMax-64,r.width-30,26),top,15,new Color(1,.88f,.6f),TextAnchor.MiddleLeft);Type(new Rect(r.x+15,r.yMax-37,r.width-30,30),bottom,23,Color.white,TextAnchor.MiddleLeft);return !busy&&!trainConfirm&&UiButton(r,GUIContent.none,GUIStyle.none);}
 void Avatar(Rect r,int i,bool selectedHero){Sheet(r,selectedHero?gold:paper);UiTexture(new Rect(r.x+4,r.y+4,r.width-8,r.height-8),portraits[i],ScaleMode.ScaleAndCrop);}
 int HeroIndex(JToken m){return IdentityIndex((string)m["character_id"]);}
 bool BackArrow(Rect hit,Rect image,string tip){
  bool available=GUI.enabled&&!busy;
  bool hovered=available&&hit.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  var originalTint=GUI.color;
  GUI.color=originalTint*(available?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.82f,.82f,.82f,.72f));
  if(hovered)image.x-=2;
  if(pressed)image.y+=1;
  UiTexture(image,cultureBack,ScaleMode.ScaleToFit);
  GUI.color=originalTint;
  return available&&UiButton(hit,new GUIContent("",tip),GUIStyle.none);
 }
 void PageBackTitle(string name,Action back){
  var area=new Rect(8,13,274,56);
  if(!VisualTitlePlaque(area))Sheet(area,paper);
  bool clicked=BackArrow(area,new Rect(12,17,61,48),"返回营地");
  Type(new Rect(79,15,195,50),name,28,navy,TextAnchor.MiddleLeft);
  if(clicked)back();
 }
 void CharacterTitle(string name){
  if(rosterOpen){if(cultureMeadow)UiTexture(new Rect(0,0,1200,718),cultureMeadow,ScaleMode.ScaleAndCrop);}
  else EquipmentBackdrop();
  if(rosterOpen){
   PageBackTitle(name,CultureBack);
   return;
  }
  if(BackArrow(new Rect(6,9,76,65),new Rect(8,13,65,56),"返回"))CultureBack();
  Type(new Rect(85,14,390,53),name,rosterOpen?36:29,navy,TextAnchor.MiddleLeft);if(!rosterOpen)ResourceBar();
 }
 void CharacterRoom(){
  if(rosterOpen || view==null){DrawCharacterRoom();return;}
  if(cultureEntryStart<0) cultureEntryStart=Now;
  float elapsed=CultureEntryAge;
  bool enabled=GUI.enabled;
  GUI.enabled=enabled && elapsed>=SigilOnset;
  DrawCharacterRoom();
  GUI.enabled=enabled;
  float cover=1-Mathf.Clamp01((elapsed-.44f)/.14f);
  if(cover<=0 || !cultureMeadow)return;
  // Reveal the architecture first, then the controls. The bottom dock stays live.
  Color tint=GUI.color;
  GUI.color=new Color(1,1,1,cover);
  EquipmentBackdrop();
  GUI.color=tint;
 }
 void DrawCharacterRoom(){
  if(!rosterOpen&&culturePage!=2&&view!=null){OpenCharacterGrowth(featured,culturePage==1?6:culturePage==3?5:0);return;}
  if(!rosterOpen&&culturePage==2&&view!=null){if(cultureMeadow)UiTexture(new Rect(0,0,1200,718),cultureMeadow,ScaleMode.ScaleAndCrop);DrawFormation();return;}
  CharacterTitle(rosterOpen?"角色一览":"角色培养");if(view==null){Type(new Rect(350,290,500,70),"正在读取旅团成员…",24,navy);return;}
  var members=Roster();if(members.Length==0){Type(new Rect(350,290,500,70),"旅团暂无成员",24,navy);return;}
  if(rosterOpen){cultureEntryStart=-1;DrawRoster(members);return;}
  var m=members.FirstOrDefault(v=>HeroIndex(v)==featured)??members.First();featured=HeroIndex(m);string id=(string)m["character_id"];
  var up=view["nav"]["upgrades"][id];var preview=view["learning_view"]["previews"][id];var after=preview["after"] as JObject;int balance=(int)view["economy"]["balance"];
  bool can=after!=null&&up.Value<bool>("eligible")&&balance>=up.Value<int>("amount");string reason=after==null?"已达等级上限":!up.Value<bool>("eligible")?"经验不足":can?"可以升级":"代币不足";
  if(equipmentItems==null&&!busy)StartCoroutine(LoadEquipmentInventory());
  DrawMemberStage(m,up,after!=null);
  // 蓝图 §3：右上角统一「帮助 / 规则」圆形入口（原「玩法」文字按钮收敛为图标）
  var help=new Rect(490,15,48,48);
  bool helpHot=GUI.enabled&&!busy&&help.Contains(Event.current.mousePosition);
  Fill(help,helpHot?new Color(.30f,.58f,.84f,.96f):new Color(.22f,.48f,.76f,.86f));
  Type(help,"?",24,Color.white);
  if(UiButton(help,new GUIContent("","本页玩法与规则说明"),GUIStyle.none))memberGuide=0;
  string[] tabs={"角色属性","等级强化","队伍阵位","技能"};for(int i=0;i<tabs.Length;i++)if(RosterControl(new Rect(568+i*121,91,120,47),tabs[i],culturePage==i)){culturePage=i;equipmentSlotSelect=-1;}EquipmentSurface(new Rect(600,151,590,551),paper);
  // D06：原创学习制人设（明确标注原创，不写日服 CV、不复制剧情文本）。
  var prof=equipmentProfile?[id] as Newtonsoft.Json.Linq.JObject;
  if(prof!=null)Type(new Rect(600,136,590,16),"原创设定 · "+(string)prof["title"]+"「"+(string)prof["line"]+"」",11,new Color(.42f,.5f,.6f),TextAnchor.MiddleLeft);
  if(culturePage==0){if(equipmentSlotSelect>=0){
   // 确认框弹出期间冻结底层列表，避免点「取消 / 确认」时穿透到装备项。
   bool pickerEnabled=GUI.enabled;GUI.enabled=pickerEnabled&&equipmentConfirm==null;
   DrawEquipmentSlotPicker(id);
   GUI.enabled=pickerEnabled;
  }else{DrawStatsPanel(m,id,preview["before"]);}
  }else if(culturePage==1){
   Type(new Rect(615,171,544,42),after==null?"已达到当前等级上限":"等级强化    Lv. "+m["level"]+"  →  "+preview["to_level"],26,navy,TextAnchor.MiddleLeft);StatRows(preview["before"],after,239);
   Type(new Rect(592,433,540,30),"累计经验   "+up["xp_total"]+(after==null?"":" / "+up["requires_xp_total"]),18,navy,TextAnchor.MiddleLeft);float need=(float?)up["requires_xp_total"]??1;float xp=(float?)up["xp_total"]??0;Fill(new Rect(597,478,525,11),new Color(.82f,.87f,.9f));Fill(new Rect(597,478,525*Mathf.Clamp01(xp/Mathf.Max(1,need)),11),sky);
   Type(new Rect(594,503,541,34),after==null?reason:"消耗代币  "+up["amount"]+"     /     持有  "+balance,20,navy);if(!can)Type(new Rect(594,547,541,28),reason,17,new Color(.72f,.28f,.27f));if(after!=null&&Tile(new Rect(609,603,190,49),"入手方法"))memberGuide=5;if(Tile(new Rect(818,603,321,49),can?"确认强化":reason,true,can))trainConfirm=true;
  }else if(culturePage==3){DrawMemberSkills();}
   for(int delta=-1;delta<=1;delta+=2){
   var arrow=new Rect(delta<0?9:1151,362,43,79);
   bool available=GUI.enabled&&!busy;
   bool hovered=available&&arrow.Contains(Event.current.mousePosition);
   bool pressed=hovered&&Input.GetMouseButton(0);
   var image=arrow;
   if(hovered)image.x+=delta*2;
   if(pressed)image.y+=1;
   var tint=GUI.color;
   GUI.color=tint*(available?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.70f,.72f,.76f,.82f));
   if(culturePrev)UiTextureUV(image,culturePrev,delta<0?new Rect(0,0,1,1):new Rect(1,0,-1,1));
   else Type(image,delta<0?"‹":"›",48,navy);
   GUI.color=tint;
   if(available&&UiButton(arrow,new GUIContent("",delta<0?"上一位角色":"下一位角色"),GUIStyle.none)){featured=HeroIndex(members[(Array.IndexOf(members,m)+members.Length+delta)%members.Length]);lastRoster=featured;equipmentSlotSelect=-1;return;}
  }
}
 static readonly string[] EquipmentSlotKeys={"weapon","armor","accessory","weapon2","armor2","accessory2"};
 static readonly string[] EquipmentSlotEmptyGlyph={"剑","甲","符","剑","甲","符"};
 Color EquipmentRankColor(int rank){return rank>=3?new Color(.95f,.76f,.28f):rank==2?new Color(.76f,.83f,.90f):new Color(.82f,.58f,.35f);}
 void DrawEquipmentSlots(string characterId){
  // 日服式图标装备槽：立绘两侧各 3 个方形框，品级色边框 + 装备图标 + 星级（已装备）/ 灰色剪影+加号（空槽）。
  // 整槽可点击 → 右侧弹出该槽可装备列表；装上后不可卸下，只能换装。
  if(equipmentCharacters==null||equipmentCharacters.Length==0)return;
  var character=equipmentCharacters.FirstOrDefault(c=>c.character_id==characterId)??equipmentCharacters[0];
  bool canChange=!busy&&pendingEquipmentCommand==null;
  for(int i=0;i<6;i++){
   int col=i/3,rowIndex=i%3;
   float x=col==0?(rowIndex==1?92:132):(rowIndex==1?440:400),y=160+rowIndex*128;
   string slotKey=EquipmentSlotKeys[i];
   var loadout=equipmentLoadouts.FirstOrDefault(v=>v.character_id==character.character_id&&v.slot==slotKey);
   var item=loadout==null?null:equipmentItems.FirstOrDefault(v=>v.item_id==loadout.item_id);
   Color frame=item==null?new Color(.72f,.76f,.81f):EquipmentRankColor(item.rank);
   bool selected=equipmentSlotSelect==i;
   Rect box=new Rect(x,y,100,110);
   // 品级色边框（选中时金色高亮）
   EquipmentItemSurface(box,item==null?1:item.rank,item==null);
   // 装备图标（glyph 字）
   string glyph=item==null?EquipmentSlotEmptyGlyph[i]:(string.IsNullOrEmpty(item.glyph)?EquipmentSlotEmptyGlyph[i]:item.glyph);
   int icon=item==null?-1:item.glyph=="剑"?0:item.glyph=="杖"?1:item.glyph=="甲"?3:item.glyph=="戒"?4:item.glyph=="符"?5:-1;
   bool iconDrawn=icon>=0&&VisualEquipIcon(new Rect(x+10,y+8,80,58),icon);
   if(!iconDrawn)Type(new Rect(x,y+8,100,58),glyph,46,item==null?new Color(.58f,.62f,.67f):new Color(.22f,.28f,.40f));
   if(item!=null){
    // 星级
    Type(new Rect(x,y+74,100,28),new string('★',Mathf.Clamp(item.rank,1,3)),20,EquipmentRankColor(item.rank));
   }else{
    // 空槽：右下角黄色圆形加号
    Fill(new Rect(x+60,y+72,32,32),new Color(.98f,.80f,.25f));
    Type(new Rect(x+60,y+70,32,32),"+",28,Color.white);
   }
   // 整槽点击 → 选中/取消选中
   if(canChange&&UiButton(box,GUIContent.none,GUIStyle.none))equipmentSlotSelect=selected?-1:i;
  }
  if(Tile(new Rect(182,527,240,30),"一键装备（填满空槽）",true,canChange))AskEquipment("只填当前角色的空槽，优先高品级空闲装备；不替换已穿戴装备，不占用其他角色装备。","equipmentFillEmpty");
 }
 void DrawEquipmentSlotPicker(string characterId){
  // 右侧：为选中槽选择装备（装上即生效，不可卸下，可换装）。
  if(equipmentCharacters==null||equipmentCharacters.Length==0)return;
  var character=equipmentCharacters.FirstOrDefault(c=>c.character_id==characterId)??equipmentCharacters[0];
  string slotKey=EquipmentSlotKeys[equipmentSlotSelect];
  string want=slotKey.StartsWith("weapon")?"weapon":slotKey.StartsWith("armor")?"armor":"accessory";
  bool canChange=!busy&&pendingEquipmentCommand==null;
  var current=equipmentLoadouts.FirstOrDefault(v=>v.character_id==character.character_id&&v.slot==slotKey);
  Type(new Rect(615,168,545,40),"为「"+EquipmentSlotName(slotKey)+" "+(equipmentSlotSelect/3+1)+"」选择装备",24,navy,TextAnchor.MiddleLeft);
  Type(new Rect(615,210,545,30),"点击装备装入该槽 · 不可卸下，可换装",16,sky,TextAnchor.MiddleLeft);
  var list=equipmentItems.Where(it=>it.slot==want&&(it.available>0||(current!=null&&it.item_id==current.item_id))).ToArray();
  if(list.Length==0)Type(new Rect(615,260,545,40),"该类型暂无可装备的空闲装备",18,navy,TextAnchor.MiddleLeft);
  inRecordList=true;
  equipmentScroll=GUI.BeginScrollView(new Rect(610,254,570,360),equipmentScroll,new Rect(0,0,550,Mathf.Max(354,list.Length*64)));
  for(int i=0;i<list.Length;i++){
   var it=list[i];
   Color frame=EquipmentRankColor(it.rank);
   bool isCurrent=current!=null&&it.item_id==current.item_id;
   Rect row=new Rect(4,i*64,556,58);
   Sheet(row,ivory);
   Fill(new Rect(4,i*64,6,58),frame);
   Type(new Rect(16,i*64+4,50,50),string.IsNullOrEmpty(it.glyph)?"装":it.glyph,34,frame);
   Type(new Rect(76,i*64+6,320,24),it.name+(isCurrent?"（已装备）":""),18,navy,TextAnchor.MiddleLeft);
   Type(new Rect(76,i*64+32,400,20),StatText(it.bonuses)+"   空闲 "+it.available,13,sky,TextAnchor.MiddleLeft);
   if(!isCurrent&&canChange&&UiButton(row,GUIContent.none,GUIStyle.none)){
    var old=current==null?new EquipmentStats():equipmentItems.First(x=>x.item_id==current.item_id).bonuses;
    // 仅弹出确认对话框；保持 equipmentSlotSelect 不变，取消时仍留在装备选择列表，
    // 由确认对话框在「确认」分支里关闭 picker（见 BrigadeEquipment.cs DrawEquipmentConfirmDialog）。
    AskEquipment("穿戴「"+it.name+"」到 "+EquipmentSlotName(slotKey)+"\n属性变化：生命 "+(it.bonuses.max_hp-old.max_hp).ToString("+0;-0;0")+" / 攻击 "+(it.bonuses.attack-old.attack).ToString("+0;-0;0")+" / 防御 "+(it.bonuses.defense-old.defense).ToString("+0;-0;0")+"\n新战斗生效，装备后不可卸下。","equipmentEquip",it.item_id,slotKey);
   }
  }
  GUI.EndScrollView();
  inRecordList=false;
  if(Tile(new Rect(615,632,200,48),"取消",false,canChange))equipmentSlotSelect=-1;
 }
 void DrawResidenceBusy(){
  var panel=new Rect(400,676,400,34);
  Fill(panel,new Color(.04f,.07f,.12f,.94f));
  int phase=Mathf.FloorToInt(Time.realtimeSinceStartup*3)%3;
  for(int i=0;i<3;i++)Fill(new Rect(418+i*10,690,5,5),i==phase?gold:new Color(.39f,.48f,.57f));
  Type(new Rect(454,676,330,34),"正在读取旅团记录…",15,Color.white);
 }
 GUIStyle residenceNoticeMeasure;
 string measuredResidenceNotice;
 float residenceNoticeHeight;
 bool residenceNoticeOverflow;
 Vector2Int residenceNoticeViewport;
 void DrawResidenceNotice(){
  var viewport=new Vector2Int(Screen.width,Screen.height);
  if(residenceNoticeMeasure==null)residenceNoticeMeasure=new GUIStyle(label){wordWrap=true,richText=false};
  if(measuredResidenceNotice!=notice||residenceNoticeViewport!=viewport){
   if(measuredResidenceNotice!=notice)residenceNoticeScroll=Vector2.zero;
   float sx=Screen.width/1200f,sy=Screen.height/800f;
   residenceNoticeMeasure.fontSize=Mathf.RoundToInt(15*sy);
   residenceNoticeHeight=Mathf.Max(30,Mathf.Ceil(residenceNoticeMeasure.CalcHeight(new GUIContent(notice),1116*sx)/sy)+12);
   residenceNoticeOverflow=residenceNoticeHeight>180;
   if(residenceNoticeOverflow){
    residenceNoticeMeasure.fontSize=15;
    residenceNoticeMeasure.alignment=TextAnchor.UpperLeft;
    residenceNoticeMeasure.normal.textColor=Color.white;
    residenceNoticeHeight=Mathf.Max(180,Mathf.Ceil(residenceNoticeMeasure.CalcHeight(new GUIContent(notice),1090))+12);
   }
   measuredResidenceNotice=notice;residenceNoticeViewport=viewport;
  }
  float height=Mathf.Min(180,residenceNoticeHeight);
  Fill(new Rect(32,708-height,1136,height),ink);
  if(!residenceNoticeOverflow){
   Type(new Rect(42,714-height,1116,height-12),notice,15,Color.white,TextAnchor.MiddleLeft,true);
   return;
  }
  var previousSkin=GUI.skin;ArchiveScrollSkin(1);GUI.skin=archiveScrollSkin;
  residenceNoticeScroll=GUI.BeginScrollView(new Rect(42,714-height,1116,height-12),residenceNoticeScroll,new Rect(0,0,1090,residenceNoticeHeight-12));
  GUI.Label(new Rect(0,0,1090,residenceNoticeHeight-12),notice,residenceNoticeMeasure);
  GUI.EndScrollView();GUI.skin=previousSkin;
 }
 Vector2 residenceNoticeScroll;
 // All pages read the backend growth-v1 projection. Base stats remain unchanged for learning previews.
 int CharacterPower(JToken m,JToken growth=null){return (int?)m?["power"]??0;}
 void PowerBadge(Rect r,int power,string prefix="战力"){
  Fill(r,new Color(.05f,.09f,.15f,.90f));
  Type(new Rect(r.x,r.y,Mathf.Min(r.width-74,58),r.height),prefix,14,gold,TextAnchor.MiddleLeft);
  Type(new Rect(r.x+58,r.y,r.width-62,r.height),power.ToString("N0"),18,Color.white,TextAnchor.MiddleRight);
 }
 void StatRows(JToken before,JObject after,float y){
  for(int i=0;i<4;i++){
   float x=616+(i%2)*277,row=y+(i/2)*54;
   var key=statKeys[i];Fill(new Rect(x,row,100,35),sky);Type(new Rect(x,row,100,35),statNames[i],16,Color.white);
   Type(new Rect(x+100,row,170,35),before[key]+(after==null?"":" → "+after[key]),20,navy);
   Fill(new Rect(x,row+39,266,1),new Color(.73f,.81f,.88f));
  }
 }
 // 蓝图 §5：属性竖排「图标+标签+大数值」、主属性高亮、来源分段、前/中/后卫 + 物/魔攻型。
 // 数值口径：stats 来自后端 derived()（已含基础+等级成长+基础装备）；养成层的装备/Rank/技能
 // 单独列在「属性来源」段，注明「下一场战斗生效」，避免把两套口径相加成错误总数。
 void DrawStatsPanel(JToken m,string id,JToken before){
  using(var studioGroup=UiGroup(new Rect(625,190,566,534),"角色能力与数值")){
   if(studioGroup!=null&&!studioGroup.visible)return;
  int k=featured;
  int slot=(int?)m["slot"]??-1;
  string position=slot<0?"待命":slot<=1?"前卫":slot==2?"中卫":"后卫";
  bool magic=WeaponKind(k)==2;
  string type=magic?"魔攻型":"物攻型";
  // 标题 + 战力
  Type(new Rect(615,160,340,40),heroNames[k]+"的角色属性",24,navy,TextAnchor.MiddleLeft);
  PowerBadge(new Rect(923,160,231,40),CharacterPower(m),"战力");
  // 位置/类型/等级/Rank 标签
  int rank=1;if(equipmentGrowth!=null){var g=equipmentGrowth[id];if(g!=null)rank=(int?)g["rank"]??1;}
  string[] chips={position,type,"Lv."+m["level"],"RANK "+rank};
  Color[] chipTones={sky,magic?new Color(.60f,.45f,.78f):new Color(.86f,.52f,.30f),new Color(.34f,.62f,.48f),new Color(.78f,.62f,.24f)};
  float cx=615;
  for(int i=0;i<chips.Length;i++){
   float w=i<2?92:78;
   var r=new Rect(cx,208,w,28);
   Fill(r,new Color(chipTones[i].r,chipTones[i].g,chipTones[i].b,.16f));
   Fill(new Rect(r.x,r.y,3,r.height),chipTones[i]);
   Type(r,chips[i],13,navy);cx+=w+8;
  }
  SectionDivider(new Rect(615,244,539,8));
  Type(new Rect(615,252,539,24),"下次出战属性（含装备与养成）",16,sky,TextAnchor.MiddleLeft);
  int mainStat=roles[k]=="守护"?2:roles[k]=="治疗"?3:1;
  for(int i=0;i<4;i++){
   float row=280+i*40;
   bool main=i==mainStat;
   Fill(new Rect(615,row,539,37),main?new Color(1,.95f,.80f,.92f):new Color(.95f,.97f,.99f,.72f));
   Color icon=i==0?new Color(.86f,.42f,.42f):i==1?new Color(.88f,.60f,.28f):i==2?new Color(.38f,.60f,.86f):new Color(.42f,.76f,.60f);
   Fill(new Rect(619,row+4,29,29),icon);
   Type(new Rect(619,row+4,29,29),new[]{"命","攻","防","援"}[i],15,Color.white);
   Type(new Rect(656,row,116,37),statNames[i],main?18:16,main?new Color(.62f,.38f,.08f):navy,TextAnchor.MiddleLeft,false,false,main);
   int value=(int?)(m["combat_stats"]?[statKeys[i]]??before[statKeys[i]])??0;
   Type(new Rect(772,row,120,37),value.ToString("N0"),main?24:20,main?new Color(.70f,.42f,.06f):navy,TextAnchor.MiddleRight);
   if(main)Type(new Rect(900,row,90,37),"主属性",13,new Color(.80f,.55f,.12f),TextAnchor.MiddleRight);
   Fill(new Rect(615,row+37,539,1),new Color(.80f,.85f,.90f,.8f));
  }
  SectionDivider(new Rect(615,446,539,8));
  Type(new Rect(615,454,539,24),"属性来源",16,sky,TextAnchor.MiddleLeft);
  // 穿戴装备合计（养成层，下一场战斗生效）
  int worn=0,hpB=0,atkB=0,defB=0;
  if(equipmentLoadouts!=null&&equipmentItems!=null)foreach(var lo in equipmentLoadouts)
   if(lo.character_id==id){var it=equipmentItems.FirstOrDefault(x=>x.item_id==lo.item_id);if(it!=null){worn++;hpB+=it.bonuses.max_hp;atkB+=it.bonuses.attack;defB+=it.bonuses.defense;}}
  int rhp=0,ratk=0,rdef=0;
  if(equipmentGrowth!=null){var g=equipmentGrowth[id] as JObject;var b=g?["bonuses"];if(b!=null){rhp=(int?)b["max_hp"]??0;ratk=(int?)b["attack"]??0;rdef=(int?)b["defense"]??0;}}
  int extraHp=0,extraAtk=0,extraDef=0;
  var currentGrowth=equipmentGrowth?[id];
  foreach(var source in new[]{currentGrowth?["star_bonuses"],(currentGrowth?["unique"] as JObject)?["bonuses"]}){
   extraHp+=(int?)source?["max_hp"]??0;extraAtk+=(int?)source?["attack"]??0;extraDef+=(int?)source?["defense"]??0;
  }
  var exBonus=currentGrowth?["ex_skill"]?["bonuses"];
  string[] sources={
   "基础 / 成长：生命 "+before["max_hp"]+"  攻击 "+before["attack"]+"  防御 "+before["defense"],
   "养成装备   "+worn+" / 6 件   生命 +"+hpB+"  攻击 +"+atkB+"  防御 +"+defB,
   "RANK "+rank+" 永久保留   生命 +"+rhp+"  攻击 +"+ratk+"  防御 +"+rdef,
   "星级 / 专武   生命 +"+extraHp+"  攻击 +"+extraAtk+"  防御 +"+extraDef,
   "EX 被动   生命 +"+((int?)exBonus?["max_hp"]??0)+"  攻击 +"+((int?)exBonus?["attack"]??0)+"  防御 +"+((int?)exBonus?["defense"]??0)
  };
  for(int i=0;i<sources.Length;i++)Type(new Rect(621,482+i*20,533,20),sources[i],14,i==0?sky:navy,TextAnchor.MiddleLeft);
  Type(new Rect(615,586,539,20),"养成层装备 / Rank / 技能加成在下一场战斗生效",13,new Color(.72f,.34f,.30f),TextAnchor.MiddleLeft);
  // 人设说明：只用真实字段，不编造 CV / 剧情
  Type(new Rect(615,610,539,40),heroNames[k]+" · "+position+" · "+type+" · "+roles[k]+"型成员。通过词卡远征积累经验，消耗训练代币提升属性。",14,navy,TextAnchor.UpperLeft);
  if(Tile(new Rect(615,656,218,42),"角色资料")){profilePage=0;statDetails=true;}
  if(Tile(new Rect(849,656,290,42),"查看升级效果  ›",true))culturePage=1;
  }
 }
 void TrainingDialog(){
  if(trainConfirm&&levelUsePlan!=null){DrawExperienceConfirm();return;}
  if(!trainConfirm||view==null)return;var m=Roster().First(v=>HeroIndex(v)==featured);string id=(string)m["character_id"];var up=view["nav"]["upgrades"][id];var preview=view["learning_view"]["previews"][id];
  Fill(new Rect(0,0,1200,800),new Color(.02f,.05f,.1f,.65f));Sheet(new Rect(285,194,630,390),paper);Sheet(new Rect(290,199,620,47),sky);Type(new Rect(300,202,600,39),"等级强化确认",25,Color.white);Avatar(new Rect(326,284,106,106),featured,true);Type(new Rect(452,286,410,48),heroNames[featured]+"   Lv. "+m["level"]+" → "+preview["to_level"],25,navy);Type(new Rect(452,338,410,47),"消耗 "+up["amount"]+" 枚训练代币",21,sky);
  // Attribute deltas come from previews; cumulative XP belongs to upgrade eligibility.
  var before=preview["before"] as JObject;var after=preview["after"] as JObject;
  string deltaText="强化后属性立即生效";
  if(before!=null&&after!=null){
   int dhp=((int?)after["max_hp"]??0)-((int?)before["max_hp"]??0);
   int datk=((int?)after["attack"]??0)-((int?)before["attack"]??0);
   int ddef=((int?)after["defense"]??0)-((int?)before["defense"]??0);
   deltaText="本级属性变化   生命 +"+dhp+"   攻击 +"+datk+"   防御 +"+ddef;
  }
  Type(new Rect(325,408,550,34),deltaText,18,navy);
  string currentXp=up["xp_total"]?.Type==JTokenType.Integer?up["xp_total"].ToString():"—";
  Type(new Rect(325,448,550,30),"当前累计经验 "+currentXp+"  ·  确认后立即生效",15,sky,TextAnchor.MiddleLeft);
  if(Tile(new Rect(325,500,240,54),"取消",false,true,true))trainConfirm=false;if(!busy&&Tile(new Rect(635,500,240,54),"确认强化",true,true,true)){trainConfirm=false;ArmTrainPower();Submit("train",new JObject{["character_id"]=id,["level"]=m["level"],["request_id"]="unity.train."+id+"."+m["level"]});}
 }
 void DrawConnecting(){
  if(partyTimingActive&&partyTimingFeedback<0&&Event.current.type==EventType.Repaint)partyTimingFeedback=Now;
  if(tab=="冒险")DrawQuestValley();
  else if(cultureMeadow)UiTexture(new Rect(0,0,1200,718),cultureMeadow,ScaleMode.ScaleAndCrop);
  Sheet(new Rect(350,250,500,190),paper);
  string destination=tab=="队伍"?"角色与编队":tab=="词卡"?"词卡设置":tab=="手记"?"旅团手记":tab;
  Type(new Rect(380,272,440,42),"正在打开"+destination,26,navy);
  Type(new Rect(380,321,440,32),"正在读取旅团记录，请稍候",18,sky);
  int active=Mathf.FloorToInt(Now*3)%3;
  for(int i=0;i<3;i++)Fill(new Rect(568+i*24,383,16,4),i==active?sky:new Color(.77f,.82f,.87f));
  bool enabled=GUI.enabled;GUI.enabled=false;Dock();GUI.enabled=enabled;
 }
 void DrawResidence(){LobbyArt();if(labyrinthOpen){DrawLabyrinth();return;}if(equipmentOpen){DrawEquipmentInventory();return;}if(formationReturnStage>=0){DrawEntryLayer();return;}if(viewingHome&&!desk){DrawHomeViewer();return;}if(changingDesk&&busy){DrawConnecting();return;}if(desk&&tab=="队伍"&&Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)&&!busy){if(memberGuide>=0)memberGuide=memberGuide==0||memberGuide==5?-1:0;else if(skillDetail>=0)skillDetail=-1;else if(partyLibrary){if(libraryDialog==7)libraryDialog=1;else if(libraryDialog!=0)libraryDialog=0;else if(libraryCopySource>0)libraryCopySource=0;else partyLibrary=false;}else if(queryPanel!=RosterPanel.None)queryPanel=RosterPanel.None;else CultureBack();Event.current.Use();}bool enabled=GUI.enabled;GUI.enabled=enabled&&homePanelKind==HomePanel.None&&memberGuide<0&&skillDetail<0&&!partyLibrary&&queryPanel==RosterPanel.None&&!stageDetails&&!statDetails&&!trainConfirm;if(!desk)Lobby();else if(tab=="冒险")Atlas();else if(tab=="词卡"||tab=="手记")ArchiveDesk();else if(tab=="队伍")CharacterRoom();else RecordsRoom();if(busy){DrawResidenceBusy();}else if(notice!=""){DrawResidenceNotice();}PageTransition();Dock();GUI.enabled=enabled;TrainingDialog();DrawStatSheet();StageDialog();DrawQueryPanel();DrawPartyLibrary();DrawSkillDetail();DrawMemberGuide();DrawHomePanel();DrawGrowthHub();}
}



