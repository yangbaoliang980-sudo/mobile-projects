using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 string duelStudyPageSource,duelStudyPageRich;
 Vector2 duelStudyPageSize;
 int duelStudyPageFont;
 string[] duelStudyPages;
 bool duelStudyRichPage;
 float duelAutoScoreAt=-1;
 bool duelSyncing;
 JObject duelSyncChoice;
 string duelSyncMessage,duelFullDirection,duelStagedOrder;
 int duelStagedRating,duelRatingSequence;
 bool DuelSyncLocked=>duelSyncing||duelSyncChoice!=null;
 bool DuelAccessibleRating=>Application.platform==RuntimePlatform.Android&&AccessibleStudyEnabled;
 float DuelGradeDelay=>BackSeconds+FinalCardPause;

 Rect DuelStudyRect(StudyLayoutOptions layout){
  var size=StudyRect(layout).size;
  var reveal=DuelSpotlight;
  float left=Mathf.Min(reveal.xMax+22,DuelTable.xMax-26-size.x);
  return new Rect(left,reveal.center.y-size.y*.5f,size.x,size.y);
 }

 Rect DuelReviewSpotlight(){
  var reveal=DuelSpotlight;
  reveal.x=Mathf.Min(reveal.x,DuelStudyRect(StudyLayout).x-22-reveal.width);
  return reveal;
 }

 Rect DuelStudyPaper(Rect box)=>StudyCardBody(box);

 void DrawDuelLoadingWord(){
  if(!DrawDuelReviewPresentation())return;
  var box=DuelStudyRect(StudyLayout);
  Sheet(box,ivory);
  Type(DuelStudyPaper(box),"正在抽取词卡…",17,navy,TextAnchor.MiddleCenter);
 }

 int DuelWordFont=>Application.platform==RuntimePlatform.Android?Mathf.RoundToInt(MobileStudyFont):StudyLayout.font;
 GUIStyle DuelWordStyle(string text,bool rich){
  var style=TemplateStudyTextStyle(text,rich);
  style.fontSize=DuelWordFont;
  return style;
 }

 static string DuelWordGesture(Vector2 movement){
  float vertical=Mathf.Abs(movement.y);
  if(vertical>32&&vertical>Mathf.Abs(movement.x))return movement.y<0?"up":"down";
  return movement.sqrMagnitude<144?"tap":null;
 }

 void PaginateDuelStudy(string text,string rich,Rect area){
  if(duelStudyPages!=null&&text==duelStudyPageSource&&rich==duelStudyPageRich&&
     area.size==duelStudyPageSize&&duelStudyPageFont==DuelWordFont)return;
  duelStudyPageSource=text;duelStudyPageRich=rich;duelStudyPageSize=area.size;duelStudyPageFont=DuelWordFont;
  if(!string.IsNullOrEmpty(rich)&&DuelWordStyle(text,true).CalcHeight(new GUIContent(rich),area.width)<=area.height){
   duelStudyPages=new[]{rich};
   duelStudyRichPage=true;
   return;
  }
  duelStudyRichPage=false;
  var pages=new List<string>();
  var ends=StringInfo.ParseCombiningCharacters(text).Concat(new[]{text.Length}).ToArray();
  var style=DuelWordStyle(text,false);
  for(int start=0;start<ends.Length-1;){
   int low=start+1,high=ends.Length-1,fit=low;
   while(low<=high){
    int mid=(low+high)/2;
    var part=text.Substring(ends[start],ends[mid]-ends[start]);
    if(style.CalcHeight(new GUIContent(part),area.width)<=area.height){fit=mid;low=mid+1;}else high=mid-1;
   }
   pages.Add(text.Substring(ends[start],ends[fit]-ends[start]));
   start=fit;
  }
  duelStudyPages=pages.Count==0?new[]{""}:pages.ToArray();
 }

 void DrawDuelWord(){
  if(!DrawDuelReviewPresentation())return;
  var order=DuelOrder;
  if(duelReadId!=(string)order["id"]){
   duelReadId=(string)order["id"];
   duelTrackingDrag=false;
   duelReadingPage=0;
   duelAutoScoreAt=-1;
  }
  var word=order["card"];
  var back=order["face"] as JObject;
  bool staged=duelStagedOrder==duelReadId;
  bool settling=order["rating"]?.Type==JTokenType.Integer||duelPendingAction=="rate";
  int swipe=(int?)order["swipe"]??0;
  bool automatic=back!=null&&(swipe==1||swipe==3);
  bool canCancel=!settling&&!duelLoading&&!DuelSyncLocked;
  bool ready=canCancel&&duelError==""&&!automatic&&!staged;
  var box=DuelStudyRect(StudyLayout);
  var paper=DuelStudyPaper(box);
  if(back!=null)paper.height+=29;
  var content=StudyCardContent(paper,StudyLayout);
  string plain=(string)(back==null?word["front_display"]:back["back_display"]);
  if(string.IsNullOrWhiteSpace(plain))plain="—";
  string rich=(string)(back==null?word["front_rich"]:back["back_rich"]);
  if(plain=="—"&&string.IsNullOrWhiteSpace(rich))rich=null;
  Sheet(box,ivory);
  Type(new Rect(box.x+16,box.y+8,box.width-32,30),"出牌复习 · "+(back==null?"词卡正面":"词卡反面"),
   18,navy,TextAnchor.MiddleLeft);
  Fill(paper,new Color(.92f,.93f,.96f,.86f));
  PaginateDuelStudy(plain,rich,content);
  duelReadingPage=Mathf.Clamp(duelReadingPage,0,duelStudyPages.Length-1);
  string page=duelStudyPages[duelReadingPage];
  GUI.Label(content,page,DuelWordStyle(duelStudyRichPage?plain:page,duelStudyRichPage));
  string hint=settling?"正在核对评分":staged?(duelStagedRating==3?"良好":"忘记")+" · 左滑可撤回":automatic?(swipe==3?"良好":"忘记")+" · 查看反面后自动提交":
   DuelRatingShortcutHint(back!=null);
  Type(new Rect(box.x+12,box.yMax-62,box.width-24,22),hint,14,navy,TextAnchor.MiddleCenter);
  DrawDuelStudyActions(box,back!=null,ready,canCancel);
  if(duelError!="")DrawDuelError(new Rect(294,745,702,43));
  HandleDuelStudyGesture(Event.current,paper,back!=null,ready,!canCancel);
  if(Event.current.type!=EventType.Repaint)return;
  if(!automatic){duelAutoScoreAt=-1;return;}
  if(duelAutoScoreAt<0)duelAutoScoreAt=Time.unscaledTime+DuelGradeDelay;
  if(canCancel&&duelError==""&&Time.unscaledTime>=duelAutoScoreAt)DuelSend("rate","rating",swipe);
 }

 void DrawDuelStudyActions(Rect box,bool flipped,bool ready,bool canCancel){
  float y=box.yMax-35;
  var left=new Rect(box.x+14,y,66,25);
  if(duelStudyPages.Length>1){
   if(DuelButton(left,"上一页",canCancel&&duelReadingPage>0,12))duelReadingPage--;
   if(DuelButton(new Rect(left.xMax+5,y,66,25),"下一页",canCancel&&duelReadingPage+1<duelStudyPages.Length,12))duelReadingPage++;
   Type(new Rect(left.xMax+76,y,64,25),(duelReadingPage+1)+"/"+duelStudyPages.Length,13,navy,TextAnchor.MiddleCenter);
  }else if(!flipped&&DuelButton(left,"翻面",ready,12))DuelSend("flip");
  if(DuelButton(new Rect(box.xMax-80,y,66,25),"取消出牌",canCancel,12))CancelDuelStudyOrder();
 }

 void GradeDuelStudy(bool flipped,int rating){
  if(duelLoading||DuelSyncLocked||duelStagedOrder!=null||DuelOrder==null||(int?)DuelOrder["swipe"]>0)return;
  if(!DuelAccessibleRating)DuelSend("flip","swipe",rating);
  else if(flipped)RateDuelWord(rating);
  else DuelSend("flip",swipeRating:rating);
 }

 void CancelDuelStudyOrder(){
  duelStagedOrder=null;
  duelRatingSequence++;
  DuelSend("cancel");
 }

 bool UndoDuelStudyFlip(){
  if(DuelSyncLocked||DuelOrder==null||DuelOrder["rating"]?.Type==JTokenType.Integer)return false;
  if(duelLoading){
   if((string)duelRetry?["action"]!="flip"||duelRetry["swipeRating"]==null)return false;
   duelRetry.Remove("swipeRating");
   return true;
  }
  if(DuelOrder["face"] is not JObject)return false;
  duelStagedOrder=null;
  duelRatingSequence++;
  DuelSend("undoFlip");
  return true;
 }

 void HandleDuelStudyGesture(Event ev,Rect paper,bool flipped,bool ready,bool waiting){
  if(ready&&ev.type==EventType.KeyDown&&DuelRatingShortcut(ev)!=0){ev.Use();return;}
  if(!waiting&&ev.type==EventType.KeyDown&&BackShortcut(ev)){
   CancelDuelStudyOrder();ev.Use();return;
  }
  if(ev.type==EventType.KeyDown&&StudyUndoShortcut(ev)&&UndoDuelStudyFlip()){
   ev.Use();return;
  }
  if(!ready){duelTrackingDrag=false;return;}
  if(ev.type==EventType.MouseDown&&ev.button==0&&paper.Contains(ev.mousePosition)){
   duelTrackingDrag=true;duelDragStart=ev.mousePosition;ev.Use();
  }else if(ev.type==EventType.MouseDrag&&duelTrackingDrag)ev.Use();
  else if(ev.type==EventType.MouseUp&&ev.button==0&&duelTrackingDrag){
   duelTrackingDrag=false;
   string gesture=DuelWordGesture(ev.mousePosition-duelDragStart);
   if(!flipped&&gesture=="tap"&&paper.Contains(ev.mousePosition))DuelSend("flip");
   else if(gesture=="up"||gesture=="down")GradeDuelStudy(flipped,gesture=="up"?3:1);
   ev.Use();
  }else if(ev.type==EventType.KeyUp){
   int rating=DuelRatingShortcut(ev);
   if(rating==0&&!ev.control&&!ev.shift&&!ev.alt)
    rating=ev.keyCode==KeyCode.UpArrow?3:ev.keyCode==KeyCode.DownArrow?1:0;
   if(rating!=0){GradeDuelStudy(flipped,rating);ev.Use();}
  }else if(!flipped&&ev.type==EventType.KeyDown&&ev.keyCode==KeyCode.Space){
   DuelSend("flip");ev.Use();
  }
 }
 void RateDuelWord(int rating){
  if(duelLoading||DuelSyncLocked||duelStagedOrder!=null||DuelOrder?["face"] is not JObject)return;
  duelStagedOrder=(string)DuelOrder["id"];
  duelStagedRating=rating;
  StartCoroutine(CommitDuelRatingAfterSwipe(++duelRatingSequence));
 }

 IEnumerator CommitDuelRatingAfterSwipe(int sequence){
  yield return new WaitForSecondsRealtime(DuelGradeDelay);
  if(sequence==duelRatingSequence)CommitDuelRating();
 }

 void CommitDuelRating(){
  string staged=duelStagedOrder;
  duelStagedOrder=null;
  duelRatingSequence++;
  if(staged!=null&&staged==(string)DuelOrder?["id"])DuelSend("rate","rating",duelStagedRating);
 }

 void HandleDuelAccessibleSwipe(Vector2 movement){
  float x=Mathf.Abs(movement.x),y=Mathf.Abs(movement.y);
  if(x>=30&&x>y*1.25f){
   if(movement.x>0){
    if(DuelSyncLocked)return;
    if((bool?)duelState?["demo"]==true){
     duelSyncMessage="请先在词卡中关联 AnkiWeb 账户。";
     return;
    }
    StartCoroutine(SyncDuel());
   }else if(!DuelSyncLocked){
    if(!UndoDuelStudyFlip())ShowDuelBoardHint("当前没有可撤回的评分。");
   }
  }else if(y>=30&&y>x*1.25f&&!duelLoading&&!DuelSyncLocked&&DuelOrder!=null&&duelError==""){
   GradeDuelStudy(DuelOrder["face"] is JObject,movement.y<0?3:1);
  }
 }

 IEnumerator SyncDuel(string direction=null){
  duelSyncing=true;
  duelSyncMessage="正在准备同步 AnkiWeb…";
  try{
   while(duelLoading)yield return null;
   if(duelStagedOrder!=null){
    CommitDuelRating();
    while(duelLoading)yield return null;
   }else if(duelError==""&&(int?)DuelOrder?["swipe"] is int queued&&(queued==1||queued==3)){
    DuelSend("rate","rating",queued);
    while(duelLoading)yield return null;
   }
   if(duelError!=""&&((string)duelRetry?["action"]=="rate"||duelRetry?["swipeRating"]!=null||duelRetry?["swipe"]!=null)){
    duelSyncMessage="请先重试核对已选评分，再右滑同步。";
    yield break;
   }
   var request=Op("accountSync");
   request["duel"]=true;
   request["compact"]=duelCatalog!=null;
   if((string)DuelMatch?["phase"]=="battle")request["clock"]=Mathf.Max(0,duelClock);
   if(direction!=null){
    request["direction"]=direction;
    request["confirmation"]=duelSyncChoice?["confirmation"];
   }
   duelSyncChoice=null;
   duelFullDirection=null;
   JObject result=null;
   var oldNotice=notice;
   notice="";
   accountFeedback="";
   yield return Fetch("studyAdventure",request,value=>result=value);
   string error=notice;
   notice=oldNotice;
   if(result?["duel"] is JObject refreshed){
    ReadDuelState(refreshed);
    duelError="";
    duelClock=(float?)DuelMatch?["seconds"]??duelClock;
    duelCheckpointAt=duelClock-10;
    ResetDuelBoardInput();
   }
   string state=(string)result?["state"];
   if(state=="full"){
    duelSyncChoice=result;
    duelSyncMessage=null;
   }else if(result==null||state=="error"){
    duelSyncMessage=(result==null?error:(string)result["message"])+" 可继续学习或右滑重试。";
   }else{
    duelSyncMessage="AnkiWeb 同步完成，可以继续对局。";
   }
  }finally{
   duelSyncing=false;
  }
 }

 Rect DuelAccessibleRect(){
  var pad=AccessibleStudyRect();
  bool CoversCard(Rect rect)=>rect.Overlaps(DuelLaneCardBounds(DuelBoardCapacity,false))||
   rect.Overlaps(DuelLaneCardBounds(DuelBoardCapacity,true))||
   rect.Overlaps(DuelLeaderHit(DuelEnemyLeader))||rect.Overlaps(DuelLeaderHit(DuelOurLeader))||
   rect.Overlaps(DuelHandTray)||rect.Overlaps(DuelMarketTray)||
   rect.Overlaps(DuelOurEvolutionChip(false))||rect.Overlaps(DuelOurEvolutionChip(true))||
   (DuelBonusVisible&&rect.Overlaps(DuelBonusControl))||
   (DuelReviewActive&&(rect.Overlaps(DuelReviewSpotlight())||rect.Overlaps(DuelStudyRect(StudyLayout))));
  if(!CoversCard(pad))return pad;
  // Keep the saved position for other modes and leave every active card reachable here.
  var compact=new Rect(pad.center.x-28,pad.center.y-20,56,40);
  return CoversCard(compact)?new Rect(24,99,83,30):compact;
 }

 void DrawDuelAccessibility(){
  var pad=DuelAccessibleRect();
  bool enabled=AccessibleStudyEnabled;
  if(pad.width<100){
   Color edge=enabled?DuelTeal:DuelMuted;
   GUI.DrawTexture(pad,Texture2D.whiteTexture,ScaleMode.StretchToFill,true,0,edge,1.2f,8);
   var body=new Rect(pad.x+1.5f,pad.y+1.5f,pad.width-3,pad.height-3);
   DuelRounded(body,new Color(.02f,.061f,.080f,.72f),7);
   DuelLabel(pad,enabled?"手势":"手势关",14,enabled?DuelTeal:DuelText,TextAnchor.MiddleCenter);
  }else{
   DuelFrame(pad,enabled?DuelTeal:DuelEdge,DuelGlass);
   DuelLabel(new Rect(pad.x+4,pad.y+4,pad.width-8,24),enabled?"无障碍学习 · 开":"无障碍学习 · 关",
    15,DuelText,TextAnchor.MiddleCenter);
   DuelLabel(new Rect(pad.x+4,pad.y+27,pad.width-8,39),enabled?"上 良好　下 忘记\n左 撤回　右 同步":"轻点开启 · 长按移动",
    13,DuelMuted,TextAnchor.MiddleCenter);
  }
  string message=duelSyncing&&!string.IsNullOrEmpty(accountFeedback)?accountFeedback:duelSyncMessage;
  if(!string.IsNullOrEmpty(message)){
   var banner=new Rect(746,93,427,60);
   DuelFrame(banner,DuelTeal,DuelGlass);
   DrawDuelPackParagraph(new Rect(banner.x+10,banner.y+4,banner.width-20,banner.height-8),message,15,DuelText);
  }
 }

 void DrawDuelSyncChoice(){
  Fill(DuelTable,new Color(.012f,.026f,.045f,.80f));
  DuelFrame(new Rect(203,198,794,389),DuelGold,DuelGlass);
  DuelLabel(new Rect(237,224,725,50),"AnkiWeb 需要全量同步",25,DuelText,TextAnchor.MiddleCenter);
  DrawDuelPackParagraph(new Rect(253,294,694,104),(string)duelSyncChoice["message"],19,DuelText);
  var directions=DuelRows(duelSyncChoice["directions"]).Values<string>().ToArray();
  if(duelFullDirection==null){
   if(directions.Contains("upload")&&HudButton(new Rect(248,409,334,50),"选择以上传为准"))duelFullDirection="upload";
   if(directions.Contains("download")&&HudButton(new Rect(618,409,334,50),"选择以下载为准"))duelFullDirection="download";
  }else if(HudButton(new Rect(350,409,500,50),duelFullDirection=="upload"?"确认替换 AnkiWeb 资料库":"确认替换手机本地资料库")){
   StartCoroutine(SyncDuel(duelFullDirection));
   return;
  }
  if(HudButton(new Rect(430,505,340,48),"继续对局")){
   duelSyncChoice=null;
   duelFullDirection=null;
   duelSyncMessage=null;
  }
 }
}
