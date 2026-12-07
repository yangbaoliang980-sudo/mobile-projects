using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 bool duelMenuOpen,duelLogDamageOnly;
 JObject duelBoardInspect;
 JToken duelInspectedUnit;
 int duelInspectedHand=-1;
 bool duelInspectRules;
 Vector2 duelInspectScroll;
 GUIStyle duelInspectText;
 JArray duelLastImpact;
 int duelLogPage;
 static readonly Rect DuelBonusControl=new Rect(1013,456,148,34);
 enum DuelZone { Closed, Deck, Hand, Grave }
 DuelZone duelZone;
 bool duelZoneOwn;
 int duelZonePage;
 string duelZoneCard;

 bool DuelZoneOpen=>duelZone!=DuelZone.Closed;

 Rect DuelOurEvolutionChip(bool enhanced){
  float center=DuelOurLeader.center.x;
  return enhanced?new Rect(center+15,570,82,37):new Rect(center-128,570,86,37);
 }

 bool DuelBonusVisible=>(string)DuelMatch?["phase"]=="battle"&&
  ((bool?)duelState["bonusAvailable"]==true||(bool?)duelState["bonusCancelable"]==true);

 void DrawDuelLeader(Rect r,JObject side,bool yours,bool target,string title=null){
  Color accent=target?DuelAttackColor:yours?DuelTeal:DuelGold;
  DuelCardRim(r,accent,new Color(.027f,.065f,.084f,.98f),yours?22:20);
  string name=title??(yours?"你 · 执卷者":(string)DuelMatch["opponent"]);
  string packName=(string)DuelMatch?[yours?"deck_name":"opponent_deck"];
  var pack=DuelRows(duelPacks).FirstOrDefault(entry=>(string)entry["name"]==packName);
  string portraitKey=(string)DuelRows(pack?["key_cards"]).LastOrDefault()??"";
  var portrait=DuelCard(portraitKey);
  float inset=DuelViewWidth(6);
  if(portrait!=null)DrawDuelArtwork(new Rect(r.x+inset,r.y+6,r.width-2*inset,r.height-15),portrait);
  var nameplate=new Rect(r.x+inset,r.yMax-34,r.width-2*inset,27);
  DuelRounded(nameplate,new Color(.025f,.055f,.082f,.87f),7);
  DuelLabel(nameplate,name,16,DuelText,TextAnchor.MiddleCenter);
  var health=DuelLeaderHealth(r);
  DuelCardRim(health,accent,new Color(.35f,.085f,.135f),12);
  int hp=DuelPreImpactHp("leader",yours)??(int)side["hp"];
  DuelLabel(health,hp.ToString(),28,DuelText,TextAnchor.MiddleCenter);
  Fill(new Rect(r.x+9,r.yMax-7,(r.width-18)*Mathf.Clamp01(hp/20f),3),accent);
  int shield=(int?)(DuelPreImpactSeat(yours)?["shield"]??side["shield"])??0;
  var stats=yours?new Rect(370,711,101,55):new Rect(764,45,129,75);
  DuelRounded(stats,new Color(.019f,.042f,.058f,.72f),8);
  bool linked=object.ReferenceEquals(side,yours?DuelPlayer:DuelOpponent);
  DrawDuelZoneLink(new Rect(stats.x+6,stats.y+4,stats.width-12,21),side,yours,DuelZone.Deck,linked);
  DrawDuelZoneLink(new Rect(stats.x+6,stats.y+26,stats.width-12,21),side,yours,yours?DuelZone.Grave:DuelZone.Hand,linked);
  if(!yours)
   DrawDuelZoneLink(new Rect(stats.x+6,stats.y+48,stats.width-12,21),side,yours,DuelZone.Grave,linked);
  if(shield>0)DrawDuelShieldBadge(stats,yours,shield);
 }

 static string DuelZoneLabel(DuelZone zone)=>zone==DuelZone.Deck?"牌库":zone==DuelZone.Hand?"手牌":"墓场";

 static int DuelZoneCount(JObject side,DuelZone zone)=>
  (int?)side?[zone==DuelZone.Deck?"deckCount":zone==DuelZone.Hand?"handCount":"graveCount"]??0;

 void DrawDuelZoneLink(Rect r,JObject side,bool yours,DuelZone zone,bool linked){
  bool enabled=linked&&GUI.enabled&&!duelLoading&&!DuelSyncLocked&&!duelBoardHeld;
  bool hover=enabled&&r.Contains(Event.current.mousePosition);
  if(hover)DuelRounded(r,new Color(.085f,.165f,.202f),4);
  DuelLabel(new Rect(r.x+4,r.y,r.width-8,r.height),DuelZoneLabel(zone)+"  "+DuelZoneCount(side,zone),13,
   hover?DuelTeal:DuelText);
  if(linked)DuelLabel(new Rect(r.xMax-18,r.y,15,r.height),">",12,DuelTeal,TextAnchor.MiddleRight);
  if(enabled&&GUI.Button(r,GUIContent.none,GUIStyle.none)){
   ResetDuelBoardInput();
   SetDuelZone(zone,yours);
  }
 }

 void SetDuelZone(DuelZone zone,bool own){
  duelZone=zone;
  duelZoneOwn=own;
  duelZonePage=0;
  duelZoneCard=null;
 }

 void CloseDuelZones()=>SetDuelZone(DuelZone.Closed,true);

 void DrawDuelZones(){
  var side=duelZoneOwn?DuelPlayer:DuelOpponent;
  if(side==null){
   CloseDuelZones();
   return;
  }
  Fill(DuelTable,new Color(.010f,.027f,.047f,.84f));
  DuelFrame(new Rect(206,132,788,555),DuelEdge,DuelGlass);
  DuelLabel(new Rect(233,152,330,42),"牌库与对战区域",25,DuelText);
  if(DuelBoardAction(new Rect(746,157,103,32),"我方",duelZoneOwn?DuelTeal:DuelMuted,true,14))
   SetDuelZone(duelZone,true);
  if(DuelBoardAction(new Rect(859,157,103,32),"对手",duelZoneOwn?DuelMuted:DuelTeal,true,14))
   SetDuelZone(duelZone,false);
  side=duelZoneOwn?DuelPlayer:DuelOpponent;
  var tabs=new[]{DuelZone.Deck,DuelZone.Hand,DuelZone.Grave};
  for(int i=0;i<tabs.Length;i++){
   var zone=tabs[i];
   if(DuelBoardAction(new Rect(232+i*137,210,128,38),DuelZoneLabel(zone)+"  "+DuelZoneCount(side,zone),
      duelZone==zone?DuelTeal:DuelMuted,true,15))
    SetDuelZone(zone,duelZoneOwn);
  }
  if(DuelBoardAction(new Rect(821,626,143,37),"返回战场",DuelGold,true,15)){
   CloseDuelZones();
   return;
  }

  int total=DuelZoneCount(side,duelZone);
  var cards=duelZone==DuelZone.Grave?DuelRows(side["graveyard"]):
   duelZone==DuelZone.Hand&&duelZoneOwn?DuelRows(side["hand"]):null;
  if(cards==null){
   string explanation=duelZone==DuelZone.Deck
    ?"牌库剩余 "+total+" 张。抽牌前，剩余牌的内容和顺序保密。"
    :"对手手牌共 "+total+" 张。对手持有的具体卡牌保密。";
   DrawDuelPackParagraph(new Rect(235,284,687,66),explanation,18,DuelText);
   return;
  }
  int hidden=Mathf.Max(0,total-cards.Count);
  bool oldRecord=duelZone==DuelZone.Grave&&side["graveyard"]==null;
  bool complete=duelZone!=DuelZone.Grave||(bool?)side["graveyardComplete"]==true||
   ((bool?)side["graveyardComplete"]==null&&hidden==0&&!oldRecord);
  string summary=complete?"共 "+cards.Count+" 张":
   oldRecord?"该局只提供墓场数量："+total+" 张。":"已公开 "+cards.Count+" 张 · "+hidden+" 张未公开";
  DuelLabel(new Rect(235,258,713,27),summary,15,complete?DuelMuted:DuelGold);
  var entries=cards.Values<string>().Reverse().GroupBy(id=>id).ToArray();
  if(entries.Length==0){
   DrawDuelPackParagraph(new Rect(235,300,690,50),
    total==0?"这个区域目前为空。":"当前没有可查看的卡牌。",18,DuelText);
   return;
  }
  const int perPage=6;
  int pages=Mathf.CeilToInt(entries.Length/(float)perPage);
  duelZonePage=Mathf.Clamp(duelZonePage,0,pages-1);
  if(DuelBoardAction(new Rect(233,626,82,37),"上一页",DuelTeal,duelZonePage>0,14)){
   duelZonePage--;
   duelZoneCard=null;
  }
  if(DuelBoardAction(new Rect(324,626,82,37),"下一页",DuelTeal,duelZonePage+1<pages,14)){
   duelZonePage++;
   duelZoneCard=null;
  }
  DuelLabel(new Rect(421,626,105,37),(duelZonePage+1)+" / "+pages,14,DuelMuted);
  int first=duelZonePage*perPage;
  if(string.IsNullOrEmpty(duelZoneCard))duelZoneCard=entries[first].Key;
  for(int i=first;i<Mathf.Min(first+perPage,entries.Length);i++){
   var entry=entries[i];
   var card=DuelCard(entry.Key);
   string title=((string)card?["name"]??entry.Key)+"   ×"+entry.Count();
   if(DuelBoardAction(new Rect(233,290+(i-first)*52,292,45),title,
      duelZoneCard==entry.Key?DuelGold:DuelMuted,true,15))
    duelZoneCard=entry.Key;
  }
  var selected=DuelCard(duelZoneCard);
  if(selected==null)return;
  DuelRounded(new Rect(545,288,420,310),new Color(.028f,.077f,.103f,.97f),10);
  DrawDuelArtwork(new Rect(558,303,122,199),selected);
  DuelLabel(new Rect(695,303,253,35),(string)selected["name"],18,DuelText);
  DuelLabel(new Rect(695,342,253,24),(string)selected["price"]+" PP  ·  "+DuelCardTypeName(selected),14,DuelGold);
  DrawDuelPackParagraph(new Rect(695,374,253,205),(string)selected["description"],14,DuelText);
 }

 void DrawDuelShieldBadge(Rect stats,bool yours,int shield){
  var badge=new Rect(stats.x,yours?stats.y-32:stats.yMax+3,stats.width,25);
  bool inspect=badge.Contains(Event.current.mousePosition);
  DuelCardRim(badge,DuelTeal,inspect?new Color(.04f,.20f,.22f,.99f):new Color(.035f,.12f,.16f,.98f),7);
  DuelLabel(badge,"护盾  "+shield,14,DuelTeal,TextAnchor.MiddleCenter);
  if(inspect){
   var explanation=new Rect(badge.x-5,yours?badge.y-29:badge.yMax+3,186,25);
   DuelCardRim(explanation,DuelTeal,DuelGlass,7);
   DuelLabel(explanation,"可抵挡 "+shield+" 点主战者伤害",13,DuelText,TextAnchor.MiddleCenter);
  }
 }

 bool DuelBoardAction(Rect rect,string title,Color accent,bool available,int size){
  bool ready=available&&GUI.enabled&&!duelLoading&&!DuelSyncLocked;
  bool hovered=ready&&rect.Contains(Event.current.mousePosition);
  Color rim=ready?accent:new Color(accent.r,accent.g,accent.b,.38f);
  var body=ready?Color.Lerp(DuelGlass,accent,hovered?.37f:.21f):new Color(.037f,.071f,.090f,.78f);
  DuelPlate(rect,rim,body,10);
  DuelLabel(rect,title,size,ready?DuelText:DuelMuted,TextAnchor.MiddleCenter);
  return ready&&GUI.Button(rect,GUIContent.none,GUIStyle.none);
 }

 void DrawDuelTurnControls(string phase){
  DrawDuelEnergy(new Rect(1010,187,154,56),"对手 PP",DuelOpponent,DuelGold);
  bool result=phase=="result",battle=phase=="battle",opponent=phase=="opponent";
  string winner=(string)DuelMatch["result"];
  string round=result?(winner=="player"?"胜利":winner=="ai"?"落败":"平局"):"第 "+DuelMatch["turn"]+" 回合";
  var roundBadge=new Rect(1032,252,110,25);
  DuelRounded(roundBadge,new Color(.015f,.037f,.059f,.91f),9);
  DuelLabel(roundBadge,round,15,battle?DuelTeal:DuelText,TextAnchor.MiddleCenter);
  var primary=new Rect(1002,285,170,82);
#if UNITY_ANDROID
  bool padVisible=Application.isMobilePlatform&&!duelMenuOpen&&!duelShowLog&&!duelConfirmLeave&&
   duelMarketCard==null&&duelBoardInspect==null&&phase!="opening"&&duelSyncChoice==null;
  if(padVisible&&primary.Overlaps(DuelAccessibleRect()))
   primary=new Rect(1002,547,170,51);
#endif
  bool canAdvance=(battle||result)&&GUI.enabled&&!duelLoading&&!DuelSyncLocked;
  Color turnAccent=battle?(duelClock<=10?DuelAttackColor:DuelTeal):DuelGold;
  bool hover=canAdvance&&primary.Contains(Event.current.mousePosition);
  DuelRounded(primary,new Color(.011f,.030f,.054f,.95f),15);
  DuelRounded(new Rect(primary.x+12,primary.y+8,primary.width-24,primary.height-16),
   Color.Lerp(DuelGlass,turnAccent,hover?.34f:battle?.19f:.09f),11);
  float fullness=0;
  if(battle){
   float max=(int)DuelPlayer["turns"]>=((string)DuelMatch["first"]=="player"?5:4)?75:60;
   fullness=Mathf.Clamp01(duelClock/max);
   DuelLabel(new Rect(primary.x,primary.yMax-(primary.height>60?34:21),primary.width,17),
    Mathf.CeilToInt(duelClock)+" 秒",14,turnAccent,TextAnchor.MiddleCenter);
  }else if(opponent){
   string activity=duelLoading?"正在选择行动":DuelDrawInFlight()||Time.unscaledTime<duelTurnBannerUntil?
    "回合交接":Time.unscaledTime<duelNextMove?"行动结果":"准备行动";
   DuelLabel(new Rect(primary.x,primary.yMax-(primary.height>60?29:19),primary.width,16),
    activity,13,turnAccent,TextAnchor.MiddleCenter);
  }
  DrawDuelTurnPerimeter(primary,turnAccent,fullness);
  bool showDetail=battle||opponent;
  var title=new Rect(primary.x,primary.y+(showDetail?5:0),primary.width,showDetail?primary.height*.48f:primary.height);
  DuelLabel(title,result?"返回牌组":battle?"结束回合":phase=="opening"?"准备起手":"对手回合",
   22,canAdvance?DuelText:DuelMuted,TextAnchor.MiddleCenter);
  if(canAdvance&&GUI.Button(primary,GUIContent.none,GUIStyle.none))DuelSend(result?"leave":"end");

  DrawDuelEnergy(new Rect(1010,391,154,56),"我的 PP",DuelPlayer,DuelTeal);
  bool refund=(bool?)duelState["bonusCancelable"]==true;
  if(DuelBonusVisible&&DuelBoardAction(DuelBonusControl,
      refund?"收回额外 PP":"额外 PP +1",DuelGold,true,14)){
   DuelSend(refund?"cancelBonus":"bonus");
  }

  float enemy=DuelEnemyLeader.center.x;
  DrawDuelEvolutionChip(new Rect(enemy-139,110,77,34),DuelOpponent,false,false,false);
  DrawDuelEvolutionChip(new Rect(enemy+49,110,88,34),DuelOpponent,false,true,false);
  DrawDuelEvolutionChip(DuelOurEvolutionChip(false),DuelPlayer,true,false,battle);
  DrawDuelEvolutionChip(DuelOurEvolutionChip(true),DuelPlayer,true,true,battle);
 }

 void DrawDuelTurnPerimeter(Rect r,Color accent,float fullness){
  float left=r.x+3,right=r.xMax-3,top=r.y+3,bottom=r.yMax-3;
  float corner=Mathf.Min(12,r.height*.24f);
  var path=new[]{
   new Vector2(r.center.x,top),new Vector2(right-corner,top),new Vector2(right,top+corner),
   new Vector2(right,bottom-corner),new Vector2(right-corner,bottom),new Vector2(left+corner,bottom),
   new Vector2(left,bottom-corner),new Vector2(left,top+corner),new Vector2(left+corner,top),new Vector2(r.center.x,top)
  };
  float length=0;
  for(int i=1;i<path.Length;i++)length+=Vector2.Distance(path[i-1],path[i]);
  float activeLength=length*fullness;
  Color track=Color.Lerp(DuelGlass,accent,.39f);
  for(int i=1;i<path.Length;i++){
   var start=path[i-1];
   var end=path[i];
   float segment=Vector2.Distance(start,end);
   Stroke(start,end,3f,track);
   if(activeLength<=0)continue;
   Stroke(start,Vector2.Lerp(start,end,Mathf.Min(1,activeLength/segment)),3.6f,accent);
   activeLength-=segment;
  }
 }

 void DrawDuelEvolutionChip(Rect box,JObject side,bool own,bool enhanced,bool activeTurn){
  string action=enhanced?"super":"evolve";
  bool first=(string)DuelMatch["first"]==(own?"player":"ai");
  int unlock=(first?5:4)+(enhanced?2:0);
  int turns=(int?)side["turns"]??0;
  int points=(int?)side[enhanced?"sep":"ep"]??0;
  bool selected=own&&duelEvolution==action;
  bool ready=own&&activeTurn&&GUI.enabled&&!duelLoading&&!DuelSyncLocked&&
   (selected||DuelEvolutionOptions(action).Count>0);
  Color color=enhanced?DuelViolet:DuelGold;
  bool hover=ready&&box.Contains(Event.current.mousePosition);
  var fill=Color.Lerp(DuelGlass,color,selected?.36f:hover?.26f:.07f);
  DuelCardRim(box,ready||!own?color:Color.Lerp(DuelMuted,color,.45f),fill,8);
  DuelLabel(new Rect(box.x+5,box.y,25,box.height),points.ToString(),21,color,TextAnchor.MiddleCenter);
  var text=new Rect(box.x+31,box.y+2,box.width-34,16);
  DuelLabel(text,enhanced?"超进化":"进化",13,DuelText);
  var detail=new Rect(text.x,box.yMax-16,text.width,13);
  DuelLabel(detail,turns<unlock?unlock+" 回开启":selected?"取消选择":ready?"选择随从":"剩余点数",11,
   turns<unlock?DuelText:DuelMuted);
  if(ready&&GUI.Button(box,GUIContent.none,GUIStyle.none)){
   ResetDuelBoardInput();
   if(!selected)duelEvolution=action;
  }
 }

 void DrawDuelEnergy(Rect r,string label,JObject side,Color color){
  DuelCardRim(r,Color.Lerp(DuelEdge,color,.49f),new Color(.029f,.073f,.097f,.97f),10);
  DuelLabel(new Rect(r.x+10,r.y+5,66,26),label,14,color);
  DuelLabel(new Rect(r.x+74,r.y+4,r.width-84,27),side["pp"]+" / "+side["max_pp"],21,DuelText,TextAnchor.MiddleRight);
  int maximum=Mathf.Clamp((int)side["max_pp"],0,10),points=(int)side["pp"];
  float width=(r.width-20)/11f;
  for(int i=0;i<maximum;i++)
   DuelRounded(new Rect(r.x+10+i*width,r.yMax-16,width-3,7),i<points?color:new Color(.18f,.27f,.34f),3);
  if(points>maximum)
   DuelRounded(new Rect(r.x+10+maximum*width,r.yMax-16,width-3,7),DuelGold,3);
 }

 void DrawDuelMenu(string phase){
  DuelFrame(new Rect(25,160,246,261),DuelGold,DuelGlass);
  DuelLabel(new Rect(39,165,219,30),"对局菜单",19,DuelText);
  if(DuelButton(new Rect(39,205,218,37),"继续对战",true,15))duelMenuOpen=false;
  if(DuelButton(new Rect(39,254,218,37),"返回旅团，保留对局",true,15))ReturnFromCardDuel(phase=="battle");
  if(DuelButton(new Rect(39,303,218,37),phase=="result"?"返回牌组":"认输",true,15)){
   duelMenuOpen=false;
   if(phase=="result")DuelSend("leave");else duelConfirmLeave=true;
  }
  bool fast=DuelFastOpponent;
  if(DuelButton(new Rect(39,352,218,39),fast?"对手演出 · 快进":"对手演出 · 标准",true,15)){
   PlayerPrefs.SetInt(DuelFastOpponentKey,fast?0:1);
   PlayerPrefs.Save();
  }
 }

 void InspectDuelUnit(string id){
  var unit=DuelRows(DuelPlayer["board"]).Concat(DuelRows(DuelOpponent["board"])).FirstOrDefault(u=>(string)u["id"]==id);
  if(unit!=null)InspectDuelCard(DuelCard((string)unit["card"]),unit);
 }

 void InspectDuelCard(JObject card,JToken unit){
  if(card==null)return;
  ResetDuelBoardInput();
  duelBoardInspect=card;
  duelInspectedUnit=unit;
  duelInspectedHand=-1;
  duelInspectRules=false;
  duelInspectScroll=Vector2.zero;
 }

 void InspectDuelHand(int index){
  var hand=DuelRows(DuelPlayer?["hand"]);
  if(index<0||index>=hand.Count)return;
  var card=DuelCard((string)hand[index]);
  if(card==null)return;
  InspectDuelCard(card,null);
  duelInspectedHand=index;
 }

 void DrawDuelBoardDetails(){
  var card=duelBoardInspect;
  Fill(DuelTable,new Color(.012f,.026f,.045f,.78f));
  DuelFrame(new Rect(257,156,686,487),DuelGold,DuelGlass);
  DrawDuelArtwork(new Rect(280,182,225,428),card,true);
  DuelLabel(new Rect(528,180,381,52),(string)card["name"],28,DuelText);
  string stats=(string)card["kind"]=="unit"
   ?(duelInspectedUnit?["attack"]??card["attack"])+" 攻击 · "+(duelInspectedUnit?["hp"]??card["hp"])+" 生命"
   :DuelCardTypeName(card);
  string cost=duelInspectedUnit==null?card["price"]+" PP · ":"";
  DuelLabel(new Rect(530,231,381,31),cost+stats,17,DuelGold);
  bool hand=DuelInspectedHandIsCurrent(card);
  string status=hand?DuelHandStatus():duelInspectedUnit!=null?DuelFieldStatus(duelInspectedUnit):"";
  DuelLabel(new Rect(530,265,381,27),status,15,DuelTeal);
  if(DuelBoardAction(new Rect(530,302,132,33),"卡牌效果",duelInspectRules?DuelMuted:DuelGold,true,14)){
   duelInspectRules=false;
   duelInspectScroll=Vector2.zero;
  }
  if(DuelBoardAction(new Rect(670,302,132,33),"对战提示",duelInspectRules?DuelGold:DuelMuted,true,14)){
   duelInspectRules=true;
   duelInspectScroll=Vector2.zero;
  }
  if(duelInspectRules)
   DrawDuelDetailText(new Rect(530,349,381,146),DuelDetailRules(card,duelInspectedUnit,hand),15,DuelText);
  else
   DrawDuelDetailText(new Rect(530,349,381,146),(string)card["description"],16,DuelText);
  string unitId=(string)duelInspectedUnit?["id"];
  bool canEvolve=unitId!=null&&DuelEvolutionOptions("evolve").Values<string>().Contains(unitId);
  bool canSuper=unitId!=null&&DuelEvolutionOptions("super").Values<string>().Contains(unitId);
  if(canEvolve&&DuelButton(new Rect(529,512,175,39),"进化  +2/+2",true,15)){
   duelBoardInspect=null;DuelSend("evolve","unit",unitId);
  }
  if(canSuper&&DuelButton(new Rect(725,512,179,39),"超进化  +3/+3",true,15)){
   duelBoardInspect=null;DuelSend("super","unit",unitId);
  }
  if(DuelButton(new Rect(722,571,182,44),"返回战场",true,16))duelBoardInspect=null;
 }

 void DrawDuelDetailText(Rect viewport,string text,int size,Color color){
  if(string.IsNullOrEmpty(text))return;
  if(duelInspectText==null)
   duelInspectText=new GUIStyle(GUI.skin.label){
    alignment=TextAnchor.UpperLeft,wordWrap=true,richText=false,padding=new RectOffset()
   };
  duelInspectText.font=UiFontFor(text);
  duelInspectText.fontSize=size;
  duelInspectText.normal.textColor=color;
  var content=new GUIContent(text);
  if(duelInspectText.CalcHeight(content,viewport.width)<=viewport.height){
   GUI.Label(viewport,content,duelInspectText);
   return;
  }
  float width=viewport.width-23;
  float height=duelInspectText.CalcHeight(content,width);
  var body=new Rect(0,0,width,height);
  duelInspectScroll=GUI.BeginScrollView(viewport,new Vector2(0,duelInspectScroll.y),body);
  GUI.Label(body,content,duelInspectText);
  GUI.EndScrollView();
 }

 bool DuelInspectedHandIsCurrent(JObject card){
  var hand=DuelRows(DuelPlayer?["hand"]);
  return duelInspectedHand>=0&&duelInspectedHand<hand.Count&&(string)hand[duelInspectedHand]==(string)card["id"];
 }

 string DuelHandStatus(){
  if((string)DuelMatch?["phase"]!="battle")return "等待你的回合";
  var targets=DuelHandTargets(duelInspectedHand);
  if(targets.Count==0)return DuelBlockedHandReason(duelInspectedHand);
  return targets.Any(target=>target.Type!=JTokenType.Null)?"可以出牌 · 需要先选目标":"可以出牌 · 无需选择目标";
 }

 string DuelFieldStatus(JToken unit){
  string id=(string)unit["id"];
  bool own=DuelRows(DuelPlayer?["board"]).Any(row=>(string)row["id"]==id);
  if((string)unit["kind"]=="amulet")return (own?"我方护符":"敌方护符")+" · 倒计时 "+unit["countdown"];
  if(!own)return "敌方随从";
  if((bool?)unit["stunned_this_turn"]==true)return "眩晕 · 本回合无法攻击";
  if((string)DuelMatch?["phase"]!="battle")return "等待你的回合";
  var attack=DuelRows(duelState["legalAttack"]).FirstOrDefault(row=>(string)row["id"]==id);
  if(DuelRows(attack?["targets"]).Count>0)return "可以攻击 · 目标以场上高亮为准";
  if((bool?)unit["attacked"]==true)return "本回合已攻击";
  return (bool?)unit["fresh"]==true?"本回合登场 · 暂无可攻击目标":"暂时没有可攻击目标";
 }

 string DuelDetailRules(JObject card,JToken unit,bool hand){
  var topics=new List<string>();
  if(hand){
   topics.Add((int?)DuelMatch?["rules"]==3
    ?"本局规则：进入手牌时已支付 PP。出牌先学词，评分后打出。"
    :"本局规则：进入手牌不消耗 PP。出牌先学词，评分后支付 PP 并打出。");
   var targets=DuelHandTargets(duelInspectedHand).Values<string>().Where(id=>!string.IsNullOrEmpty(id)).ToArray();
   if(targets.Length>0)topics.Add("当前可选："+DuelTargetNames(targets));
   var context=DuelRows(duelState["playContext"]);
   if(duelInspectedHand<context.Count&&context[duelInspectedHand].Type==JTokenType.String){
    string condition=(string)context[duelInspectedHand];
    if(!string.IsNullOrWhiteSpace(condition))topics.Add(condition);
   }
  }
  if(unit!=null){
   string id=(string)unit["id"];
   string active=string.Join(" · ",DuelUnitIndicators(unit,card).Select(item=>item.Name));
   if(!string.IsNullOrEmpty(active))topics.Add("当前状态："+active);
   var attack=DuelRows(duelState["legalAttack"]).FirstOrDefault(row=>(string)row["id"]==id);
   var targets=DuelRows(attack?["targets"]).Values<string>().ToArray();
   if(targets.Length>0)topics.Add("可攻击："+DuelTargetNames(targets));
   if((string)unit["evolution"]=="super")topics.Add("超进化：自己的回合中可抵挡反伤与其他伤害。");
   if(string.IsNullOrEmpty((string)unit["skill"])&&!string.IsNullOrEmpty((string)card["skill"]))
    topics.Add("这张随从的原有能力已被移除。效果页保留卡面描述。");
  }
  var current=unit??card;
  if((string)card["kind"]=="amulet")
   topics.Add("护符占一个战场位置，不能攻击或被普通攻击。倒计时在持有者每个回合开始时减少。");
  if(DuelHasTrait(current,"guard"))topics.Add("护卫：敌方随从必须先攻击场上的护卫。战术选目标按卡牌效果判断。");
  if(DuelHasTrait(current,"rush"))topics.Add("突进（迅击）：登场当回合可攻击敌方随从。");
  if(DuelHasTrait(current,"storm"))topics.Add("疾驰：登场当回合可攻击随从或主战者。");
  if(DuelHasTrait(current,"drain"))topics.Add("虹吸（汲取）：主动攻击造成的伤害可以回复己方主战者。");
  if(DuelHasTrait(current,"lethal")||DuelHasTrait(current,"bane"))
   topics.Add("必杀（毁灭）：与敌方随从交战时可使其退场，即使本次伤害被屏障抵消。");
  if(unit==null?DuelHasTrait(card,"barrier"):(bool?)unit["barrier"]==true)
   topics.Add("屏障：可抵消下一次伤害。");
  if((string)current["skill"]=="scripted"){
   var events=DuelRows(card["rules"]).Select(rule=>(string)rule["event"]).Distinct();
   foreach(string trigger in events){
    if(trigger=="death")topics.Add("退场时：随从被破坏并离场时检查这项效果。");
    if(trigger=="evolve")topics.Add("进化时：普通进化和超进化都能触发这类效果。");
    if(trigger=="spell")topics.Add("战术联动：持有该能力的随从在场时，己方打出战术后检查这项效果。");
   }
  }
  if(topics.Count==0)topics.Add("此牌的生效时机与效果见卡牌效果。");
  return string.Join("\n\n",topics);
 }

 string DuelTargetNames(IEnumerable<string> ids){
  var units=DuelRows(DuelPlayer?["board"]).Concat(DuelRows(DuelOpponent?["board"]));
  return string.Join("、",ids.Select(id=>{
   if(id=="leader")return "敌方主战者";
   var unit=units.FirstOrDefault(row=>(string)row["id"]==id);
   string key=(string)unit?["card"];
   return key==null?null:(string)DuelCard(key)?["name"];
  }).Where(name=>!string.IsNullOrEmpty(name)));
 }

 void DrawDuelRecentImpact(){
  var last=duelLastImpact.OfType<JObject>().LastOrDefault();
  if(last==null)return;
  var box=new Rect(997,82,181,82);
#if UNITY_ANDROID
  if(Application.platform==RuntimePlatform.Android&&box.Overlaps(DuelAccessibleRect()))return;
#endif
  DuelPlate(box,DuelEdge,DuelGlass);
  DuelLabel(new Rect(box.x+11,box.y+5,159,21),"最近交锋",14,DuelGold);
  DrawDuelPackParagraph(new Rect(box.x+11,box.y+30,159,49),((string)last["caption"]).Replace(" → "," 到 "),13,DuelText);
 }

 void DrawDuelImpacts(float duration){
  var impacts=DuelRows(duelVisualEvent["impacts"]);
  foreach(var hits in impacts.GroupBy(h=>((string)h["team"],(string)h["target"]))){
   JToken hit=hits.Last();
   string team=(string)hit["team"],id=(string)hit["target"];
   bool player=team=="player";
   var at=DuelImpactVisualRect(id,player);
   if(!at.HasValue)continue;
   var card=at.Value;
   if(duration<.27f&&DuelMotionEnabled){
    DrawDuelActionRim(card,DuelAttackColor,duration/.27f);
    DrawDuelContactBurst(card.center,DuelAttackColor,duration/.27f,37,7);
   }
   int lost=hits.Sum(row=>Mathf.Max(0,(int)row["before"]-(int)row["hp"]));
   int saved=hits.Sum(row=>(int?)row["prevented"]??0);
   bool blocked=hits.Any(row=>(bool?)row["blocked"]==true);
   string value=lost>0?"−"+lost+(saved>0?"  ·  抵消 "+saved:""):saved>0?"抵消 "+saved:blocked?"抵消":"免伤";
   bool gone=id!="leader"&&(int)hit["hp"]==0;
   if(gone)value+="  ·  退场";
   var health=id=="leader"?DuelLeaderHealth(card):DuelStatBadge(card,true,true);
   float width=DuelViewWidth(value.Length<4?49:value.Length<9?82:114);
   if(id!="leader")width=Mathf.Min(width,card.width);
   var box=new Rect(id=="leader"?health.x:health.xMax-width,
    id=="leader"?health.yMax+4:health.y-44,width,22);
   var prior=GUI.color;
   if(DuelMotionEnabled){
    box.y-=16*Mathf.SmoothStep(0,1,Mathf.InverseLerp(.14f,.66f,duration));
    GUI.color=new Color(prior.r,prior.g,prior.b,prior.a*(1-Mathf.InverseLerp(.40f,.72f,duration)));
   }
   try{
    DuelCardRim(box,DuelAttackColor,new Color(.22f,.053f,.065f,.96f),7);
    DuelLabel(box,value,value.Length<4?18:13,DuelText,TextAnchor.MiddleCenter);
   }finally{GUI.color=prior;}
  }
 }
}
