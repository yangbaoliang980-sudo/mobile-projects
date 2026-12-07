using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 enum RosterPanel { None, Sort, Filter }
 // 战力为默认排序（蓝图 §4：默认战力降序，去掉阵位排序的优先地位）。
 enum OrderKey { Power, Position, Level, Health, Attack, Defense, Support, Name, Experience, Rank, Star, PhysicalAttack, MagicAttack, Favorite }
 static readonly string[] orderLabels={"战力","站位","等级","HP","攻击","防御","支援","姓名","累计经验","RANK","★数量","物理攻击","魔法攻击","我的收藏"};
 static readonly OrderKey[] visibleOrders={OrderKey.Level,OrderKey.Power,OrderKey.Rank,OrderKey.Star,OrderKey.PhysicalAttack,OrderKey.MagicAttack,OrderKey.Defense,OrderKey.Health,OrderKey.Name,OrderKey.Favorite,OrderKey.Position,OrderKey.Experience};
 static readonly string[] statOrderKeys={"max_hp","attack","defense","support"};
 static readonly string[] actionLabels={"近身接敌","留位施法","剑斩","枪刺","法术弹道","拳击"};
 static readonly int[] actionBits={1|4,1|8,2|16,1|32};
 static readonly StringComparer nameOrder=StringComparer.Create(CultureInfo.GetCultureInfo("zh-CN"),false);
 struct QueryFilter {public int reach,weapons,actions,growth,favorites,slot,position;public bool any;}
 RosterPanel queryPanel;
 OrderKey orderKey=OrderKey.Power,editOrder=OrderKey.Power;
 bool highFirst=true,editHigh=true,skillPage;
 bool professionPage;
 Vector2 queryScroll;
 static int RosterPosition(int k){return k==0||k==3||k==5?1:k==1?2:3;}
 int editRole,editStatus;
 // 状态筛选（全部 / 可升级 / 有空装备槽 / 已编队）——全部基于后端真实字段，不产生假角标。
 int rosterStatus,rosterAffinity,formationAffinity;
 static readonly string[] statusLabels={"全部","可升级","有空槽","已编队"};
 static readonly string[] affinityLabels={"全部","火","水","風","光","闇"};
 QueryFilter applied,draft;
 Texture2D queryOn,queryOff,queryCheck;
 void LoadQueryArt(){
  queryOn=ContentTexture("RosterQuery/radio-on");
  queryOff=ContentTexture("RosterQuery/radio-off");
  queryCheck=ContentTexture("RosterQuery/check-off");
 }
 bool IsPinned(JToken member){
  var pins=view?["roster_pins"] as JArray;
  return pins!=null && pins.Values<string>().Contains((string)member["character_id"]);
 }
 int QueryNumber(JToken m,OrderKey key){
  if(key==OrderKey.Rank)return (int?)equipmentGrowth?[(string)m["character_id"]]?["rank"]??1;
  if(key==OrderKey.Star)return RosterStar(m);
  if(key==OrderKey.Favorite)return IsPinned(m)?1:0;
  if(key==OrderKey.Position)return RosterPosition(HeroIndex(m));
  if(key==OrderKey.PhysicalAttack||key==OrderKey.MagicAttack)return (int?)m["combat_stats"]?[key==OrderKey.PhysicalAttack?"atk_phys":"atk_magic"]??0;
  if(key==OrderKey.Power)return CharacterPower(m);
  if(key>=OrderKey.Health && key<=OrderKey.Support){string stat=statOrderKeys[(int)key-(int)OrderKey.Health];return (int)(m["combat_stats"]?[stat]??m["stats"][stat]);}
  if(key==OrderKey.Experience)return (int?)view["nav"]["upgrades"][(string)m["character_id"]]["xp_total"]??0;
  return key==OrderKey.Level?(int)m["level"]:(int)m["slot"];
 }
 string OrderValue(JToken m){
  if(orderKey==OrderKey.Name)return heroNames[HeroIndex(m)];
  if(orderKey==OrderKey.Position)return "Lv."+m["level"];
  if(orderKey==OrderKey.Power)return "战力 "+CharacterPower(m).ToString("N0");
  return orderLabels[(int)orderKey]+" "+QueryNumber(m,orderKey);
 }
 // 该角色当前装备件数（6 槽满装=6）。equipmentLoadouts 由 equipmentInventory 接口提供。
 int WornCount(JToken m){
  string id=(string)m["character_id"];
  if(equipmentLoadouts==null)return -1;
  return equipmentLoadouts.Count(x=>x.character_id==id);
 }
 // 真实状态：是否可升级、是否有空槽、是否已编队。
 bool StatusMatch(JToken m){
  if(rosterStatus==0)return true;
  if(rosterStatus==1)return EligibleForTraining(m,1);
  if(rosterStatus==2){int worn=WornCount(m);return worn>=0&&worn<6;}
  if(rosterStatus==3)return (int?)m["slot"]>=0;
  return true;
 }
 bool CanTrain(JToken m){return EligibleForTraining(m,1);}
 bool HasEmptySlot(JToken m){int worn=WornCount(m);return worn>=0&&worn<6;}
 bool CanRaiseSkill(JToken m){
  if(equipmentGrowth==null||equipmentCharacters==null)return false;
  string id=(string)m["character_id"];var g=equipmentGrowth[id];if(g==null)return false;
  int rank=(int?)g["rank"]??1,cap=rank*5;var s=g["skills"];if(s==null)return false;
  foreach(var key in new[]{"ub","skill1","skill2"})if(((int?)s[key]??1)<cap)return true;
  return false;
 }
 bool EligibleForTraining(JToken m,int mode){
  var id=(string)m["character_id"];var up=view["nav"]["upgrades"][id];
  var next=view["learning_view"]["previews"][id]["after"];
  bool capped=next==null||next.Type==JTokenType.Null;
  if(mode==2)return capped;
  return !capped && up.Value<bool>("eligible") && (int)view["economy"]["balance"]>=up.Value<int>("amount");
 }
 bool QueryMatch(JToken m,QueryFilter f){
  int k=HeroIndex(m);
  if(f.position!=0&&f.position!=RosterPosition(k))return false;
  if(roleFilter!=0&&RoleIndex(k)!=roleFilter-1 || f.slot!=0&&f.slot!=(int)m["slot"]+1)return false;
  if(f.reach!=0 && (f.reach==2)!=(WeaponKind(k)==2))return false;
  if(f.weapons!=0 && (f.weapons&(1<<WeaponKind(k)))==0)return false;
  if(f.favorites!=0 && (f.favorites==1)!=IsPinned(m))return false;
  if(f.growth!=0 && !EligibleForTraining(m,f.growth))return false;
  int bits=actionBits[Math.Min(3,WeaponKind(k))],matched=f.actions&bits;
  return f.actions==0||(f.any?matched!=0:matched==f.actions);
 }
 bool RosterQueryMatch(JToken member,QueryFilter filter){
  return QueryMatch(member,filter)&&StatusMatch(member)&&AffinityMatches(member,rosterAffinity);
 }
 IEnumerable<JToken> QueryResults(IEnumerable<JToken> members){
  var f=applied;f.slot=rosterSlot;
  var shown=members.Where(m=>RosterQueryMatch(m,f));
  var key=orderKey==OrderKey.Position&&sortByLevel?OrderKey.Level:orderKey;
  IOrderedEnumerable<JToken> ordered;
  if(key==OrderKey.Name)ordered=highFirst?shown.OrderByDescending(m=>heroNames[HeroIndex(m)],nameOrder):shown.OrderBy(m=>heroNames[HeroIndex(m)],nameOrder);
  else ordered=highFirst?shown.OrderByDescending(m=>QueryNumber(m,key)):shown.OrderBy(m=>QueryNumber(m,key));
  return ordered.ThenBy(m=>HeroIndex(m));
 }
 void OpenQuery(RosterPanel panel){
  editOrder=orderKey;editHigh=highFirst;draft=applied;draft.slot=rosterSlot;editRole=roleFilter;editStatus=rosterStatus;skillPage=false;professionPage=false;queryScroll=Vector2.zero;queryPanel=panel;
 }
 void ApplyQuery(){
  if(queryPanel==RosterPanel.Sort){orderKey=editOrder;highFirst=editHigh;sortByLevel=orderKey==OrderKey.Level;rosterScroll=Vector2.zero;}
  if(queryPanel==RosterPanel.Filter){applied=draft;rosterSlot=draft.slot;roleFilter=editRole;rosterStatus=editStatus;rosterScroll=Vector2.zero;}
  queryPanel=RosterPanel.None;
 }
 void QueryHeading(float y,string caption){
  Type(new Rect(62,y,1080,30),"◆  "+caption,21,navy,TextAnchor.MiddleLeft);
  Fill(new Rect(58,y+32,1083,1),sky);
 }
 bool QueryChoice(Rect r,string text,bool on,bool multi=false){
  bool available=GUI.enabled&&!busy;
  bool hovered=available&&r.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  if(on||hovered){
   var surface=pressed?new Color(.72f,.82f,.91f):hovered?new Color(.84f,.91f,.97f):new Color(.89f,.94f,.98f);
   if(!available)surface=new Color(.91f,.92f,.93f);
   Fill(new Rect(r.x-5,r.y+3,r.width+5,r.height-6),surface);
   if(on)Fill(new Rect(r.x-5,r.y+8,3,r.height-16),available?sky:new Color(.55f,.60f,.65f));
  }
  var tint=GUI.color;
  GUI.color=tint*(available?Color.white:new Color(.70f,.72f,.76f,.82f));
  var glyph=multi&&!on?queryCheck:on?queryOn:queryOff;
  if(glyph)UiTexture(new Rect(r.x,r.center.y-20,40,40),glyph,ScaleMode.ScaleToFit);
  Type(new Rect(r.x+47,r.y,r.width-48,r.height),text,19,navy,TextAnchor.MiddleLeft);
  GUI.color=tint;
  return available&&UiButton(r,GUIContent.none,GUIStyle.none);
 }
 int QueryGroup(float y,string title,string[] values,int choice){
  QueryHeading(y,title);
  float width=Mathf.Min(222,1074f/values.Length);
  for(int i=0;i<values.Length;i++)if(QueryChoice(new Rect(63+i*width,y+36,width-11,47),values[i],choice==i))choice=i;
  return choice;
 }
 int QueryMulti(float y,string title,string[] labels,int mask){
  QueryHeading(y,title);
  for(int i=0;i<labels.Length;i++)if(QueryChoice(new Rect(64+(i%4)*268,y+42+(i/4)*58,253,52),labels[i],(mask&(1<<i))!=0,true))mask^=1<<i;
  return mask;
 }
 static readonly string[] reachNames={"全部","实体出手","法术出手"},weaponNames={"长剑","长枪","法杖","拳套"},favNames={"全部","仅收藏","仅未收藏"},growthNames={"全部","当前可强化","已达上限"},slotNames={"全部","第 1 位","第 2 位","第 3 位","第 4 位","第 5 位"};
 void DrawQueryPanel(){
  if(queryPanel==RosterPanel.None)return;
  Fill(new Rect(0,0,1200,800),new Color(.06f,.08f,.16f,.67f));
  EquipmentSurface(new Rect(55,40,1090,722),paper);
  EquipmentRibbon(new Rect(59,44,1082,47));
  Type(new Rect(60,44,1080,47),queryPanel==RosterPanel.Sort?"排序":"筛选设置",28,Color.white);
  if(queryPanel==RosterPanel.Sort){
   QueryHeading(111,"排列方向");
   if(QueryChoice(new Rect(91,157,250,67),"从高到低",editHigh))editHigh=true;
   if(QueryChoice(new Rect(355,157,250,67),"从低到高",!editHigh))editHigh=false;
   QueryHeading(251,"显示顺序");
   for(int i=0;i<visibleOrders.Length;i++){
    var key=visibleOrders[i];
    if(QueryChoice(new Rect(91+(i%4)*263,300+(i/4)*87,246,66),orderLabels[(int)key],editOrder==key))editOrder=key;
   }
  }else{
   if(RosterControl(new Rect(75,104,340,46),"基本设置",!professionPage)){professionPage=false;queryScroll=Vector2.zero;}
   if(RosterControl(new Rect(415,104,340,46),"培养与收藏",professionPage)){professionPage=true;queryScroll=Vector2.zero;}
   if(RosterControl(new Rect(898,104,230,46),"重置筛选",false)){draft=new QueryFilter();editRole=editStatus=0;queryScroll=Vector2.zero;}
   // Fixed footer, scrollable conditions; count is the exact same predicate as the list.
   inRecordList=true;var previous=GUI.skin;GUI.skin=RosterScrollSkin();
   queryScroll=GUI.BeginScrollView(new Rect(75,163,1056,486),queryScroll,new Rect(0,0,1035,professionPage?480:590),false,false,GUIStyle.none,GUI.skin.verticalScrollbar);
   if(!professionPage){
    RosterFilterHeading(0,"攻击属性");
    string[] attack={"全部","物理","魔法"};
    for(int i=0;i<3;i++)if(QueryChoice(new Rect(12+i*265,41,250,65),attack[i],draft.reach==i))draft.reach=i;
    RosterFilterHeading(135,"职业");
    for(int i=0;i<rosterRoles.Length;i++)if(QueryChoice(new Rect(12+i*255,177,242,65),rosterRoles[i],editRole==i))editRole=i;
    RosterFilterHeading(270,"站位");
    string[] positions={"全部","前卫","中卫","后卫"};
    for(int i=0;i<4;i++)if(QueryChoice(new Rect(12+i*255,312,242,65),positions[i],draft.position==i))draft.position=i;
    RosterFilterHeading(405,"武器（可多选）");
    for(int i=0;i<weaponNames.Length;i++)if(QueryChoice(new Rect(12+i*255,447,242,65),weaponNames[i],(draft.weapons&(1<<i))!=0,true))draft.weapons^=1<<i;
   }else{
    RosterFilterHeading(0,"培养状态");
    for(int i=0;i<statusLabels.Length;i++)if(QueryChoice(new Rect(12+i*255,42,242,65),statusLabels[i],editStatus==i))editStatus=i;
    RosterFilterHeading(135,"我的收藏");
    for(int i=0;i<favNames.Length;i++)if(QueryChoice(new Rect(12+i*265,177,250,65),favNames[i],draft.favorites==i))draft.favorites=i;
    RosterFilterHeading(270,"等级成长");
    for(int i=0;i<growthNames.Length;i++)if(QueryChoice(new Rect(12+i*265,312,250,65),growthNames[i],draft.growth==i))draft.growth=i;
   }
   GUI.EndScrollView();GUI.skin=previous;inRecordList=false;
   int savedRole=roleFilter,savedStatus=rosterStatus;roleFilter=editRole;rosterStatus=editStatus;
   Type(new Rect(75,679,250,61),"符合条件  "+Roster().Count(m=>RosterQueryMatch(m,draft))+" 人",21,sky,TextAnchor.MiddleLeft);
   roleFilter=savedRole;rosterStatus=savedStatus;
  }
  if(Tile(new Rect(347,674,248,63),"取消"))queryPanel=RosterPanel.None;
  if(Tile(new Rect(611,674,249,63),"确定",true))ApplyQuery();
 }
 void RosterFilterHeading(float y,string title){
  Type(new Rect(12,y,1010,32),"◆ "+title,22,navy,TextAnchor.MiddleLeft);
  Fill(new Rect(12,y+35,1010,1),sky);
 }
}
