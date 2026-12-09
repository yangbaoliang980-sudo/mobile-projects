using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 static readonly Rect DuelTable=new Rect(0,0,1200,800);
 static readonly Rect DuelEnemyLane=new Rect(248,152,728,186);
 static readonly Rect DuelFriendlyLane=new Rect(248,372,728,184);
 const int DuelBoardCapacity=5;
 const float DuelFieldAspect=.82f,DuelHandAspect=.72f;
 const float DuelDividerY=355;
 const float DuelHandCenter=944,DuelEnemyHandCenter=355;
 const float DuelPurchaseTime=.32f,DuelArrivalTime=.34f,DuelAttackTime=.42f,DuelAttackContact=.23f,DuelEvolutionTime=.58f;
 const float DuelCenterRevealTime=.28f,DuelOpponentRevealTime=.46f,DuelDrawTime=.30f;
 const float DuelExitTime=.21f,DuelLaneShiftTime=.23f,DuelLandingGlowTime=.15f;
 const float DuelSpotlightHeight=272;
 Rect DuelEnemyLeader=>DuelPortrait(DuelEnemyLane.center.x,8,137,1.64f);
 Rect DuelOurLeader {
  get {
   const float aspect=1.42f;
   float height=Mathf.Min(191,176/DuelViewWidth(1,aspect));
   return DuelPortrait(DuelFriendlyLane.center.x,787-height,height,aspect);
  }
 }
 static readonly Color DuelTeal=new Color(.47f,.91f,.81f);
 static readonly Color DuelAttackColor=new Color(1f,.52f,.35f);
 static readonly Color DuelGlass=new Color(.035f,.085f,.096f,.95f);
 static readonly Color DuelEdge=new Color(.49f,.40f,.26f);
 static readonly Color DuelViolet=new Color(.77f,.54f,1);
 readonly HashSet<int> duelOpeningSelection=new HashSet<int>();
 bool duelShowLog,duelBoardHeld,duelBoardDragging;
 bool duelGuideOpen;
 int duelGuidePage;
 int duelPressedHand=-1;
 string duelPressedUnit,duelEvolution;
 Vector2 duelPointerStart;
 int duelBoardControl;
 const string DuelFastOpponentKey="DuelFastOpponent";
 float duelNextMove,duelChangedAt,duelPressAt,duelTurnBannerUntil;
 float duelCaptionUntil,duelResultReadyAt;
 float duelFeedbackSpeed=1,duelDrawSpeed=1;
 string duelTurnBanner;
 float duelHintUntil;
 float duelClock,duelCheckpointAt,duelClockTick;
 JObject duelVisualEvent,duelPreviousMatch;
 bool duelImpactCuePending;
 string duelBoardHint;
 Vector2 duelPlayOrigin;
 float duelReviewStartedAt=-1,duelDrawStartedAt=-1;
 int duelReviewHandIndex=-1;
 string duelReviewCardKey;
 JObject duelTurnDraw;

 Rect DuelSpotlight=>DuelPortrait(DuelTable.center.x,DuelTable.center.y-DuelSpotlightHeight*.5f,
  DuelSpotlightHeight,DuelHandAspect);

 bool DuelReviewActive=>DuelOrder!=null||duelPendingAction=="play";
 bool DuelReviewArrived=>!DuelMotionEnabled||duelReviewStartedAt<0||
  Time.unscaledTime-duelReviewStartedAt>=DuelCenterRevealTime;

 void ResetDuelReviewPresentation(){
  duelReviewStartedAt=-1;
  duelReviewHandIndex=-1;
  duelReviewCardKey=null;
 }

 void BeginDuelReviewPresentation(int index){
  var hand=DuelRows(DuelPlayer["hand"]);
  duelReviewHandIndex=index;
  duelReviewCardKey=(string)hand[index];
  duelPlayOrigin=DuelHandRect(index,hand.Count).center;
  duelReviewStartedAt=Time.unscaledTime;
 }

 bool DrawDuelReviewPresentation(){
  string key=(string)DuelOrder?["key"]??duelReviewCardKey;
  var card=DuelCard(key??"");
  bool arrived=DuelReviewArrived;
  if(card==null)return true;
  float travel=arrived?1:Mathf.SmoothStep(0,1,(Time.unscaledTime-duelReviewStartedAt)/DuelCenterRevealTime);
  Fill(DuelTable,new Color(.012f,.026f,.045f,.57f*travel));
  var center=Vector2.Lerp(duelPlayOrigin,DuelReviewSpotlight().center,travel);
  float height=Mathf.Lerp(164,DuelSpotlightHeight,travel);
  DrawDuelTableCard(DuelPortrait(center.x,center.y-height*.5f,height,DuelHandAspect),card,null,DuelGold,null);
  return arrived;
 }

 // OnGUI uses independent X/Y scaling. Define the shapes in screen proportions.
 float DuelViewWidth(float height,float aspect=1)=>height*aspect*(1200f*Screen.height)/(800f*Screen.width);
 Rect DuelPortrait(float center,float y,float height,float aspect){
  float width=DuelViewWidth(height,aspect);
  return new Rect(center-width*.5f,y,width,height);
 }

 void ResetDuelBoardInput(){
  if(duelBoardHeld&&duelBoardControl!=0&&GUIUtility.hotControl==duelBoardControl)GUIUtility.hotControl=0;
  duelPick=duelPressedHand=-1;
  duelAttacker=duelPressedUnit=null;
  duelEvolution=null;
  duelBoardHeld=duelBoardDragging=false;
 }

 void ObserveDuelChange(string action,JObject before){
  float now=Time.unscaledTime;
  duelChangedAt=now;
  duelHintUntil=0;
  duelVisualEvent=action=="open"?null:DuelMatch?["event"] as JObject;
  duelPreviousMatch=action=="open"||action=="prepare"||action=="leave"?null:before;
  var impacts=duelVisualEvent?["impacts"] as JArray;
  string kind=(string)duelVisualEvent?["kind"];
  string phase=(string)DuelMatch?["phase"];
  bool handoff=phase=="opponent"&&(action=="open"||phase!=(string)before?["phase"]);
  duelFeedbackSpeed=DuelAnimationSpeed((string)duelVisualEvent?["team"]);
  float contact=DuelImpactStart(kind)/DuelFeedbackSpeed;
  var draw=DuelMatch?["draw"] as JObject;
  if(action=="open"||action=="prepare"||action=="leave"){duelTurnDraw=null;duelDrawStartedAt=-1;}
  else if(draw!=null&&(int?)draw["revision"]!=(int?)before?["draw"]?["revision"]){
   duelTurnDraw=draw;
   duelDrawSpeed=DuelAnimationSpeed((string)draw["team"]);
   duelDrawStartedAt=now+contact;
  }
  duelCaptionUntil=now+1.05f/DuelFeedbackSpeed;
  duelResultReadyAt=now;
  duelNextMove=now;
  if(phase=="opponent"){
   // Let a decision finish its visible consequences before displaying the next one.
   bool showsResult=impacts?.Count>0||(duelVisualEvent?["synergies"] is JArray synergies&&synergies.Count>0);
   float readTime=showsResult ? .56f : (kind=="play"||kind=="evolve") ? .36f : .16f;
   if(!DuelMotionEnabled&&kind=="play")readTime=Mathf.Max(readTime,.67f);
   float captionEnd=now+contact+readTime/DuelAnimationSpeed("ai");
   duelCaptionUntil=Mathf.Max(duelCaptionUntil,captionEnd);
   duelNextMove=captionEnd;
   if(DuelMotionEnabled){
    duelNextMove=Mathf.Max(duelNextMove,now+DuelBoardPresentationTime()/DuelFeedbackSpeed);
    if(DuelDrawInFlight())duelNextMove=Mathf.Max(duelNextMove,duelDrawStartedAt+DuelDrawDuration/DuelDrawSpeed);
   }
   if(handoff)duelNextMove=Mathf.Max(duelNextMove,now+(DuelFastOpponent?.24f:.64f));
  }else if(phase=="result"&&impacts?.Count>0){
   duelResultReadyAt=now+contact+.42f/DuelFeedbackSpeed;
  }
  duelImpactCuePending=impacts?.Count>0;
  if(duelImpactCuePending)duelLastImpact=impacts;
  if(action=="prepare"||action=="opening"||action=="leave")duelLastImpact=null;
  if(handoff||phase=="battle"&&phase!=(string)before?["phase"]&&action!="open"){
   duelTurnBanner=phase=="battle"?"你的回合":"对手回合";
   duelTurnBannerUntil=handoff?duelNextMove:now+.90f;
   if(phase=="battle"){
    var affordable=DuelRows(duelState["legalBuy"]);
    if(affordable.Count>0)duelMarketPage=(int)affordable[0]/DuelMarketPageSize;
   }
  }
 }

 Vector2? DuelBattleTargetPoint(JObject match,string id,bool player){
  return DuelBattleTargetRect(match,id,player)?.center;
 }

 Rect? DuelBattleTargetRect(JObject match,string id,bool player){
  if(id==null)return null;
  if(id=="leader")return player?DuelOurLeader:DuelEnemyLeader;
  foreach(string team in new[]{"ai","player"}){
   var board=DuelRows(match?["sides"]?[team]?["board"]);
   for(int i=0;i<board.Count;i++)
    if((string)board[i]["id"]==id)return DuelUnitRect(i,board.Count,team=="player");
  }
  return null;
 }

 Rect DuelUnitRect(int index,int count,bool player){
  var lane=player?DuelFriendlyLane:DuelEnemyLane;
  float height=DuelFieldHeight(player);
  float step=DuelViewWidth(height,DuelFieldAspect)+DuelViewWidth(26);
  return DuelPortrait(lane.center.x+(index-(count-1)*.5f)*step,lane.center.y-height*.5f,height,DuelFieldAspect);
 }

 float DuelFieldHeight(bool player){
  float available=(DuelFriendlyLane.width-24-(DuelBoardCapacity-1)*DuelViewWidth(26))/DuelBoardCapacity;
  return Mathf.Min(player?168:152,available*(player?1f:.91f)/DuelViewWidth(1,DuelFieldAspect));
 }

 Rect DuelLaneCardBounds(int count,bool player){
  if(count==0)return Rect.zero;
  var first=DuelUnitRect(0,count,player);
  var last=DuelUnitRect(count-1,count,player);
  return Rect.MinMaxRect(first.xMin,first.yMin,last.xMax,last.yMax);
 }

 Rect DuelHandRect(int index,int count){
  const float height=175;
  float width=DuelViewWidth(height,DuelHandAspect);
  float step=Mathf.Min(width*.71f,(DuelHandTray.width-30-width)/Mathf.Max(1,count-1));
  float offset=index-(count-1)*.5f;
  return DuelPortrait(DuelHandCenter+offset*step,605+Mathf.Min(10,offset*offset),
   height,DuelHandAspect);
 }

 float DuelHandAngle(int index,int count)=>count<2?0:(2f*index/(count-1)-1)*Mathf.Min(7.5f,count*1.2f);

 Matrix4x4 DuelHandTransform(Rect r,int index,int count)=>DuelCardRotation(r,DuelHandAngle(index,count));

 Matrix4x4 DuelCardRotation(Rect r,float angle){
  float scale=DuelViewWidth(1);
  var center=Matrix4x4.Translate(r.center);
  return center*Matrix4x4.Scale(new Vector3(scale,1,1))*
   Matrix4x4.Rotate(Quaternion.Euler(0,0,angle))*
   Matrix4x4.Scale(new Vector3(1/scale,1,1))*Matrix4x4.Translate(-r.center);
 }

 bool DuelHandContains(int index,int count,Vector2 pointer){
  var r=DuelHandRect(index,count);
  if(index==duelPick)r.y-=12;
  return r.Contains(DuelHandTransform(r,index,count).inverse.MultiplyPoint3x4(pointer));
 }

 JArray DuelHandTargets(int index){
  var rows=DuelRows(duelState["legalPlay"]);
  return index>=0&&index<rows.Count?DuelRows(rows[index]):new JArray();
 }

 bool DuelUntargeted(int index){
  var targets=DuelHandTargets(index);
  return targets.Count==1&&targets[0].Type==JTokenType.Null;
 }

 void DuelFrame(Rect rect,Color edge,Color body,float line=2){
  Fill(new Rect(rect.x+2,rect.y+4,rect.width+2,rect.height),new Color(.008f,.028f,.04f,.77f));
  Fill(rect,edge);
  Fill(new Rect(rect.x+line,rect.y+line,rect.width-line*2,rect.height-line*2),body);
 }

 void DuelRounded(Rect r,Color color,float radius=12){
  GUI.DrawTexture(r,Texture2D.whiteTexture,ScaleMode.StretchToFill,true,0,color,0,radius);
 }

 void DuelPlate(Rect r,Color edge,Color body,float radius=12){
  DuelRounded(new Rect(r.x+2,r.y+5,r.width,r.height),new Color(.006f,.015f,.024f,.65f),radius);
  DuelRounded(r,edge,radius);
  DuelRounded(new Rect(r.x+2,r.y+2,r.width-4,r.height-4),body,Mathf.Max(0,radius-2));
 }

 void DuelCardRim(Rect r,Color edge,Color body,float radius){
  DuelRounded(new Rect(r.x,r.y+3,r.width,r.height),new Color(.007f,.015f,.024f,.82f),radius);
  DuelRounded(r,Color.Lerp(edge,DuelGlass,.32f),radius);
  float bevel=DuelViewWidth(1.6f);
  var lining=new Rect(r.x+bevel,r.y+1.6f,r.width-2*bevel,r.height-3.2f);
  DuelRounded(lining,body,radius-1.6f);
 }

 Rect DuelUnitHit(Rect card){
  float corners=DuelViewWidth(5);
  return Rect.MinMaxRect(card.x-corners,card.y,card.xMax+corners,card.yMax+5);
 }

 Rect DuelLeaderHealth(Rect portrait){
  float x=portrait.center.y>DuelTable.center.y?portrait.x-DuelViewWidth(37):portrait.xMax-DuelViewWidth(17);
  return new Rect(x,portrait.y+portrait.height*.57f-24,DuelViewWidth(54),48);
 }
 Rect DuelLeaderHit(Rect portrait){
  var health=DuelLeaderHealth(portrait);
  return Rect.MinMaxRect(Mathf.Min(portrait.x,health.x),portrait.y,Mathf.Max(portrait.xMax,health.xMax),portrait.yMax);
 }

 void DrawDuelBattle(){
  DrawDuelStage();
  DrawDuelBoardSurface();
  DuelLabel(new Rect(25,13,210,40),"月庭对决",25,DuelText);
  var studyCount=new Rect(24,103,177,50);
  DuelRounded(studyCount,new Color(.019f,.042f,.058f,.79f),8);
  DuelLabel(new Rect(34,107,157,20),DuelTodayStudyCaption(),15,DuelText);
  DuelLabel(new Rect(34,128,157,19),DuelAvailableStudyCaption(),13,DuelMuted);
  string phase=(string)DuelMatch["phase"];
  bool opening=phase=="opening",opponent=phase=="opponent",result=phase=="result";
  bool showingFinalAction=result&&(DuelBoardActionInFlight()||DuelDrawInFlight()||Time.unscaledTime<duelResultReadyAt);
  bool overlay=duelConfirmLeave||duelShowLog||duelMenuOpen||opening||DuelReviewActive||duelMarketCard!=null||duelBoardInspect!=null||
   DuelSyncLocked||DuelZoneOpen||duelGuideOpen||result||DuelBoardActionInFlight()||DuelDrawInFlight();
  bool live=phase=="battle"&&!overlay&&!duelLoading;
  UpdateDuelClock(live);
  if(opponent&&!overlay&&!duelLoading&&Application.isFocused&&duelError==""&&Time.unscaledTime>=duelNextMove)
   DuelSend("opponentStep");

  var hand=DuelRows(DuelPlayer["hand"]);
  var market=DuelRows(DuelPlayer["market"]);
  var own=DuelRows(DuelPlayer["board"]);
  var enemy=DuelRows(DuelOpponent["board"]);
  var ev=Event.current;
  var pointer=ev.mousePosition;
  int hoveredHand=duelPick>=0&&duelPick<hand.Count&&DuelHandContains(duelPick,hand.Count,pointer)?duelPick:-1;
  for(int i=hand.Count-1;hoveredHand<0&&i>=0;i--){
   if(DuelHandContains(i,hand.Count,pointer)){hoveredHand=i;break;}
  }
  string hoveredUnit=null;
  for(int i=0;i<enemy.Count;i++){
   if(DuelUnitHit(DuelUnitRect(i,enemy.Count,false)).Contains(pointer))hoveredUnit=(string)enemy[i]["id"];
  }
  for(int i=0;i<own.Count;i++){
   if(DuelUnitHit(DuelUnitRect(i,own.Count,true)).Contains(pointer))hoveredUnit=(string)own[i]["id"];
  }
  string destination=DuelLeaderHit(DuelEnemyLeader).Contains(pointer)?"leader":hoveredUnit;
  bool hasMarket=(int?)DuelMatch["rules"]==3;
  bool marketInput=HandleDuelMarketInput(ev,market,hasMarket&&!duelBoardHeld&&!overlay&&!duelLoading&&!opening);
  if(live&&!marketInput)
   HandleDuelBoardInput(ev,hoveredHand,hoveredUnit,destination);
  else if(duelBoardHeld)ResetDuelBoardInput();
  if(!overlay&&!duelLoading&&ev.type==EventType.MouseDown&&ev.button==1){
   if(hasMarket&&DuelMarketTray.Contains(pointer)){
    int page=Mathf.Clamp(duelMarketPage,0,DuelMarketPages(market.Count)-1);
    for(int slot=0;slot<DuelMarketPageSize;slot++){
     int index=page*DuelMarketPageSize+slot;
     if(index<market.Count&&DuelMarketCardRect(slot).Contains(pointer)){duelMarketCard=index;break;}
    }
    ResetDuelBoardInput();
   }else if(hoveredHand>=0)InspectDuelHand(hoveredHand);
   else if(hoveredUnit!=null)InspectDuelUnit(hoveredUnit);
   else ResetDuelBoardInput();
   ev.Use();
  }
  if(live&&!duelBoardHeld&&!duelMarketDragging&&ev.type==EventType.KeyUp&&ev.keyCode==KeyCode.E&&!ev.alt&&!ev.control&&!ev.shift){
   DuelSend("end");ev.Use();
  }

  bool previousEnabled=GUI.enabled;
  GUI.enabled=previousEnabled&&!overlay;
  if(DuelBoardAction(new Rect(24,58,83,37),"菜单",DuelGold,true,15)){
   duelMenuOpen=true;ResetDuelBoardInput();
  }
  if(DuelBoardAction(new Rect(117,58,83,37),"规则",DuelTeal,true,15)){
   duelGuideOpen=true;ResetDuelBoardInput();
  }
  if(DuelBoardAction(new Rect(22,655,76,35),"战报",DuelGold,true,15)){
   duelShowLog=true;duelLogPage=0;ResetDuelBoardInput();
  }
  DrawDuelEnemyHand();
  DrawDuelArenaDivider();
  DrawDuelLeader(DuelEnemyLeader,DuelOpponent,false,live&&IsDuelTarget("leader"));
  DrawDuelLeader(DuelOurLeader,DuelPlayer,true,false);
  DrawDuelAttackTrace();
  DrawDuelLane(enemy,false,hoveredUnit,live);
  DrawDuelLane(own,true,hoveredUnit,live);
  if(live&&duelAttacker!=null&&IsDuelTarget("leader"))
   DrawDuelForecast(new Rect(DuelEnemyLeader.x-138,DuelEnemyLeader.yMax-28,129,26),"leader");
  string shownPhase=showingFinalAction?(string)duelPreviousMatch?["phase"]??phase:phase;
  DrawDuelTurnControls(shownPhase);

  if(!opening){
   DrawDuelHandTray(hand.Count);
   int frontHand=live&&!duelBoardDragging&&!Application.isMobilePlatform&&hoveredHand>=0?hoveredHand:duelPick;
   for(int i=0;i<hand.Count;i++){
    if(i==frontHand)continue;
    DrawDuelHandCard(i,hand,false);
   }
   if(frontHand>=0&&frontHand<hand.Count)DrawDuelHandCard(frontHand,hand,true);
   DrawDuelInspection(hoveredHand,hoveredUnit,hand,own,enemy);
   if(hasMarket)DrawDuelMarket(market,live);
  }
  DrawDuelMoveFeedback();
  if(live&&duelBoardDragging)DrawDuelDragPreview(pointer,destination,hand,own);
  if(!overlay)DrawDuelMarketDrag(pointer,market);
  GUI.enabled=previousEnabled;
  if(result&&!showingFinalAction&&!duelShowLog&&!duelMenuOpen&&!DuelZoneOpen&&!duelGuideOpen)DrawDuelSettlement();
  if(opening&&!duelConfirmLeave)DrawDuelOpening((int?)DuelMatch["rules"]==3?market:hand);
  if(duelShowLog)DrawDuelLog();
  if(duelMenuOpen)DrawDuelMenu(phase);
  if(duelGuideOpen)DrawDuelGuide();
  if(ev.type==EventType.KeyDown&&BackShortcut(ev)&&!duelLoading&&!DuelSyncLocked&&!duelConfirmLeave&&DuelOrder==null){
   if(duelGuideOpen)duelGuideOpen=false;
   else if(DuelZoneOpen)CloseDuelZones();
   else if(duelShowLog)duelShowLog=false;
   else if(duelBoardInspect!=null)duelBoardInspect=null;
   else if(duelMenuOpen)duelMenuOpen=false;
   else if(duelMarketCard!=null)duelMarketCard=null;
   else if(duelMarketPressed>=0)ResetDuelMarketInput();
   else if(duelPick>=0||duelAttacker!=null||duelBoardHeld||duelEvolution!=null)ResetDuelBoardInput();
   else if(result)DuelSend("leave");
   else if(!opening)duelMenuOpen=true;
   ev.Use();
  }
 }

 void WriteDuelClock(JObject request){
  if((string)DuelMatch?["phase"]=="battle"&&DuelOrder==null)request["clock"]=Mathf.Max(0,duelClock);
 }

 void UpdateDuelClock(bool live){
  if(Event.current.type!=EventType.Repaint)return;
  float time=Time.unscaledTime;
  float elapsed=Mathf.Clamp(time-duelClockTick,0,.25f);
  duelClockTick=time;
  if(!live||!Application.isFocused)return;
#if UNITY_ANDROID
  if(accessiblePressed)return;
#endif
  duelClock=Mathf.Max(0,duelClock-elapsed);
  if(duelClock==0){ResetDuelMarketInput();ResetDuelBoardInput();DuelSend("end");}
  else if(duelClock<=duelCheckpointAt&&duelMarketPressed<0&&!duelBoardHeld&&duelPick<0&&duelAttacker==null&&duelEvolution==null)
   DuelSend("clock");
 }

 JArray DuelEvolutionOptions(string action){
  return DuelRows(duelState[action=="super"?"legalSuperEvolution":"legalEvolution"]);
 }

 Rect DuelEnemyHandRect(int index,int count){
  float spread=Mathf.Min(DuelViewWidth(29),146f/Mathf.Max(1,count-1));
  float offset=index-(count-1)*.5f;
  return DuelPortrait(DuelEnemyHandCenter+offset*spread,34+Mathf.Abs(offset)*1.2f,78,DuelHandAspect);
 }

 void DrawDuelHandBack(Rect rect,Color edge){
  DuelCardRim(rect,edge,new Color(.037f,.118f,.153f),7);
  var middle=rect.center;
  float width=DuelViewWidth(15);
  Stroke(middle+new Vector2(-width,0),middle+new Vector2(0,-16),1,DuelGold);
  Stroke(middle+new Vector2(0,-16),middle+new Vector2(width,0),1,DuelGold);
  Stroke(middle+new Vector2(width,0),middle+new Vector2(0,16),1,DuelGold);
  Stroke(middle+new Vector2(0,16),middle+new Vector2(-width,0),1,DuelGold);
 }

 void DrawDuelEnemyHand(){
  int count=(int)DuelOpponent["handCount"];
  var edge=new Color(.60f,.52f,.35f);
  for(int i=0;i<count;i++){
   if(!DuelHandDrawPending(false,i,count))DrawDuelHandBack(DuelEnemyHandRect(i,count),edge);
  }
 }

 void DrawDuelBoardSurface(){
  // Keep the court visible. Only the two halves receive a low-opacity color wash.
  DuelRounded(DuelEnemyLane,new Color(.18f,.09f,.075f,.095f),32);
  DuelRounded(DuelFriendlyLane,new Color(.03f,.18f,.21f,.11f),32);
 }

 void DrawDuelArenaDivider(){
  float y=DuelDividerY;
  float center=DuelEnemyLane.center.x;
  var rule=new Color(.72f,.58f,.37f,.46f);
  Fill(new Rect(DuelEnemyLane.x+26,y,center-DuelEnemyLane.x-60,1),rule);
  Fill(new Rect(center+34,y,DuelEnemyLane.xMax-center-60,1),rule);
  var pivot=DuelPortrait(center,y-10,20,1);
  GUI.DrawTexture(pivot,Texture2D.whiteTexture,ScaleMode.StretchToFill,true,0,rule,1,10);
  var core=DuelPortrait(center,y-3,6,1);
  DuelRounded(core,DuelGold,3);
 }

 void DrawDuelLane(JArray units,bool player,string hover,bool live){
  string action=(string)duelVisualEvent?["kind"];
  var before=DuelPreviousBoard(player);
  var after=units;
  if(before!=null&&DuelMotionEnabled&&DuelFeedbackAge<DuelImpactStart(action))units=before;
  var lane=player?DuelFriendlyLane:DuelEnemyLane;
  bool drop=live&&player&&DuelUntargeted(duelPick);
  if(drop){
   DuelRounded(lane,new Color(.19f,.75f,.55f,.14f),18);
   GUI.DrawTexture(lane,Texture2D.whiteTexture,ScaleMode.StretchToFill,true,0,DuelTeal,1.5f,18);
   if(units.Count==0)
    DuelLabel(lane,"松手后开始学习",16,DuelTeal,TextAnchor.MiddleCenter);
  }
  if(units.Count>0||drop){
   var count=new Rect(lane.x+9,player?lane.yMax+1:lane.y-20,112,21);
   DuelRounded(count,new Color(.021f,.050f,.068f,.78f),6);
   DuelLabel(count,(player?"我方":"敌方")+"  "+units.Count+"/"+DuelBoardCapacity,
    12,player?DuelTeal:DuelGold,TextAnchor.MiddleCenter);
  }
  for(int i=0;i<units.Count;i++){
   var unit=units[i];
   string id=(string)unit["id"];
   bool target=live&&IsDuelTarget(id);
   bool ready=live&&player&&DuelRows(duelState["legalAttack"]).Any(row=>(string)row["id"]==id&&DuelRows(row["targets"]).Count>0);
   bool announced=(string)duelVisualEvent?["unit"]==id&&DuelFeedbackAge<.66f;
   var rect=DuelUnitRect(i,units.Count,player);
   string evolution=(string)unit["evolution"];
   Color picked=duelEvolution=="super"?DuelViolet:duelEvolution=="evolve"?DuelGold:player?DuelTeal:DuelAttackColor;
   Color evolved=evolution=="super"?DuelViolet:evolution=="evolve"?DuelGold:DuelEdge;
   var painted=DuelUnitMotionRect(DuelLaneMotionRect(rect,id,player),id,player);
   DrawDuelTableCard(painted,DuelCard((string)unit["card"]),unit,target?picked:
    ready||duelAttacker==id?DuelTeal:announced?DuelGold:hover==id?DuelMuted:evolved,null,
    displayHp:DuelPreImpactHp(id,player));
   if(target&&duelEvolution!=null)
    DrawDuelEvolutionPips(rect,duelEvolution=="super",picked);
   if(target&&duelAttacker!=null&&!player){
    float margin=DuelViewWidth(10);
    DrawDuelForecast(new Rect(rect.x-margin,rect.yMax+7,rect.width+2*margin,17),id);
   }
  }
  DrawDuelLaneDepartures(before,after,player);
 }

 JArray DuelPreviousBoard(bool player)=>duelPreviousMatch?["sides"]?[player?"player":"ai"]?["board"] as JArray;
 JArray DuelCurrentBoard(bool player)=>DuelRows((player?DuelPlayer:DuelOpponent)?["board"]);

 bool DuelLaneHasDeparture(bool player){
  var before=DuelPreviousBoard(player);
  if(before==null||before.Count==0)return false;
  var after=DuelCurrentBoard(player);
  return before.Any(unit=>!after.Any(remaining=>(string)remaining["id"]==(string)unit["id"]));
 }

 Rect DuelLaneMotionRect(Rect fallback,string id,bool player){
  if(!DuelMotionEnabled)return fallback;
  var from=DuelBattleTargetRect(duelPreviousMatch,id,player);
  var destination=DuelBattleTargetRect(DuelMatch,id,player);
  if(!from.HasValue||!destination.HasValue||from.Value==destination.Value)return fallback;
  string action=(string)duelVisualEvent?["kind"];
  float contact=DuelImpactStart(action);
  float starts=DuelLaneHasDeparture(player)?contact+DuelExitTime:
   action=="play"?Mathf.Max(0,contact-DuelLaneShiftTime):contact;
  float progress=Mathf.SmoothStep(0,1,Mathf.InverseLerp(starts,starts+DuelLaneShiftTime,DuelFeedbackAge));
  var rect=destination.Value;
  rect.center=Vector2.Lerp(from.Value.center,rect.center,progress);
  return rect;
 }

 Rect DuelDepartureAnchor(Rect before,string id,bool player){
  if(DuelMotionEnabled&&(string)duelVisualEvent?["kind"]=="attack"&&(string)duelVisualEvent["unit"]==id&&
     ((string)duelVisualEvent["team"]=="player")==player)
   return DuelAttackPosition(before,player,1);
  return before;
 }

 void DrawDuelLaneDepartures(JArray before,JArray after,bool player){
  if(!DuelMotionEnabled||before==null)return;
  float age=DuelFeedbackAge-DuelImpactStart((string)duelVisualEvent?["kind"]);
  if(age<0||age>=DuelExitTime)return;
  float fade=Mathf.SmoothStep(0,1,age/DuelExitTime);
  for(int i=0;i<before.Count;i++){
   var unit=before[i];
   string id=(string)unit["id"];
   if(after.Any(remaining=>(string)remaining["id"]==id))continue;
   var rect=DuelDepartureAnchor(DuelUnitRect(i,before.Count,player),id,player);
   var center=rect.center+new Vector2(0,11*fade*(player?1:-1));
   rect.size*=1-.17f*fade;
   rect.center=center;
   var old=GUI.color;
   GUI.color=new Color(old.r,old.g,old.b,old.a*(1-fade));
   try{
    DrawDuelTableCard(rect,DuelCard((string)unit["card"]),unit,DuelAttackColor,"退场",displayHp:0);
   }finally{GUI.color=old;}
  }
 }

 void DrawDuelForecast(Rect rect,string target){
  var attack=DuelRows(duelState["legalAttack"]).FirstOrDefault(row=>(string)row["id"]==duelAttacker);
  var forecast=attack?["forecasts"]?[target];
  if(forecast==null)return;
  DuelCardRim(rect,DuelAttackColor,new Color(.14f,.052f,.063f,.96f),6);
  int dealt=(int)forecast["dealt"],taken=(int)forecast["taken"];
  DuelLabel(rect,target=="leader"?"伤害 "+dealt:"打 "+dealt+"  ·  受 "+taken,13,DuelText,TextAnchor.MiddleCenter);
 }

 bool DuelHasTrait(JToken unit,string trait){
  return (string)unit["skill"]==trait||DuelRows(unit["traits"]).Values<string>().Contains(trait);
 }

 static string DuelCardTypeName(JToken card){
  switch((string)card?["kind"]){
   case "unit":return "随从";
   case "amulet":return "护符";
   default:return "法术";
  }
 }

 IEnumerable<(string Mark,string Name,Color Tint)> DuelUnitIndicators(JToken unit,JObject card){
  if((string)card["kind"]=="amulet"){
   yield return ("计","倒计时 "+unit["countdown"],DuelViolet);
   yield break;
  }
  if((bool?)unit["stunned_this_turn"]==true)yield return ("晕","眩晕",DuelViolet);
  if((bool?)unit["barrier"]==true)yield return ("屏","屏障",DuelTeal);
  if(DuelHasTrait(unit,"guard"))yield return ("护","护卫",DuelGold);
  if(DuelHasTrait(unit,"storm"))yield return ("疾","疾驰",DuelTeal);
  if(DuelHasTrait(unit,"rush"))yield return ("迅","迅击",DuelTeal);
  if(DuelHasTrait(unit,"drain"))yield return ("吸","虹吸",DuelViolet);
  if(DuelHasTrait(unit,"lethal")||DuelHasTrait(unit,"bane"))yield return ("灭","毁灭",DuelAttackColor);
  string evolution=(string)unit["evolution"];
  if(evolution=="super")yield return ("极","超进化",DuelViolet);
  else if(evolution=="evolve")yield return ("升","已进化",DuelGold);
  if((string)unit["skill"]=="scribe")
   yield return ("符","蓄符 "+((int?)unit["charge"]??0)+"/"+card["power"],DuelGold);
  if((bool?)unit["fresh"]==true)yield return ("待","本回合登场",DuelMuted);
 }

 void DrawDuelFieldIndicators(Rect field,JToken unit,JObject card){
  float width=DuelViewWidth(21);
  int limit=Mathf.Clamp(Mathf.FloorToInt((field.width-2*DuelViewWidth(29))/width),1,4);
  var marks=DuelUnitIndicators(unit,card).Take(limit+1).ToArray();
  int count=Mathf.Min(marks.Length,limit);
  for(int i=0;i<count;i++){
   var mark=marks[i];
   bool more=i==count-1&&marks.Length>limit;
   var chip=new Rect(field.center.x+(i-count*.5f)*width,field.yMax-20,width-1,18);
   DuelCardRim(chip,more?DuelMuted:mark.Tint,new Color(.031f,.066f,.092f,.99f),6);
   DuelLabel(chip,more?"…":mark.Mark,11,more?DuelMuted:mark.Tint,TextAnchor.MiddleCenter);
  }
 }

 void DrawDuelHandCard(int index,JArray hand,bool raised){
  if(DuelReviewActive&&index==((int?)DuelOrder?["index"]??duelReviewHandIndex))return;
  if(DuelHandDrawPending(true,index,hand.Count))return;
  if(index==hand.Count-1&&DuelPurchaseInFlight())return;
  var rect=DuelHandRect(index,hand.Count);
  if(raised||duelPick==index)rect.y-=12;
  bool ready=DuelHandTargets(index).Count>0;
  var matrix=GUI.matrix;
  GUI.matrix=matrix*DuelHandTransform(rect,index,hand.Count);
  try{
   DrawDuelTableCard(rect,DuelCard((string)hand[index]),null,duelPick==index?DuelGold:ready?DuelTeal:DuelEdge,null);
  }finally{GUI.matrix=matrix;}
 }

 void DrawDuelTableCard(Rect rect,JObject card,JToken unit,Color edge,string badge,string priceLabel=null,int? displayHp=null){
  if(card==null)return;
  int category=Math.Max(0,Array.IndexOf(DuelKinds,(string)card["category"]));
  bool field=unit!=null;
  float inset=DuelViewWidth(4.5f);
  DrawDuelCardFrame(rect,card,field,edge);
  if(!field){
   var cost=new Rect(rect.x+inset,rect.y+5,DuelViewWidth(priceLabel==null?28:41),28);
   DuelPlate(cost,edge,new Color(.053f,.265f,.222f,.96f),7);
   DuelLabel(cost,priceLabel??(string)card["price"],priceLabel==null?17:13,DuelText,TextAnchor.MiddleCenter);
  }
  if(!string.IsNullOrEmpty(badge)){
   var labelRect=new Rect(rect.x+inset,rect.y+5,rect.width-2*inset,20);
   DuelRounded(labelRect,new Color(.025f,.075f,.093f,.88f),5);
   DuelLabel(labelRect,badge,13,badge=="可攻击"?DuelTeal:DuelGold,TextAnchor.MiddleCenter);
  }
  var namePlate=new Rect(rect.x+inset,rect.yMax-(field?51:40),rect.width-2*inset,field?20:19);
  DuelRounded(namePlate,new Color(.022f,.047f,.067f,field?.86f:.98f),5);
  string name=(string)card["name"];
  // Names are mostly CJK, so reserve a full character cell at the scaled font size.
  int room=Mathf.FloorToInt((namePlate.width-4)/DuelViewWidth(1));
  int font=Mathf.Clamp(room/Mathf.Max(1,name.Length),10,13);
  int columns=Mathf.Max(2,room/font);
  if(name.Length>columns)name=name.Substring(0,columns-1)+"…";
  DuelLabel(namePlate,name,font,DuelText,TextAnchor.MiddleCenter);
  if((string)card["kind"]=="unit"){
   var attack=DuelStatBadge(rect,field,false);
   var health=DuelStatBadge(rect,field,true);
   if(field){
    DrawDuelFieldStatToken(attack,false);
    DrawDuelFieldStatToken(health,true);
   }else{
    DuelCardRim(attack,new Color(.55f,.79f,.98f),new Color(.075f,.27f,.45f),5);
    DuelCardRim(health,new Color(.99f,.62f,.55f),new Color(.44f,.12f,.18f),5);
   }
   DuelLabel(attack,(string)(unit?["attack"]??card["attack"]),field?23:13,DuelText,TextAnchor.MiddleCenter);
   DuelLabel(health,displayHp?.ToString()??(string)(unit?["hp"]??card["hp"]),field?23:13,DuelText,TextAnchor.MiddleCenter);
   if(field)DrawDuelFieldIndicators(rect,unit,card);
  }else if(field&&(string)card["kind"]=="amulet"){
   var counter=new Rect(rect.center.x-DuelViewWidth(38),rect.yMax-25,DuelViewWidth(76),21);
   DuelCardRim(counter,DuelViolet,DuelGlass,7);
   DuelLabel(counter,"倒计时 "+unit["countdown"],12,DuelViolet,TextAnchor.MiddleCenter);
  }else{
   DuelLabel(new Rect(rect.x+6,rect.yMax-19,rect.width-12,17),DuelCardTypeName(card),12,DuelPips[category],TextAnchor.MiddleCenter);
  }
 }

 Rect DuelStatBadge(Rect card,bool field,bool health){
  float size=field?34:20,width=DuelViewWidth(size);
  float bump=DuelViewWidth(field?5:-4.5f);
  return new Rect(health?card.xMax+bump-width:card.x-bump,
   card.yMax-size+(field?5:-2),width,size);
 }

 void DrawDuelEvolutionPips(Rect card,bool enhanced,Color edge){
  for(int i=0;i<2;i++){
   var stat=DuelStatBadge(card,true,i==1);
   var pip=new Rect(stat.x,stat.y-45,stat.width,23);
   DuelCardRim(pip,edge,new Color(.105f,.083f,.126f,.96f),6);
   DuelLabel(pip,enhanced?"+3":"+2",16,edge,TextAnchor.MiddleCenter);
  }
 }

 void DrawDuelInspection(int hoveredHand,string hoveredUnit,JArray hand,JArray own,JArray enemy){
  if(DuelOrder!=null||duelMarketPressed>=0)return;
  var unit=own.Concat(enemy).FirstOrDefault(u=>(string)u["id"]==hoveredUnit&&hoveredUnit!=null);
  int index=hoveredHand>=0?hoveredHand:duelPick;
  var card=unit!=null?DuelCard((string)unit["card"]):index>=0&&index<hand.Count?DuelCard((string)hand[index]):null;
  string instruction=duelEvolution!=null?"点选高亮的己方随从":duelAttacker!=null?"点选或拖向高亮的攻击目标":
   duelPick>=0?"点选或拖向高亮的出牌目标":"点手牌出牌 · 点随从再点目标";
  if(card==null&&duelAttacker==null&&duelEvolution==null&&duelHintUntil<=Time.unscaledTime)return;
  var box=new Rect(111,657,249,131);
  DuelPlate(box,DuelEdge,DuelGlass);
  DuelLabel(new Rect(123,663,225,24),card==null?"战术提示":(string)card["name"],17,DuelGold);
  string context=duelAttacker!=null?"高亮数字预示基础伤害和反伤。":
   unit!=null?string.Join(" · ",DuelUnitIndicators(unit,card).Select(mark=>mark.Name)):
   index>=0&&DuelHandTargets(index).Count==0&&(string)DuelMatch["phase"]=="battle"?DuelBlockedHandReason(index):
   index>=0&&index<DuelRows(duelState["playContext"]).Count?(string)duelState["playContext"][index]:"";
  DrawDuelPackParagraph(new Rect(123,692,225,string.IsNullOrEmpty(context)?86:48),
   card==null?instruction:(string)card["description"],14,DuelText);
  if(!string.IsNullOrEmpty(context))DrawDuelPackParagraph(new Rect(123,744,225,40),context,13,DuelTeal);
 }

 string DuelBlockedHandReason(int index){
  var hand=DuelRows(DuelPlayer["hand"]);
  if(index<0||index>=hand.Count)return "请选择一张手牌。";
  var card=DuelCard((string)hand[index]);
  int missing=((int?)card?["price"]??0)-((int?)DuelPlayer["pp"]??0);
  if((int?)DuelMatch["rules"]!=3&&missing>0)return "还差 "+missing+" PP。";
  if(((string)card?["kind"]=="unit"||(string)card?["kind"]=="amulet")&&
     DuelRows(DuelPlayer["board"]).Count>=DuelBoardCapacity)
   return "我方战场已满（5/5）。";
  return "当前没有可用的出牌目标。";
 }

 void HandleDuelBoardInput(Event ev,int hand,string unit,string destination){
  int control=Event.current!=null?GUIUtility.GetControlID(634057,FocusType.Passive):0;
  if(ev.type==EventType.MouseDown&&ev.button==0&&(hand>=0||destination!=null||DuelFriendlyLane.Contains(ev.mousePosition))){
   duelPressedHand=hand;
   duelPressedUnit=unit;
   duelPointerStart=ev.mousePosition;
   duelPressAt=Time.unscaledTime;
   duelBoardHeld=true;
   duelBoardControl=control;
   if(control!=0)GUIUtility.hotControl=control;
   ev.Use();
  }else if(ev.type==EventType.MouseDrag&&duelBoardHeld){
   if(!duelBoardDragging&&Vector2.Distance(duelPointerStart,ev.mousePosition)>9){
    duelBoardDragging=true;
    duelEvolution=null;
    if(duelPressedHand>=0){
     duelAttacker=null;
     duelPick=DuelHandTargets(duelPressedHand).Count>0?duelPressedHand:-1;
    }else{
     duelPick=-1;duelAttacker=DuelCanAttack(duelPressedUnit)?duelPressedUnit:null;
    }
   }
   ev.Use();
  }else if(ev.type==EventType.MouseUp&&ev.button==0&&duelBoardHeld){
   bool inspect=!duelBoardDragging&&Time.unscaledTime-duelPressAt>=.38f;
   if(inspect&&duelPressedHand>=0&&duelPressedHand==hand)
    InspectDuelHand(hand);
   else if(inspect&&unit!=null&&unit==duelPressedUnit)InspectDuelUnit(unit);
   else if(duelEvolution!=null){
    if(unit!=null&&IsDuelTarget(unit))DuelSend(duelEvolution,"unit",unit);
    else ShowDuelBoardHint("请选择高亮的己方随从强化。");
   }
   else if(destination!=null&&IsDuelTarget(destination))
    DuelCommit(duelPick>=0?"play":"attack",destination);
   else if(DuelFriendlyLane.Contains(ev.mousePosition)&&DuelUntargeted(duelPick))
    DuelCommit("play",JValue.CreateNull());
   else if(!duelBoardDragging){
    if(duelPressedHand>=0&&duelPressedHand==hand){
     if(DuelUntargeted(hand)){duelPick=hand;DuelCommit("play",JValue.CreateNull());}
     else if(DuelHandTargets(hand).Count>0){
      duelPick=duelPick==hand?-1:hand;duelAttacker=duelEvolution=null;
     }else ShowDuelBoardHint(DuelBlockedHandReason(hand));
    }else if(duelPressedUnit==unit&&DuelCanAttack(unit)){
     duelAttacker=duelAttacker==unit?null:unit;duelPick=-1;duelEvolution=null;
    }else if(unit!=null&&duelPressedUnit==unit){
     if(duelAttacker!=null||duelPick>=0)ShowDuelBoardHint("请选择高亮的合法目标。");
     else InspectDuelUnit(unit);
    }
    else ResetDuelBoardInput();
   }else{
    if(duelPressedHand>=0&&DuelHandTargets(duelPressedHand).Count==0)
     ShowDuelBoardHint(DuelBlockedHandReason(duelPressedHand));
    else if(duelAttacker!=null&&destination=="leader"&&DuelRows(DuelOpponent["board"]).Any(u=>DuelHasTrait(u,"guard")))
     ShowDuelBoardHint("场上有护卫，须先攻击护卫。");
    else if(duelPick>=0||duelAttacker!=null)
     ShowDuelBoardHint("请拖到高亮的位置或目标。");
    ResetDuelBoardInput();
   }
   duelPressedHand=-1;duelPressedUnit=null;duelBoardHeld=duelBoardDragging=false;
   if(duelBoardControl!=0&&GUIUtility.hotControl==duelBoardControl)GUIUtility.hotControl=0;
   ev.Use();
  }
 }

 void ShowDuelBoardHint(string message){
  duelBoardHint=message;duelHintUntil=Time.unscaledTime+1.8f;
 }

 bool DuelCanAttack(string id){
  return id!=null&&DuelRows(duelState["legalAttack"]).Any(u=>(string)u["id"]==id&&DuelRows(u["targets"]).Count>0);
 }

 void DrawDuelDragPreview(Vector2 pointer,string destination,JArray hand,JArray own){
  bool valid=destination!=null&&IsDuelTarget(destination)||DuelFriendlyLane.Contains(pointer)&&DuelUntargeted(duelPick);
  Color edge=valid?DuelTeal:DuelGold;
  if(duelPick>=0&&duelPick<hand.Count){
   var at=DuelPortrait(pointer.x,pointer.y-121,116,DuelHandAspect);
   DrawDuelTableCard(at,DuelCard((string)hand[duelPick]),null,edge,null);
  }else if(duelAttacker!=null&&own.Any(u=>(string)u["id"]==duelAttacker)){
   var at=DuelPortrait(pointer.x,pointer.y-22,44,1);
   GUI.DrawTexture(at,Texture2D.whiteTexture,ScaleMode.StretchToFill,true,0,edge,3,18);
  }
 }

 void DrawDuelSettlement(){
  string side=(string)DuelMatch?["result"];
  var tint=side=="player"?DuelGold:side=="ai"?DuelAttackColor:DuelMuted;
  Fill(DuelTable,new Color(.012f,.028f,.047f,.73f));
  DuelCardRim(new Rect(325,211,550,367),tint,DuelGlass,22);
  DuelLabel(new Rect(357,240,486,64),side=="player"?"对决胜利":side=="ai"?"对决落败":"对决平局",
   36,tint,TextAnchor.MiddleCenter);
  string reason=(string)DuelMatch["resultReason"];
  string why=reason=="deck_out"?"牌库已空，无法再抽牌":
   reason=="concede"?"本场已认输":reason=="simultaneous_leaders"?"双方主战者同时归零":
   (int)DuelPlayer["hp"]==0||(int)DuelOpponent["hp"]==0?"主战者生命归零":"";
  DuelLabel(new Rect(357,313,486,29),"第 "+DuelMatch["turn"]+" 回合  ·  "+DuelMatch["opponent"],17,DuelText,TextAnchor.MiddleCenter);
  if(why!="")DuelLabel(new Rect(357,343,486,24),why,15,DuelMuted,TextAnchor.MiddleCenter);
  DuelLabel(new Rect(357,388,234,41),"我方生命 "+DuelPlayer["hp"],20,DuelTeal,TextAnchor.MiddleCenter);
  DuelLabel(new Rect(609,388,234,41),"敌方生命 "+DuelOpponent["hp"],20,DuelGold,TextAnchor.MiddleCenter);
  if(DuelButton(new Rect(351,483,149,47),"回到牌组",true,16))DuelSend("leave");
  if(DuelButton(new Rect(513,483,149,47),"对战记录",true,16)){duelShowLog=true;duelLogPage=0;}
  if(DuelButton(new Rect(675,483,174,47),"同套牌随机再战",true,16))
   StartDuelWithPlayerDeck(DuelMatch["deck_name"],true);
 }

 static readonly string[] DuelGuideTopics={"起手与牌组","出牌与复习","攻击与护卫","回合与额外 PP","进化与超进化","战报与墓场"};

 void DrawDuelGuide(){
  Fill(DuelTable,new Color(.012f,.028f,.047f,.78f));
  DuelCardRim(new Rect(211,139,778,522),DuelGold,DuelGlass,20);
  DuelLabel(new Rect(240,162,712,48),"月庭对决 · 对战规则",28,DuelText);
  for(int i=0;i<DuelGuideTopics.Length;i++){
   if(DuelBoardAction(new Rect(240,232+i*54,184,46),DuelGuideTopics[i],i==duelGuidePage?DuelTeal:DuelEdge,true,16))
    duelGuidePage=i;
  }
  bool legacy=(int?)DuelMatch?["rules"]==3;
  string body;
  switch(duelGuidePage){
   case 0:body=legacy?"旧对局的起手牌进入候选区。新开一局便从牌组抽牌入手。":
    "从 40 张的套牌中抽四张。点牌面标记要重抽的牌，确认后留下其余牌。相同名称可以来自牌组里的另一张牌。\n\n每个自己的回合抽一张。第十张牌进墓场，牌库已空时需要抽牌的一方落败。";break;
   case 1:body=legacy?"旧对局在买入时支付 PP。拖动已经买入的牌后，轻点词面只翻面。上滑为良好，下滑为忘记。从正面滑一次，也会显示答案后自动评分并出牌。":
    "拖动手牌到我方战场或高亮目标。出牌时，词卡出现在牌面旁。轻点只翻面。上滑为良好，下滑为忘记。从正面滑一次，显示答案后会自动评分。\n\n评分后支付一次 PP。随从和护符留场，法术完成效果后进墓场。取消或没有到期词卡时，保留手牌和 PP。";break;
   case 2:body="拖动可攻击的随从到合法目标，也可以先点己方随从，再点目标。交战时双方以攻击力互相造成伤害。\n\n有护卫时须优先攻击护卫。随从通常要等到下一回合，迅击可立即攻击随从，疾驰也可立即攻击主战者。";break;
   case 3:body="自己的回合开始时 PP 上限加 1 并补满，常规上限 10。后手可临时增加 1 PP，第二次机会从后手第 6 回合开始。\n\n新对局里还能收回未用掉的额外 PP。回合按钮外沿显示余量，出牌复习时暂停计时。";break;
   case 4:body="普通进化提供 +2/+2，先手第 5 回合、后手第 4 回合解锁。超进化提供 +3/+3，分别在第 7 和第 6 回合解锁。\n\n每回合可付一次进化资源。超进化随从在自己的回合受到的伤害为 0，攻击并击倒敌方随从时额外伤害敌方主战者。";break;
   default:body="通过左下角打开战报。点牌库可以看牌数，点墓场可以核对已有公开记录。\n\n右键或长按牌可打开详情，查看费用、生命和当前能力。对战结束时可以继续查看战报，或者用同一套牌开新局。";break;
  }
  DuelLabel(new Rect(455,238,490,39),DuelGuideTopics[duelGuidePage],22,DuelTeal);
  DrawDuelPackParagraph(new Rect(455,302,483,226),body,17,DuelText);
  if(DuelButton(new Rect(763,579,186,47),"关闭规则",true,16))duelGuideOpen=false;
  var ev=Event.current;
  if(ev.type==EventType.KeyDown&&BackShortcut(ev)){duelGuideOpen=false;ev.Use();}
 }

 void DrawDuelMoveFeedback(){
  DrawDuelTurnDraw();
  float duration=DuelFeedbackAge;
  if(Time.unscaledTime<duelTurnBannerUntil&&DuelOrder==null&&duelPendingAction!="play"){
   var banner=new Rect(DuelFriendlyLane.center.x-117,DuelDividerY-12,234,24);
   var color=duelTurnBanner=="你的回合"?DuelTeal:DuelGold;
   DuelPlate(banner,color,new Color(.037f,.081f,.102f,.94f),10);
   DuelLabel(banner,duelTurnBanner,17,color,TextAnchor.MiddleCenter);
  }
  float impactAge=duration-DuelImpactStart((string)duelVisualEvent?["kind"]);
  if(duelVisualEvent!=null){
   if(DuelMotionEnabled&&duration<.95f)DrawDuelMotion(duration);
   if(impactAge>=0){
    if(duelImpactCuePending&&Event.current.type==EventType.Repaint){
     duelImpactCuePending=false;
     PlayStudyCue(attackSound,.34f);
    }
    if(impactAge<.72f)DrawDuelImpacts(impactAge);
   }
  }
  if(DuelOrder==null&&duelLastImpact!=null&&impactAge>=0)DrawDuelRecentImpact();
  if(Time.unscaledTime<duelHintUntil||(bool?)duelState["studyUnavailable"]==true){
   var box=new Rect(914,18,260,59);
   DuelPlate(box,DuelGold,DuelGlass,10);
   DrawDuelPackParagraph(new Rect(924,25,240,45),duelBoardHint,14,DuelGold);
  }else if(duelVisualEvent!=null&&Time.unscaledTime<duelCaptionUntil){
   var message=new Rect(914,18,260,59);
   DuelRounded(message,new Color(.024f,.052f,.07f,.84f),10);
   string caption=((string)duelVisualEvent["caption"]??"").Replace(" → "," 到 ");
   string synergy=impactAge>=0?DuelRows(duelVisualEvent["synergies"]).Values<string>().LastOrDefault():null;
   if(string.IsNullOrEmpty(synergy)){
    DrawDuelPackParagraph(new Rect(924,25,240,45),caption,14,DuelText);
   }else{
    DrawDuelPackParagraph(new Rect(924,22,240,19),caption,13,DuelText);
    DrawDuelPackParagraph(new Rect(924,42,240,31),synergy,14,DuelTeal);
   }
  }
 }

 bool DuelMotionEnabled=>presentationMotion!="none"&&presentationMotion!="reduced";
 bool DuelFastOpponent=>PlayerPrefs.GetInt(DuelFastOpponentKey,0)!=0;

 float DuelAnimationSpeed(string team)=>team=="ai"&&DuelFastOpponent?3.6f:
  presentationMotion=="fast"?1.5f:1f;
 float DuelFeedbackSpeed=>duelFeedbackSpeed;
 float DuelFeedbackAge=>(Time.unscaledTime-duelChangedAt)*DuelFeedbackSpeed;

 float DuelImpactStart(string kind){
  if(!DuelMotionEnabled)return 0;
  switch(kind){
   case "attack": return DuelAttackContact;
   case "play": return DuelPlayRevealDelay+DuelArrivalTime;
   case "evolve": return .24f;
   default: return 0;
  }
 }

 int? DuelPreImpactHp(string target,bool player){
  var before=DuelPreImpactSeat(player);
  if(before==null)return null;
  if(target=="leader")return (int?)before["hp"];
  return (int?)DuelRows(before["board"]).FirstOrDefault(unit=>(string)unit["id"]==target)?["hp"];
 }

 JToken DuelPreImpactSeat(bool player){
  return DuelFeedbackAge<DuelImpactStart((string)duelVisualEvent?["kind"])?
   duelPreviousMatch?["sides"]?[player?"player":"ai"]:null;
 }

 bool DuelPurchaseInFlight()=>DuelMotionEnabled&&(string)duelVisualEvent?["kind"]=="buy"&&
  (string)duelVisualEvent["team"]=="player"&&DuelFeedbackAge<DuelPurchaseTime;

 float DuelPlayRevealDelay=>(string)duelVisualEvent?["team"]=="ai"?DuelOpponentRevealTime:0;
 float DuelBoardPresentationTime(){
  string action=(string)duelVisualEvent?["kind"];
  float contact=DuelImpactStart(action);
  float duration=action=="play"?contact+DuelLandingGlowTime:action=="attack"?DuelAttackTime:
   action=="evolve"?DuelEvolutionTime:0;
  foreach(bool player in new[]{true,false}){
   var earlier=DuelPreviousBoard(player);
   if(earlier==null)continue;
   if(DuelLaneHasDeparture(player))duration=Mathf.Max(duration,contact+DuelExitTime+DuelLaneShiftTime);
   else if(action!="play"&&DuelCurrentBoard(player).Count!=earlier.Count)
    duration=Mathf.Max(duration,contact+DuelLaneShiftTime);
  }
  return duration;
 }
 bool DuelBoardActionInFlight()=>DuelMotionEnabled&&DuelFeedbackAge<DuelBoardPresentationTime();

 int DuelDrawCount=>Mathf.Clamp(((int?)duelTurnDraw?["placed"]??0)+((int?)duelTurnDraw?["discarded"]??0),0,12);
 float DuelDrawDelay=>DuelDrawCount<2?0:Mathf.Min(.065f,.24f/(DuelDrawCount-1));
 float DuelDrawDuration=>DuelDrawTime+Mathf.Max(0,DuelDrawCount-1)*DuelDrawDelay;
 float DuelDrawSpeed=>duelDrawSpeed;
 float DuelDrawAge=>(Time.unscaledTime-duelDrawStartedAt)*DuelDrawSpeed;
 bool DuelDrawInFlight()=>DuelMotionEnabled&&duelTurnDraw!=null&&duelDrawStartedAt>=0&&
  DuelDrawAge<DuelDrawDuration;

 bool DuelHandDrawPending(bool ours,int index,int count){
  if(!DuelDrawInFlight()||((string)duelTurnDraw["team"]=="player")!=ours)return false;
  int drawIndex=index-(count-((int?)duelTurnDraw["placed"]??0));
  return drawIndex>=0&&DuelDrawAge<DuelDrawTime+drawIndex*DuelDrawDelay;
 }

 void DrawDuelTurnDraw(){
  if(!DuelDrawInFlight())return;
  bool ours=(string)duelTurnDraw["team"]=="player";
  var hand=DuelRows(DuelPlayer["hand"]);
  var from=ours?new Vector2(424,733):new Vector2(821,80);
  int placed=(int?)duelTurnDraw["placed"]??0;
  for(int i=0;i<DuelDrawCount;i++){
   float age=DuelDrawAge-i*DuelDrawDelay;
   if(age<0||age>=DuelDrawTime)continue;
   int index=hand.Count-placed+i;
   bool visible=ours&&i<placed&&index>=0&&index<hand.Count;
   int opponentCount=(int)DuelOpponent["handCount"];
   var destination=visible?DuelHandRect(index,hand.Count):!ours&&i<placed?
    DuelEnemyHandRect(Mathf.Max(0,opponentCount-placed+i),opponentCount):
    DuelPortrait(from.x,ours?751:105,31,DuelHandAspect);
   float progress=Mathf.SmoothStep(0,1,Mathf.Clamp01(age/DuelDrawTime));
   var center=DuelFlightPoint(from,destination.center,progress,ours?37:17);
   float height=Mathf.Lerp(78,destination.height,progress);
   var rect=DuelPortrait(center.x,center.y-height*.5f,height,DuelHandAspect);
   if(!visible){DrawDuelHandBack(rect,new Color(.60f,.52f,.35f));continue;}
   var matrix=GUI.matrix;
   GUI.matrix=matrix*DuelCardRotation(rect,DuelHandAngle(index,hand.Count)*progress);
   try{
    Color final=DuelHandTargets(index).Count>0?DuelTeal:DuelEdge;
    DrawDuelTableCard(rect,DuelCard((string)hand[index]),null,Color.Lerp(DuelGold,final,progress),null);
   }finally{GUI.matrix=matrix;}
  }
 }

 Rect DuelUnitMotionRect(Rect rect,string id,bool ours){
  if(!DuelMotionEnabled||duelVisualEvent==null||
   (string)duelVisualEvent["unit"]!=id||((string)duelVisualEvent["team"]=="player")!=ours)return rect;
  float elapsed=DuelFeedbackAge;
  string kind=(string)duelVisualEvent["kind"];
  if(kind=="attack"&&elapsed<DuelAttackTime){
   const float recoil=.055f;
   float reach=elapsed<recoil?Mathf.SmoothStep(0,-.11f,elapsed/recoil):
    elapsed<DuelAttackContact?Mathf.SmoothStep(-.11f,1,Mathf.InverseLerp(recoil,DuelAttackContact,elapsed)):
    Mathf.SmoothStep(1,0,Mathf.InverseLerp(DuelAttackContact,DuelAttackTime,elapsed));
   return DuelAttackPosition(rect,ours,reach);
  }
  return rect;
 }

 Rect DuelAttackPosition(Rect rect,bool ours,float reach){
  string id=(string)duelVisualEvent?["target"];
  var target=DuelBattleTargetRect(duelPreviousMatch,id,!ours)??DuelBattleTargetRect(DuelMatch,id,!ours);
  if(!target.HasValue)return rect;
  var defender=target.Value;
  float contact=ours?defender.yMax+rect.height*.5f-7:defender.yMin-rect.height*.5f+7;
  rect.center=Vector2.LerpUnclamped(rect.center,new Vector2(defender.center.x,contact),reach);
  return rect;
 }

 Rect? DuelImpactVisualRect(string id,bool player){
  var current=DuelBattleTargetRect(DuelMatch,id,player);
  if(id=="leader")return current;
  if(current.HasValue)return DuelUnitMotionRect(DuelLaneMotionRect(current.Value,id,player),id,player);
  var earlier=DuelBattleTargetRect(duelPreviousMatch,id,player);
  return earlier.HasValue?DuelDepartureAnchor(earlier.Value,id,player):(Rect?)null;
 }

 void DrawDuelAttackTrace(){
  if(!DuelMotionEnabled||(string)duelVisualEvent?["kind"]!="attack")return;
  const float windup=.064f;
  float elapsed=DuelFeedbackAge;
  if(elapsed<windup||elapsed>DuelAttackContact+.11f)return;
  bool ours=(string)duelVisualEvent["team"]=="player";
  string id=(string)duelVisualEvent["unit"];
  var origin=DuelBattleTargetRect(duelPreviousMatch,id,ours)??DuelBattleTargetRect(DuelMatch,id,ours);
  string targetId=(string)duelVisualEvent["target"];
  var target=DuelBattleTargetRect(duelPreviousMatch,targetId,!ours)??DuelBattleTargetRect(DuelMatch,targetId,!ours);
  if(!origin.HasValue||!target.HasValue)return;
  var attacker=origin.Value;
  var defender=target.Value;
  float direction=ours?-1:1;
  var from=new Vector2(attacker.center.x,attacker.center.y+direction*(attacker.height*.5f+4));
  var to=new Vector2(defender.center.x,defender.center.y-direction*(defender.height*.5f+5));
  float head=Mathf.InverseLerp(windup,DuelAttackContact,elapsed);
  float tail=Mathf.InverseLerp(windup+.055f,DuelAttackContact+.11f,elapsed);
  float opacity=1-Mathf.InverseLerp(DuelAttackContact,DuelAttackContact+.11f,elapsed);
  DrawDuelFlightTrail(from,to,head,tail,18,DuelAttackColor,opacity);
 }

 void DrawDuelMotion(float elapsed){
  string kind=(string)duelVisualEvent["kind"];
  bool ours=(string)duelVisualEvent["team"]=="player";
  string id=(string)duelVisualEvent["unit"];
  string cardId=(string)duelVisualEvent["card"];
  if(kind=="evolve"&&elapsed<DuelEvolutionTime){
   var rect=DuelBattleTargetRect(DuelMatch,id,ours);
   var units=DuelRows(DuelMatch?["sides"]?[ours?"player":"ai"]?["board"]);
   var unit=units.FirstOrDefault(item=>(string)item["id"]==id);
   if(!rect.HasValue||unit==null)return;
   bool enhanced=(string)unit["evolution"]=="super";
   var edge=enhanced?DuelViolet:DuelGold;
   DrawDuelActionRim(rect.Value,edge,elapsed/DuelEvolutionTime);
   DrawDuelContactBurst(rect.Value.center,edge,elapsed/DuelEvolutionTime,48,8);
   DrawDuelEvolutionPips(rect.Value,enhanced,edge);
  }else if(kind=="play"&&elapsed<DuelPlayRevealDelay+DuelArrivalTime+DuelLandingGlowTime){
   var rect=DuelBattleTargetRect(DuelMatch,id,ours);
   string target=(string)duelVisualEvent["target"];
   var destination=rect?.center??DuelBattleTargetPoint(DuelMatch,target,!ours)??
    DuelBattleTargetPoint(duelPreviousMatch,target,!ours)??new Vector2(DuelFriendlyLane.center.x,DuelDividerY);
   Color tint=ours?DuelTeal:DuelGold;
   float landing=elapsed-DuelPlayRevealDelay;
   if(landing>=DuelArrivalTime){
    float settle=(landing-DuelArrivalTime)/DuelLandingGlowTime;
    if(rect.HasValue)DrawDuelActionRim(rect.Value,tint,settle);
    else DrawDuelContactBurst(destination,tint,settle,28,6);
   }else if(!string.IsNullOrEmpty(cardId)){
    var shown=ours?DuelReviewSpotlight():DuelSpotlight;
    if(landing<0){
     int before=Mathf.Max(1,(int?)duelPreviousMatch?["sides"]?["ai"]?["handCount"]??1);
     var hand=DuelEnemyHandRect(before-1,before);
     float progress=Mathf.SmoothStep(0,1,Mathf.Clamp01(elapsed/DuelCenterRevealTime));
     float turn=Mathf.SmoothStep(0,1,Mathf.InverseLerp(.22f,.78f,progress));
     var fly=DuelFlightRect(hand,shown,progress,22);
     float squeeze=Mathf.Abs(1-2*turn);
     if(squeeze<.10f){
      var edge=new Rect(fly.center.x-DuelViewWidth(2),fly.y,DuelViewWidth(4),fly.height);
      DuelRounded(edge,DuelGold,2);
     }else{
      var center=fly.center;
      fly.width*=squeeze;fly.center=center;
      if(turn<.5f)DrawDuelHandBack(fly,DuelGold);
      else DrawDuelTableCard(fly,DuelCard(cardId),null,tint,null);
     }
    }else{
     var end=rect??DuelPortrait(destination.x,destination.y-24,48,DuelHandAspect);
     float progress=Mathf.SmoothStep(0,1,landing/DuelArrivalTime);
     DrawDuelTableCard(DuelFlightRect(shown,end,progress,26),DuelCard(cardId),null,tint,null);
    }
   }
  }else if(ours&&kind=="buy"&&elapsed<DuelPurchaseTime+.17f){
   var hand=DuelRows(DuelPlayer?["hand"]);
   if(hand.Count==0)return;
   var destination=DuelHandRect(hand.Count-1,hand.Count);
   if(!DuelPurchaseInFlight()){
    DrawDuelActionRim(destination,DuelGold,(elapsed-DuelPurchaseTime)/.17f);
    return;
   }
   bool hasOrigin=duelBuyOriginRevision>=0&&duelBuyOriginRevision==(int?)duelPreviousMatch?["revision"];
   var origin=hasOrigin?duelBuyOrigin:DuelMarketTray.center;
   float travel=Mathf.SmoothStep(0,1,elapsed/DuelPurchaseTime);
   var at=DuelFlightPoint(origin,destination.center,travel,62);
   DrawDuelFlightTrail(origin,destination.center,travel,Mathf.Max(0,travel-.35f),62,DuelGold,.75f);
   float height=Mathf.Lerp(104,destination.height,travel);
   DrawDuelTableCard(DuelPortrait(at.x,at.y-height*.5f,height,DuelHandAspect),DuelCard(cardId??(string)hand.Last),null,DuelGold,null);
  }
 }

 static Vector2 DuelFlightPoint(Vector2 start,Vector2 end,float progress,float lift){
  var point=Vector2.Lerp(start,end,progress);
  point.y-=Mathf.Sin(progress*Mathf.PI)*lift;
  return point;
 }

 static Rect DuelFlightRect(Rect start,Rect end,float progress,float lift){
  var size=Vector2.Lerp(start.size,end.size,progress);
  var center=DuelFlightPoint(start.center,end.center,progress,lift);
  return new Rect(center-size*.5f,size);
 }

 void DrawDuelFlightTrail(Vector2 start,Vector2 end,float head,float tail,float lift,Color tint,float opacity){
  const int segments=7;
  var previous=DuelFlightPoint(start,end,tail,lift);
  for(int i=1;i<=segments;i++){
   float step=i/(float)segments;
   var current=DuelFlightPoint(start,end,Mathf.Lerp(tail,head,step),lift);
   float weight=opacity*step;
   Stroke(previous,current,2+step*4,new Color(tint.r,tint.g,tint.b,weight*.48f));
   Stroke(previous,current,1.4f,new Color(1,.92f,.72f,weight*.9f));
   previous=current;
  }
 }

 void DrawDuelContactBurst(Vector2 center,Color tint,float progress,float radius,int facets){
  var paint=new Color(tint.r,tint.g,tint.b,1-Mathf.Clamp01(progress));
  float spread=Mathf.SmoothStep(.28f,1,progress);
  for(int i=0;i<facets;i++){
   float angle=(i+.5f)*(Mathf.PI*2/facets);
   var direction=new Vector2(DuelViewWidth(Mathf.Cos(angle)),Mathf.Sin(angle));
   Stroke(center+direction*(radius*spread),center+direction*(radius*spread+11*(1-progress)),2.8f,paint);
  }
 }

 void DrawDuelActionRim(Rect card,Color edge,float elapsed){
  float margin=DuelViewWidth(3+elapsed*7);
  var halo=Rect.MinMaxRect(card.x-margin,card.y-4,card.xMax+margin,card.yMax+4);
  GUI.DrawTexture(halo,Texture2D.whiteTexture,ScaleMode.StretchToFill,true,0,
   new Color(edge.r,edge.g,edge.b,1-Mathf.Clamp01(elapsed)),3,12);
 }

 void DrawDuelOpening(JArray hand){
  Fill(DuelTable,new Color(.015f,.032f,.046f,.79f));
  DuelFrame(new Rect(221,157,758,502),DuelEdge,DuelGlass);
  DuelLabel(new Rect(245,171,710,56),(string)DuelMatch["first"]=="player"?"准备起手 · 你先手":"准备起手 · 你后手",29,DuelText,TextAnchor.MiddleCenter);
  string openingHelp=(int?)DuelMatch["rules"]==3?"继续旧对局 · 起手牌进入候选区":
   "这四张是起手牌。点选要重抽的牌，保留其余手牌。";
  DuelLabel(new Rect(245,234,710,26),openingHelp,17,DuelMuted,TextAnchor.MiddleCenter);
  int cheap=hand.Where((row,i)=>!duelOpeningSelection.Contains(i)).Count(row=>(int)DuelCard((string)row)["price"]<=1);
  string guidance=cheap>0?"当前保留 "+cheap+" 张费用不超过 1 PP 的牌":
   "没有保留 1 PP 牌。重抽高费牌可争取首回合行动。";
  DuelLabel(new Rect(259,257,682,23),guidance,14,cheap>0?DuelTeal:DuelGold,TextAnchor.MiddleCenter);
  for(int i=0;i<hand.Count;i++){
   float x=301+i*155;
   bool selected=duelOpeningSelection.Contains(i);
   var card=DuelCard((string)hand[i]);
   float height=Mathf.Min(174,138/DuelViewWidth(1,DuelHandAspect));
   var portrait=DuelPortrait(x+68,(selected?292:280)+174-height,height,DuelHandAspect);
   DrawDuelTableCard(portrait,card,null,selected?DuelGold:(int)card["price"]<=1?DuelTeal:DuelEdge,null);
   var status=new Rect(x,469,137,35);
   DuelPlate(status,selected?DuelGold:DuelEdge,DuelGlass,7);
   DuelLabel(status,selected?"重抽此牌":"保留此牌",15,selected?DuelGold:DuelText,TextAnchor.MiddleCenter);
   var hit=Rect.MinMaxRect(Mathf.Min(portrait.xMin,status.xMin),portrait.yMin,Mathf.Max(portrait.xMax,status.xMax),status.yMax);
   if(!duelLoading&&!duelConfirmLeave&&GUI.Button(hit,GUIContent.none,GUIStyle.none))
    if(!duelOpeningSelection.Remove(i))duelOpeningSelection.Add(i);
  }
  if(DuelButton(new Rect(435,540,330,58),duelOpeningSelection.Count==0?"保留起手 · 开始对决":"重抽 "+duelOpeningSelection.Count+" 张 · 开始对决",true,18))
   DuelSend("opening","indices",new JArray(duelOpeningSelection.OrderBy(x=>x)));
  if(DuelButton(new Rect(448,611,304,35),"返回牌组",true,14))duelConfirmLeave=true;
 }

 void DrawDuelLog(){
  Fill(DuelTable,new Color(.015f,.032f,.046f,.78f));
  DuelFrame(new Rect(267,120,666,556),DuelEdge,DuelGlass);
  DuelLabel(new Rect(293,130,570,43),"对战记录",26,DuelText);
  if(DuelButton(new Rect(711,129,195,43),duelLogDamageOnly?"显示全部记录":"只看交锋",true,14)){
   duelLogDamageOnly=!duelLogDamageOnly;duelLogPage=0;
  }
  var all=DuelRows(DuelMatch["log"]).Values<string>().Where(row=>!duelLogDamageOnly||DuelIsImpactLog(row)).ToArray();
  const int pageLength=10;
  int pages=Mathf.Max(1,(all.Length+pageLength-1)/pageLength);
  duelLogPage=Mathf.Clamp(duelLogPage,0,pages-1);
  int end=all.Length-duelLogPage*pageLength;
  var logs=all.Skip(Mathf.Max(0,end-pageLength)).Take(Mathf.Min(end,pageLength)).ToArray();
  for(int i=0;i<logs.Length;i++){
   var r=new Rect(291,182+i*42,612,42);
   if(i%2==0)Fill(r,new Color(.10f,.17f,.19f));
   DrawDuelPackParagraph(new Rect(r.x+8,r.y+3,r.width-16,36),logs[i].Replace(" → "," 到 "),14,DuelIsImpactLog(logs[i])?DuelGold:DuelText);
  }
  if(DuelButton(new Rect(291,611,90,43),"较早",duelLogPage+1<pages,14))duelLogPage++;
  if(DuelButton(new Rect(389,611,90,43),"较新",duelLogPage>0,14))duelLogPage--;
  DuelLabel(new Rect(492,611,130,43),(duelLogPage+1)+" / "+pages,14,DuelMuted);
  if(DuelButton(new Rect(737,611,168,43),"返回战场"))duelShowLog=false;
 }
 bool DuelIsImpactLog(string row)=>row.Contains("生命 ")||row.Contains("点伤害")||row.Contains("反伤")||row.Contains("退场");
}
