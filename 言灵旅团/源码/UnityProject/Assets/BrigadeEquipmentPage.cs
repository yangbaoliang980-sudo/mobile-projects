using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 // Equipment is slot-first. Inventory and recipes are transient panels; no mutation
 // occurs until the existing revision-checked confirmation dispatcher runs.
 int equipmentPageSlot,equipmentPageOverlay,equipmentPageOwner=-1;
 Vector2 equipmentPageScroll;
 void SelectEquipmentPageSlot(int slot){
  equipmentPageSlot=Mathf.Clamp(slot,0,5);
  if(equipmentCharacters==null||equipmentItems==null)return;
  string cid=equipmentCharacters[equipmentCharacter].character_id,key=EquipmentSlotKeys[equipmentPageSlot];
  var worn=equipmentLoadouts.FirstOrDefault(x=>x.character_id==cid&&x.slot==key);
  int chosen=worn==null?-1:Array.FindIndex(equipmentItems,x=>x.item_id==worn.item_id);
  if(chosen<0)chosen=Array.FindIndex(equipmentItems,x=>x.slot==EquipmentPageType()&&x.available>0);
  if(chosen<0)chosen=Array.FindIndex(equipmentItems,x=>x.slot==EquipmentPageType());
  equipmentSelection=Mathf.Max(0,chosen);equipmentPageScroll=Vector2.zero;
 }
 string EquipmentPageType(){return equipmentPageSlot%3==0?"weapon":equipmentPageSlot%3==1?"armor":"accessory";}
 void ChangeEquipmentPageCharacter(int delta){
  equipmentCharacter=(equipmentCharacter+delta+equipmentCharacters.Length)%equipmentCharacters.Length;
  equipmentPageOwner=equipmentCharacter;featured=lastRoster=IdentityIndex(equipmentCharacters[equipmentCharacter].character_id);SelectEquipmentPageSlot(equipmentPageSlot);
 }
 void EquipmentPageMember(int page){
  if(page==1){SetEquipmentSection(6);return;}
  var c=equipmentCharacters[equipmentCharacter];
  var g=equipmentGrowth?[c.character_id];
  equipmentInfoTitle=Skins[IdentityIndex(c.character_id)].name+" · 技能说明";
  equipmentInfo="技能顺序："+SkillStepText(c.skill_steps,c.skill_names)+"\n\n角色效果："+SkillEffectLabel(c.skill_effect)
   +"\n\nEX 被动："+((string)g?["ex_skill"]?["description"]??"暂无被动说明")
   +"\n\nUB：答对累计满十张后，进入独立四卡释放。";
 }
 void EquipmentPageIcon(Rect area,EquipmentDrop item,int slot,bool empty=false){
  Color frame=empty?new Color(.65f,.70f,.76f):EquipmentRankColor(item.rank);
  EquipmentItemSurface(area,item?.rank??1,empty);var inner=new Rect(area.x+4,area.y+4,area.width-8,area.height-8);
  // Art atlas indices describe item kinds, not loadout positions.
  int icon=item==null?(slot%3==0?0:slot%3==1?3:5):item.glyph=="剑"?0:item.glyph=="杖"?1:item.glyph=="甲"?3:item.glyph=="戒"?4:item.glyph=="符"?5:-1;
  var art=new Rect(inner.x+6,inner.y+5,inner.width-12,inner.height-26);
  bool drawn=icon>=0&&VisualEquipIcon(art,icon);
  if(item?.glyph=="靴"){DrawBootItemArt(art);drawn=true;}
  else if(item?.glyph=="券"){DrawVoucherItemArt(art);drawn=true;}
  if(!drawn)Type(new Rect(inner.x,inner.y,inner.width,inner.height-22),item?.glyph??EquipmentSlotEmptyGlyph[slot],38,navy);
  Type(new Rect(inner.x,inner.yMax-23,inner.width,22),empty?"未装备":new string('★',Mathf.Clamp(item.rank,1,3)),16,empty?navy:frame);
 }
 void DrawEquipmentPage(){
  if(Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)&&!busy&&(equipmentPageOverlay!=5||Event.current.keyCode!=KeyCode.Escape)){
   if(pendingEquipmentCommand!=null){}
   else if(trainConfirm)trainConfirm=false;
   else if(equipmentInfo!=null)equipmentInfo=null;
   else if(equipmentPageOverlay==2&&recipeReturnOverlay!=0)ReturnFutureRecipe();
   else if(equipmentPageOverlay==7||equipmentPageOverlay==8)equipmentPageOverlay=5;
   else if(equipmentPageOverlay!=0)equipmentPageOverlay=0;
   else CloseCharacterGrowth();
   Event.current.Use();return;
  }
  EquipmentBackdrop();
  if(equipmentItems==null||equipmentCharacters==null||equipmentCharacters.Length==0){
   Type(new Rect(200,300,800,70),busy?"正在读取装备…":notice,24,navy);
   if(Tile(new Rect(450,570,300,50),"返回",false,!busy))CloseCharacterGrowth();return;
  }
  if(equipmentPageOwner!=equipmentCharacter){equipmentPageOwner=equipmentCharacter;featured=lastRoster=IdentityIndex(equipmentCharacters[equipmentCharacter].character_id);SelectEquipmentPageSlot(equipmentPageSlot);}
  var character=equipmentCharacters[equipmentCharacter];int identity=IdentityIndex(character.character_id);
  var growth=equipmentGrowth?[character.character_id];int rank=(int?)growth?["rank"]??1;
  var member=Roster()?.FirstOrDefault(x=>(string)x["character_id"]==character.character_id);
  bool outer=GUI.enabled,canChange=!busy&&pendingEquipmentCommand==null;
  GUI.enabled=outer&&!busy&&pendingEquipmentCommand==null&&equipmentPageOverlay==0&&equipmentInfo==null;
  if(Tile(new Rect(18,19,64,44),"‹"))CloseCharacterGrowth();
  if(rewardGrowthBattle==session?.id&&rewardGrowthBattle!=null&&Tile(new Rect(288,24,139,36),"返回结算"))CloseCharacterGrowth();
  Type(new Rect(91,19,340,46),"角色强化",30,Color.white,TextAnchor.MiddleLeft);
  Type(new Rect(90,18,340,46),"角色强化",30,new Color(.42f,.28f,.12f),TextAnchor.MiddleLeft);
  Fill(new Rect(90,65,170,2),new Color(.58f,.40f,.18f));
  Type(new Rect(660,20,500,35),"强化晶石  "+MaterialCount("远征强化晶石")+"     装备碎片  "+MaterialCount("装备合成碎片"),18,navy,TextAnchor.MiddleRight);
  int section=EquipmentSection;
  string[] tabs={"装备","等级","技能","开花","专武","SP","更多"};
  int[] sections={0,6,5,2,3,4,-2};
  for(int i=0;i<tabs.Length;i++)if(EquipmentTab(new Rect(578+i*83,91,84,43),tabs[i],section==sections[i])){
   if(i==6)equipmentPageOverlay=4;
   else SetEquipmentSection(sections[i]);
  }

  var nameRect=new Rect(230,106,205,38);if(rosterSelected)UiTexture(nameRect,rosterSelected);else Fill(nameRect,sky);
  Type(nameRect,Skins[identity].name,23,Color.white);
  if(section==0||section==1||section==6)Type(new Rect(241,151,175,37),section==6?"Lv. "+((int?)member?["level"]??1):"RANK "+rank,28,new Color(.88f,.36f,.20f));
  else if(section==3||section==4)DrawUniqueMarker(new Rect(182,153,91,101),growth as JObject,section==4);

  if(animatedRigs.ContainsKey(Skins[identity].rig)){
   var rig=animatedRigs[Skins[identity].rig];var clip=rig.lookup["idle"];
   DrawRigFrame(rig,"idle",presentationMotion=="none"?0:(Now*10)%clip.count,new Vector2(325,447),205,true);
  }else if(heroes[identity])UiTexture(new Rect(205,223,190,230),heroes[identity],ScaleMode.ScaleToFit);
  if(section==0||section==1)for(int i=0;i<6;i++){
   int row=i%3;float x=i<3?(row==1?97:139):(row==1?467:426),y=166+row*126;
   string key=EquipmentSlotKeys[i];var load=equipmentLoadouts.FirstOrDefault(v=>v.character_id==character.character_id&&v.slot==key);
   var item=load==null?null:equipmentItems.FirstOrDefault(v=>v.item_id==load.item_id);
   var box=new Rect(x,y,86,100);
   if(i==equipmentPageSlot)Fill(new Rect(x-5,y-5,96,110),gold);
   EquipmentPageIcon(box,item,i,item==null);
   if(UiButton(box,GUIContent.none,GUIStyle.none)){SelectEquipmentPageSlot(i);SetEquipmentSection(0);}
  }
  if(EquipmentArrow(new Rect(28,345,55,66),false))ChangeEquipmentPageCharacter(-1);
  if(section==0||section==1){
   int count=equipmentLoadouts.Count(x=>x.character_id==character.character_id);
   var fill=equipmentFillPreviews?[character.character_id] as JArray;
   bool canFill=fill!=null&&fill.Count>0;
   if(section==0&&Tile(new Rect(244,470,190,58),rank>=4?"Rank 已满":"Rank 提升",true)){
    if(rank<4&&EquipmentSlotKeys.All(slot=>equipmentLoadouts.Any(x=>x.character_id==character.character_id&&x.slot==slot))&&EquipmentPreviewFor("equipmentRankUp")!=null)
     AskEquipment("晋升消耗六件装备，属性永久保留，六槽清空。","equipmentRankUp");
    else SetEquipmentSection(1);
   }
   var fillButton=section==0?new Rect(247,530,184,28):new Rect(244,470,190,58);
   if(Tile(fillButton,count>=6?"六槽已装备":canFill?"一键装备":"无可用装备",section==1,canChange&&canFill))
    AskEquipment("使用仓库空闲装备填入当前角色的空槽。","equipmentFillEmpty");
  }else if(section==2){
   int stars=(int?)growth?["star"]??1,maxStars=(int?)growth?["star_max"]??6;
   for(int i=0;i<maxStars;i++)Type(new Rect(159+i*48,472,48,48),i<stars?"★":"☆",35,i<stars?gold:sky);
  }
  if(section==6)DrawCharacterExperience(character.character_id);
  EquipmentSurface(new Rect(55,562,506,128),paper);FaceBox(new Rect(55,575,93,102),identity);
  if(UiButton(new Rect(55,575,93,102),new GUIContent("","角色详情"),GUIStyle.none)){characterDetailTab=0;equipmentPageOverlay=5;}
  string[] captions={"羁绊","Lv.","战力"};string[] values={"—",((int?)member?["level"]??1).ToString(),character.power.ToString("N0")};
  for(int i=0;i<3;i++){Fill(new Rect(158,573+i*35,87,29),sky);Type(new Rect(158,573+i*35,87,29),captions[i],18,Color.white);Type(new Rect(249,573+i*35,102,29),values[i],19,navy,TextAnchor.MiddleRight);}
  if(UiButton(new Rect(158,573,193,29),GUIContent.none,GUIStyle.none)){equipmentInfoTitle="角色羁绊";equipmentInfo="羁绊成长尚未开放。\n当前没有可读取的羁绊等级，不计入战力。\n\n角色星级、等级、装备与技能的成长已生效，可点头像查看实际属性。";}
  Fill(new Rect(369,571,172,23),sky);Type(new Rect(369,571,172,23),"RANK "+rank+"  "+new string('★',Mathf.Clamp((int?)growth?["star"]??1,1,6)),15,Color.white);
  if(Tile(new Rect(17,166,76,41),"详情")){characterDetailTab=0;equipmentPageOverlay=5;}
  if(Tile(new Rect(367,594,177,62),"综合强化",true))OpenAutoGrowth();
  if(section==0)DrawEquipmentPageDetail(character,canChange);
  else DrawGrowthPageDetail(character,growth as JObject,section,canChange);
  if(EquipmentArrow(new Rect(1125,345,55,66),true))ChangeEquipmentPageCharacter(1);
  Dock();GUI.enabled=outer&&pendingEquipmentCommand==null;
  if(equipmentPageOverlay!=0)DrawEquipmentPageOverlay(canChange);
  if(equipmentInfo!=null)DrawEquipmentPageInfo();
  GUI.enabled=outer;
  if(pendingEquipmentCommand!=null&&!busy)DrawEquipmentRecovery();
 }
 void DrawEquipmentRecovery(){
  Fill(new Rect(0,0,1200,800),new Color(.025f,.045f,.09f,.68f));
  EquipmentSurface(new Rect(244,255,712,284),paper);
  EquipmentRibbon(new Rect(252,263,696,48));
  Type(new Rect(263,263,674,48),equipmentRequestRejected?"操作未通过":"等待确认操作结果",26,Color.white);
  Type(new Rect(274,323,652,42),PowerOperationName(pendingEquipmentCommand),22,navy);
  Type(new Rect(274,371,652,46),equipmentActionFailure??"请核对刚才的操作。",17,navy);
  if(equipmentRequestRejected&&Tile(new Rect(279,451,310,56),"刷新装备状态"))
   StartCoroutine(RefreshRejectedEquipment());
  if(Tile(new Rect(609,451,313,56),"重试原操作",true))StartCoroutine(SendEquipmentCommand());
 }
 void DrawEquipmentPageDetail(EquipmentCharacter character,bool canChange){
  EquipmentSurface(new Rect(582,145,592,545),paper);
  if(equipmentItems.Length==0){Type(new Rect(610,220,530,200),"暂无装备资料",24,navy);return;}
  var selected=equipmentItems[Mathf.Clamp(equipmentSelection,0,equipmentItems.Length-1)];
  string key=EquipmentSlotKeys[equipmentPageSlot];
  var load=equipmentLoadouts.FirstOrDefault(x=>x.character_id==character.character_id&&x.slot==key);
  bool worn=load!=null&&load.item_id==selected.item_id;
  Type(new Rect(608,162,385,38),selected.name,25,navy,TextAnchor.MiddleLeft);
  if(Tile(new Rect(1000,162,147,35),"选择装备")){equipmentPageOverlay=1;equipmentPageScroll=Vector2.zero;}
  Fill(new Rect(609,207,535,1),new Color(.70f,.78f,.85f));
  EquipmentPageIcon(new Rect(818,228,116,125),selected,equipmentPageSlot);
  Type(new Rect(735,357,280,27),(worn?"当前槽已装备":"空闲 ×"+selected.available)+"  ·  强化 Lv."+selected.level,17,sky);
  Type(new Rect(610,396,525,30),"◆ 装备属性",21,navy,TextAnchor.MiddleLeft);
  var b=selected.bonuses;var b5=selected.bonuses5;
  string[] names=b5==null?new[]{"生命",CharacterAttackLabel(character),"防御"}:new[]{"生命",CharacterAttackLabel(character),"物理防御","魔法防御"};
  int[] values=b5==null?new[]{b.max_hp,b.attack,b.defense}:new[]{b.max_hp,b.attack,b5.def_phys,b5.def_magic};
  for(int i=0;i<names.Length;i++){
   float x=610+(i%2)*269,y=432+(i/2)*34;
   Fill(new Rect(x,y,146,28),sky);Type(new Rect(x+5,y,136,28),names[i],17,Color.white,TextAnchor.MiddleLeft);
   Type(new Rect(x+150,y,100,28),values[i].ToString(),20,navy,TextAnchor.MiddleRight);
  }
  string status=notice!=""?notice:worn?"当前装备已穿戴，可查看强化或更换。":selected.available>0?"可装备至"+EquipmentSlotName(key)+(equipmentPageSlot/3+1):"没有空闲装备，请查看入手方法。";
  Type(new Rect(610,546,535,38),status,18,notice!=""||(!worn&&selected.available==0)?rose:sky);
  if(Tile(new Rect(610,604,250,58),"入手方法"))OpenEquipmentRecipe();
  if(Tile(new Rect(884,604,262,58),worn?"查看装备强化":"装备",true,worn||(canChange&&selected.available>0))){
   if(worn)equipmentPageOverlay=3;else AskEquipmentPageEquip(selected,key,load);
  }
 }
 void AskEquipmentPageEquip(EquipmentDrop selected,string key,EquipmentLoadout old){
  var returned=old==null?null:equipmentItems.FirstOrDefault(item=>item.item_id==old.item_id);
  var prior=returned?.bonuses??new EquipmentStats();
  string attack=CharacterAttackLabel(equipmentCharacters[equipmentCharacter]);
  string inventory=old==null?"原槽位为空，空闲库存消耗「"+selected.name+"」×1。":
   "「"+(returned?.name??old.item_id)+"」×1 返回空闲库存。";
  AskEquipment("穿戴「"+selected.name+"」至"+EquipmentSlotName(key)+(key.EndsWith("2")?2:1)+"\n属性变化：生命 "+(selected.bonuses.max_hp-prior.max_hp).ToString("+0;-0;0")+" / "+attack+" "+(selected.bonuses.attack-prior.attack).ToString("+0;-0;0")+" / 防御 "+(selected.bonuses.defense-prior.defense).ToString("+0;-0;0")+"\n"+inventory+"\n下一场战斗生效。","equipmentEquip",selected.item_id,key);
 }
 void DrawEquipmentPageOverlay(bool canChange){
  if(equipmentPageOverlay==2){DrawEquipmentRecipe(canChange);return;}
  if(equipmentPageOverlay==5){DrawCharacterDetailPage();return;}
  if(equipmentPageOverlay==6){DrawAutoGrowth();return;}
  if(equipmentPageOverlay==7){DrawFutureRankChoices();return;}
  if(equipmentPageOverlay==8){DrawNextRankSummary();return;}
  if(equipmentPageOverlay==9){DrawGrowthSources();return;}
  bool outer=GUI.enabled;GUI.enabled=outer&&!busy&&equipmentConfirm==null;
  Fill(new Rect(0,0,1200,800),new Color(.02f,.04f,.09f,.70f));EquipmentSurface(new Rect(190,100,820,595),paper);
  string heading=equipmentPageOverlay==1?"选择装备 · "+EquipmentSlotName(EquipmentSlotKeys[equipmentPageSlot]):equipmentPageOverlay==2?"装备入手方法":equipmentPageOverlay==3?"装备强化":"养成功能";
  EquipmentRibbon(new Rect(198,108,804,53));Type(new Rect(215,112,770,44),heading,27,Color.white);
  var selected=equipmentItems[Mathf.Clamp(equipmentSelection,0,equipmentItems.Length-1)];
  if(equipmentPageOverlay==1){
   var list=equipmentItems.Select((item,index)=>new{item,index}).Where(x=>x.item.slot==EquipmentPageType()).ToArray();
   Type(new Rect(220,174,760,30),"选择只切换详情，确认装备后才会消耗库存。",18,sky);
   equipmentPageScroll=GUI.BeginScrollView(new Rect(218,216,764,373),equipmentPageScroll,new Rect(0,0,738,Mathf.Max(370,list.Length*76)));
   inRecordList=true;
   for(int i=0;i<list.Length;i++){
    var item=list[i].item;float y=i*76;
    if(Tile(new Rect(3,y,722,69),"",list[i].index==equipmentSelection)){equipmentSelection=list[i].index;equipmentPageOverlay=0;}
    EquipmentPageIcon(new Rect(15,y+7,55,55),item,equipmentPageSlot);
    Type(new Rect(83,y+5,420,30),item.name+"  ·  品级 "+item.rank,21,navy,TextAnchor.MiddleLeft);
    Type(new Rect(83,y+36,420,26),StatText(item.bonuses),15,sky,TextAnchor.MiddleLeft);
    Type(new Rect(510,y+10,200,46),"空闲 "+item.available+" / 持有 "+item.owned,17,navy);
   }
   inRecordList=false;GUI.EndScrollView();
  }else if(equipmentPageOverlay==3){
   var pv=equipmentUpgradePreviews?[selected.item_id] as JObject;int cost=0;
   if(pv?["cost"] is JObject costs)foreach(var kv in costs)cost=(int?)kv.Value??0;
   EquipmentPageIcon(new Rect(230,188,110,120),selected,equipmentPageSlot);
   Type(new Rect(365,195,595,45),selected.name+"   Lv."+selected.level+" / "+selected.upgrade_max,26,navy,TextAnchor.MiddleLeft);
   int owned=MaterialCount("远征强化晶石");
   bool atMax=selected.level>=selected.upgrade_max;
   string reason=atMax?"已达强化上限":pv==null?"强化预览暂不可用":owned<cost?"缺少强化晶石 "+(cost-owned):"强化 +1";
   Type(new Rect(365,251,595,50),"强化晶石：持有 "+owned+" / 需要 "+(pv==null?"—":cost.ToString()),21,owned<cost?rose:sky,TextAnchor.MiddleLeft);
   if(Tile(new Rect(230,346,730,59),reason,true,canChange&&pv!=null&&selected.owned>0&&!atMax&&owned>=cost)){equipmentPageOverlay=0;AskEquipment("消耗强化晶石 "+cost+"，将「"+selected.name+"」强化至 Lv."+(selected.level+1)+"。","equipmentUpgrade",selected.item_id);}
   DrawEquipmentPageBatch(new Rect(230,427,730,59),canChange);
   if(Tile(new Rect(230,508,730,48),"卸下当前槽装备",false,canChange)){equipmentPageOverlay=0;AskEquipment("卸下当前槽装备并返回空闲库存。","equipmentUnequip",null,EquipmentSlotKeys[equipmentPageSlot]);}
  }else{
   if(Tile(new Rect(230,202,730,62),"材料账本")){equipmentPageOverlay=0;equipmentLedgerPage=true;}
   if(Tile(new Rect(230,286,730,62),"旅团活动")){equipmentPageOverlay=0;equipmentActivityPage=true;}
   DrawEquipmentPageBatch(new Rect(230,370,730,62),canChange);
   if(pendingEquipmentCommand!=null&&Tile(new Rect(230,454,730,62),"重试原操作",true,!busy)){equipmentPageOverlay=0;StartCoroutine(SendEquipmentCommand());}
  }
  if(Tile(new Rect(425,620,350,49),"取消 / 返回"))equipmentPageOverlay=0;
  GUI.enabled=outer;
 }
 void DrawEquipmentPageBatch(Rect rect,bool canChange){
  var pv=EquipmentPreviewFor("equipmentBatchUpgrade");int cost=0;string text="暂无可强化装备";
  if(pv?["cost"] is JObject costs)foreach(var kv in costs){cost=(int?)kv.Value??0;text=kv.Key+" "+kv.Value;}
  if(Tile(rect,"批量强化 · "+text,true,canChange&&pv!=null&&MaterialCount("远征强化晶石")>=cost)){equipmentPageOverlay=0;AskEquipment("当前角色已穿戴装备各强化 1 级。\n消耗："+text+"。材料不足时整单不执行。","equipmentBatchUpgrade");}
 }
 void DrawEquipmentPageInfo(){
  bool outer=GUI.enabled;GUI.enabled=outer&&!busy&&pendingEquipmentCommand==null;
  Fill(new Rect(0,0,1200,800),new Color(0,0,0,.65f));EquipmentSurface(new Rect(240,165,720,440),paper);
  Type(new Rect(270,183,660,52),equipmentInfoTitle,28,navy);
  Type(new Rect(290,255,620,225),equipmentInfo,20,navy,TextAnchor.UpperLeft);
  if(equipmentInfoTitle=="综合强化完成"||equipmentInfoTitle.StartsWith("等级强化")||equipmentInfoTitle=="角色羁绊"||equipmentInfoTitle.EndsWith(" · 技能详情")){
   if(Tile(new Rect(425,500,350,56),"返回角色强化",true))equipmentInfo=null;
  }else{
   if(Tile(new Rect(290,500,300,56),"前往冒险关卡",true)){equipmentInfo=null;equipmentOpen=false;labyrinthOpen=false;Visit("冒险");}
   if(Tile(new Rect(640,500,250,56),"关闭"))equipmentInfo=null;
  }
  GUI.enabled=outer;
 }
}
