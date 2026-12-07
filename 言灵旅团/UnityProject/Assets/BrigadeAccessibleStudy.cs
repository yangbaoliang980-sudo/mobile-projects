using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 const string AccessibleStudyKey="AccessibleStudy";
 const string AccessibleStudyX="AccessibleStudyX";
 const string AccessibleStudyY="AccessibleStudyY";
 bool accessiblePressed,accessibleMoving,accessibleMovedTooSoon;
 int accessibleControl;
 float accessibleDownAt;
 Vector2 accessibleDown,accessibleGrab,accessibleCenter;
 string battleSyncMessage,accessibleBattleId;
 JObject battleSyncChoice;
 string battleSyncDirection;
 bool battleSyncRequested,ratingGestureInFlight;

 bool AccessibleStudyEnabled=>PlayerPrefs.GetInt(AccessibleStudyKey,0)!=0;
 bool ShowAccessibleStudy=>Application.platform==RuntimePlatform.Android&&!battleMenu&&!relicPanel
  &&!battleSettings&&!confirmLeaveBattle&&!artCredits&&session?.settlement==null&&session?.closed!=true;

 Rect AccessibleStudyArea(){
  var safe=Screen.safeArea;
  float sx=1200f/Screen.width,sy=800f/Screen.height;
  return Rect.MinMaxRect(safe.xMin*sx+8,(Screen.height-safe.yMax)*sy+8,
   safe.xMax*sx-8,(Screen.height-safe.yMin)*sy-8);
 }
 Rect AccessibleStudyRect(){
  Rect area=AccessibleStudyArea();
  var point=accessibleMoving?accessibleCenter:new Vector2(
   Mathf.Lerp(area.xMin+79,area.xMax-79,PlayerPrefs.GetFloat(AccessibleStudyX,.05f)),
   Mathf.Lerp(area.yMin+35,area.yMax-35,PlayerPrefs.GetFloat(AccessibleStudyY,.56f)));
  point.x=Mathf.Clamp(point.x,area.xMin+79,area.xMax-79);
  point.y=Mathf.Clamp(point.y,area.yMin+35,area.yMax-35);
  return new Rect(point.x-79,point.y-35,158,70);
 }
 void CancelAccessiblePointer(){
  if(accessiblePressed&&GUIUtility.hotControl==accessibleControl)GUIUtility.hotControl=0;
  accessiblePressed=accessibleMoving=false;
 }
 void ReadAccessibleGesture(){
  if(accessibleBattleId!=session.id){
   accessibleBattleId=session.id;
   battleSyncMessage=null;
   CancelAccessiblePointer();
  }
  ReadAccessibleGesture(ExecuteAccessibleSwipe,617412);
 }
 void ReadAccessibleGesture(System.Action<Vector2> swipe,int hint,Rect? hitArea=null){
  var e=Event.current;
  int control=GUIUtility.GetControlID(hint,FocusType.Passive);
  if(e.type==EventType.MouseDown&&e.button==0&&GUIUtility.hotControl==0){
   var area=hitArea??AccessibleStudyRect();
   if(!area.Contains(e.mousePosition))return;
   accessiblePressed=true;
   accessibleMoving=accessibleMovedTooSoon=false;
   accessibleDown=e.mousePosition;
   accessibleGrab=area.center-accessibleDown;
   accessibleDownAt=Time.realtimeSinceStartup;
   accessibleControl=control;
   GUIUtility.hotControl=control;
   e.Use();
  }else if(accessiblePressed&&GUIUtility.hotControl==control){
   Vector2 delta=e.mousePosition-accessibleDown;
   float elapsed=Time.realtimeSinceStartup-accessibleDownAt;
   if(e.type==EventType.MouseDrag){
    if(delta.sqrMagnitude>100&&!accessibleMoving){
     if(elapsed>=.35f&&!accessibleMovedTooSoon)accessibleMoving=true;
     else accessibleMovedTooSoon=true;
    }
    if(accessibleMoving)accessibleCenter=e.mousePosition+accessibleGrab;
    e.Use();
   }else if(e.type==EventType.MouseUp){
    if(accessibleMoving){
     Rect area=AccessibleStudyArea();
     Vector2 point=AccessibleStudyRect().center;
     PlayerPrefs.SetFloat(AccessibleStudyX,Mathf.InverseLerp(area.xMin+79,area.xMax-79,point.x));
     PlayerPrefs.SetFloat(AccessibleStudyY,Mathf.InverseLerp(area.yMin+35,area.yMax-35,point.y));
     PlayerPrefs.Save();
    }else if(delta.sqrMagnitude<100&&elapsed<.35f){
     PlayerPrefs.SetInt(AccessibleStudyKey,AccessibleStudyEnabled?0:1);
     PlayerPrefs.Save();
   }else if(AccessibleStudyEnabled&&(accessibleMovedTooSoon||elapsed<.35f)){
     swipe(delta);
    }
    CancelAccessiblePointer();
    GUIUtility.hotControl=0;
    e.Use();
   }
  }
 }
 void ExecuteAccessibleSwipe(Vector2 delta){
  float x=Mathf.Abs(delta.x),y=Mathf.Abs(delta.y);
  if(x>=30&&x>y*1.25f){
   if(delta.x>0)RequestBattleSync();
   else if(!battleSyncRequested){RequestReviewUndo();if(undoPressed)ResetMobileBackReading();}
  }else if(y>=30&&y>x*1.25f&&session.frame.outcome=="ONGOING"&&!battleSyncRequested){
   var card=session.hand?.FirstOrDefault(c=>c.token==selected?.token)
    ??session.hand?.FirstOrDefault(c=>c.token==mobilePreferredCard)??session.hand?.FirstOrDefault();
   MobileRate(card,delta.y<0?3:1);
  }
 }
 void PaintAccessibleStudy(){
  Rect rect=AccessibleStudyRect();
  Sheet(rect,AccessibleStudyEnabled?ivory:paper);
  Type(new Rect(rect.x+4,rect.y+5,rect.width-8,29),AccessibleStudyEnabled?"无障碍学习 · 开":"无障碍学习 · 关",15,navy);
  Type(new Rect(rect.x+4,rect.y+34,rect.width-8,28),AccessibleStudyEnabled?"↑ 良好  ↓ 忘记\n← 撤回  → 同步":"轻点开启 · 长按移动",13,navy);
  string message=battleSyncRequested&&!string.IsNullOrEmpty(accountFeedback)?accountFeedback:battleSyncMessage;
  if(!string.IsNullOrEmpty(message)){
   Rect banner=new Rect(290,rect.y<180?180:104,620,60);
   Sheet(banner,ivory);
   Type(new Rect(banner.x+12,banner.y+5,banner.width-24,banner.height-10),message,16,navy);
  }
 }
 void RequestBattleSync(){
  if(battleSyncRequested||battleSyncChoice!=null||session==null)return;
  if(qaDemoSource){battleSyncMessage="请先在词卡中关联 AnkiWeb 账户。";return;}
  StartCoroutine(SyncDuringBattle());
 }
 IEnumerator SyncDuringBattle(string direction=null){
  battleSyncRequested=true;
  battleSyncMessage="正在准备同步 AnkiWeb…";
  string battleId=session.id;
  try{
   while(busy||ratingGestureInFlight)yield return null;
   if(session?.id!=battleId){battleSyncMessage="战斗已切换，请再右滑同步。";yield break;}
   busy=true;
   var request=new JObject{["op"]="accountSync",["battle"]=battleId};
   if(direction!=null){
    request["direction"]=direction;
    request["confirmation"]=battleSyncChoice?["confirmation"];
   }
   battleSyncChoice=null;
   battleSyncDirection=null;
   JObject result=null;
   notice="";
   accountFeedback="";
   yield return Fetch("studyAdventure",request,value=>result=value);
   if(result==null){
    battleSyncMessage=notice;
    yield break;
   }
   Session updated=result["session"]?.ToObject<Session>();
   if(updated?.id==battleId){
    session=updated;
    selected=updated.selected;
    ClearFace();
    ResetMobileBackReading();
    mobileStudyFace=null;
    picked=null;
   }
   string state=(string)result["state"];
   if(state=="full"){
    battleSyncChoice=result;
    battleSyncMessage=null;
   }else if(state=="error"){
    battleSyncMessage=((string)result["message"]??"同步未完成。")+" 可继续学习或右滑重试。";
   }else{
    battleSyncMessage="同步完成 · 从同步后的资料库继续学习";
   }
   notice="";
  }finally{
   battleSyncRequested=false;
   busy=false;
  }
  if(battleSyncChoice==null&&session?.id==battleId&&!session.closed
    &&(session.pending_action!=null||session.pending_end!=null||session.timeline!=null||!string.IsNullOrEmpty(session.overlay_exit))){
   busy=true;
   try{yield return AdvanceBattle();}finally{busy=false;}
  }
 }
 void DrawBattleSyncChoice(){
  Fill(new Rect(0,0,1200,800),new Color(.06f,.12f,.22f,.6f));
  Sheet(new Rect(205,185,790,430),ivory);
  Type(new Rect(232,209,736,50),"AnkiWeb 需要全量同步",25,navy);
  Type(new Rect(250,270,700,104),(string)battleSyncChoice["message"],19,navy);
  var directions=battleSyncChoice["directions"] as JArray;
  if(battleSyncDirection==null){
   if(directions?.Any(v=>(string)v=="upload")==true&&HudButton(new Rect(248,405,330,50),"选择以上传为准"))battleSyncDirection="upload";
   if(directions?.Any(v=>(string)v=="download")==true&&HudButton(new Rect(622,405,330,50),"选择以下载为准"))battleSyncDirection="download";
  }else if(HudButton(new Rect(350,405,500,50),battleSyncDirection=="upload"?"确认替换 AnkiWeb 资料库":"确认替换手机本地资料库")){
   StartCoroutine(SyncDuringBattle(battleSyncDirection));
  }
  if(HudButton(new Rect(430,522,340,52),"返回战斗")){
   battleSyncChoice=null;
   battleSyncDirection=null;
   battleSyncMessage="已取消全量同步 · 可继续学习或右滑重试";
   if(!busy)StartCoroutine(SendUbRequests());
  }
 }
}
