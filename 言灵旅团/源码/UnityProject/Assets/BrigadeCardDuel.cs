using System;
using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 static readonly string[] DuelKinds={"名词","动词","形容词","短句","语法"};
 static readonly Color DuelInk=new Color(.043f,.082f,.14f);
 static readonly Color DuelPanel=new Color(.084f,.147f,.231f);
 static readonly Color DuelText=new Color(.89f,.94f,.98f);
 static readonly Color DuelMuted=new Color(.65f,.75f,.84f);
 static readonly Color DuelGold=new Color(.99f,.75f,.34f);
 static readonly Color[] DuelPips={
  new Color(.22f,.62f,.67f),new Color(.83f,.37f,.31f),new Color(.36f,.65f,.44f),
  new Color(.50f,.45f,.79f),new Color(.89f,.70f,.32f)
 };
 bool cardDuelOpen,duelLoading,duelEditing,duelConfirmLeave;
 JObject duelState,duelRetry,duelCatalog;
 int? duelTodayRatings,duelAvailableCards;
 JArray duelDraft,duelPacks,duelPresetDeck;
 int duelPage,duelPick=-1,duelReadingPage;
 string duelAttacker,duelError="",duelReadId,duelPendingAction;
 string duelLibraryQuery="",duelLibraryCard;
 int duelLibraryTheme,duelLibraryKind;
 bool duelLibraryInDeck;
 Vector2 duelDragStart;
 bool duelTrackingDrag;
 JObject DuelMatch=>duelState?["match"] as JObject;
 JObject DuelPlayer=>DuelMatch?["sides"]?["player"] as JObject;
 JObject DuelOpponent=>DuelMatch?["sides"]?["ai"] as JObject;
 JObject DuelOrder=>duelState?["purchase"] as JObject;
 JObject DuelCard(string id)=>duelCatalog?[id] as JObject;
 JArray DuelRows(JToken j)=>j as JArray??new JArray();
 string DuelId(JToken j)=>j?.Type==JTokenType.String?(string)j:"";

 void OpenCardDuel(){
  cardDuelOpen=true;duelEditing=duelConfirmLeave=false;
  duelSyncChoice=null;duelFullDirection=duelSyncMessage=null;
  CancelAccessiblePointer();
  duelReadId=null;duelTrackingDrag=false;
  duelTodayRatings=duelAvailableCards=null;
  duelPackName=null;duelChooseOpponent=false;duelOpponentPack=null;duelLibraryCard=null;duelMarketPage=0;duelMarketCard=null;
  ResetDuelMarketInput();
  ResetDuelReviewPresentation();
  duelGuideOpen=false;
  CloseDuelZones();
  ResetDuelBoardInput();
  duelOpeningSelection.Clear();duelShowLog=duelMenuOpen=false;duelBoardInspect=null;duelLastImpact=null;
  duelTurnBannerUntil=0;
  DuelSend("open");
 }

 void DuelSend(string action,string field=null,JToken value=null,int swipeRating=0){
  var req=Op("cardDuel");req["action"]=action;
  if(field!=null)req[field]=value;
  if(swipeRating!=0)req["swipeRating"]=swipeRating;
  if(action=="prepare"&&duelOpponentPack!=null)req["opponent"]=duelOpponentPack;
  if(DuelOrder!=null)req["request"]=DuelOrder["id"];
  if(DuelMatch!=null)req["revision"]=DuelMatch["revision"];
  WriteDuelClock(req);
  StartCoroutine(DuelRequest(req));
 }

 IEnumerator DuelRequest(JObject request){
  if(duelLoading)yield break;
  duelLoading=true;duelRetry=request;duelError="";
  duelPendingAction=(string)request["action"];
  request["compact"]=duelCatalog!=null;
  var oldDuel=DuelMatch;
  var oldNotice=notice;
  notice="";
  yield return Fetch("studyAdventure",request,ReadDuelState);
  duelError=notice;
  notice=oldNotice;duelLoading=false;
  duelPendingAction=null;
  if(duelError!="")yield break;
  duelConfirmLeave=false;
  bool turnExpired=(bool?)duelState?["turnExpired"]==true;
  string action=turnExpired?"end":(string)request["action"];
  if(turnExpired)ShowDuelBoardHint("回合时间已到。");
  if((string)DuelMatch?["phase"]=="battle"){
   duelClock=(float?)DuelMatch["seconds"]??60;
   duelCheckpointAt=duelClock-10;
  }
  if(action=="prepare"){duelOpeningSelection.Clear();duelMarketPage=0;duelOpponentPack=null;}
  if(action=="play"&&(bool?)duelState?["studyUnavailable"]==true)
   ShowDuelBoardHint("没有到期词卡了。手牌已保留。");
  if(action=="open"||action=="prepare"||action=="opening"||action=="end"||action=="leave"||
     action=="attack"||action=="opponentStep"||action=="rate"||action=="buy"||action=="bonus"||
     action=="evolve"||action=="super"||action=="forfeit"||action=="cancelBonus"){
   ObserveDuelChange(action,oldDuel);
   ResetDuelBoardInput();
  }
  if(action=="play")ResetDuelBoardInput();
  if(action=="flip"||action=="undoFlip"){duelReadingPage=0;duelAutoScoreAt=-1;}
  if(action=="buy"||action=="leave"||action=="end"){
   duelMarketCard=null;
  }
  if(duelState?["studyCommit"] is JObject studyCommit){
   int rating=(int?)studyCommit["rating"]??0;
   if(rating==1||rating==3){
    PlaySwipeFeedback(rating);
    string source=(bool?)studyCommit["demo"]==true?"旅团示例牌组":"当前 Anki 资料库";
    ShowDuelBoardHint((rating==3?"良好":"忘记")+"已记入 "+source+"。");
   }
  }
  if(action=="flip"){
   PlayStudyCue(turnCardClip,.36f);
   if((int?)request["swipeRating"] is int rating&&DuelOrder?["face"] is JObject){
    if(duelSyncing)DuelSend("rate","rating",rating);
    else RateDuelWord(rating);
   }
  }
  if(action=="saveDeck")duelEditing=false;
 }

 void ReadDuelState(JObject state){
  duelState=state;
  if(state["study"] is JObject study){
   duelTodayRatings=(int?)study["todayRatings"];
   duelAvailableCards=(int?)study["availableCards"];
  }
  if(state["catalog"] is JObject catalog)duelCatalog=catalog;
  if(state["packs"] is JArray packs)duelPacks=packs;
  if(state["presetDeck"] is JArray preset)duelPresetDeck=preset;
 }

 void DuelCopyDeck(JObject pack=null){
  duelDraft=pack==null?(JArray)DuelRows(duelState["deck"]).DeepClone():
   new JArray(DuelRows(pack["cards"]).SelectMany(row=>Enumerable.Repeat((string)row[0],(int)row[1])));
  if(duelDraft.Count==0)duelDraft=(JArray)DuelRows(duelPresetDeck).DeepClone();
  duelPage=0;duelEditing=true;duelLibraryCard=null;
  duelLibraryQuery="";duelLibraryTheme=duelLibraryKind=0;duelLibraryInDeck=pack!=null;
 }

 void DuelLabel(Rect r,string t,int size,Color color,TextAnchor align=TextAnchor.MiddleLeft){
  Type(r,t,size,color,align);
 }
 bool DuelButton(Rect rect,string title,bool enabled=true,int size=18){
  return HudButton(rect,title,!duelLoading&&!DuelSyncLocked&&enabled,size);
 }

 void DrawCardDuel(){
  string phase=(string)DuelMatch?["phase"];
  if(!duelEditing&&phase!=null){
   bool pad=Application.platform==RuntimePlatform.Android&&!duelConfirmLeave&&!duelMenuOpen&&!duelShowLog&&
    duelSyncChoice==null&&duelMarketCard==null&&duelBoardInspect==null&&!DuelZoneOpen&&!duelGuideOpen&&phase!="opening"&&phase!="result";
   if(pad)ReadAccessibleGesture(HandleDuelAccessibleSwipe,617413,DuelAccessibleRect());
   else CancelAccessiblePointer();
   DrawDuelBattle();
   if(DuelOrder!=null)DrawDuelWord();
   else if(duelPendingAction=="play")DrawDuelLoadingWord();
   else if(duelMarketCard!=null)DrawDuelMarketCard();
   else if(duelBoardInspect!=null)DrawDuelBoardDetails();
   else if(DuelZoneOpen)DrawDuelZones();
   else DrawDuelError(new Rect(23,745,1154,42));
   if(duelConfirmLeave)DrawDuelExit();
   if(pad&&duelSyncChoice==null)DrawDuelAccessibility();
   if(duelSyncChoice!=null)DrawDuelSyncChoice();
   return;
  }
  var full=new Rect(0,0,1200,800);
  Fill(full,DuelInk);
  var stage=ContentTexture("CardDuel/observatory");
  if(stage){
   GUI.DrawTexture(full,stage,ScaleMode.ScaleAndCrop);
   Fill(full,new Color(.026f,.06f,.094f,.84f));
  }
  Fill(new Rect(16,105,1168,2),DuelPips[0]);
  DuelLabel(new Rect(29,16,390,58),"卡牌对决",34,DuelText);
  DuelLabel(new Rect(30,66,735,29),DuelStateCaption(),16,DuelMuted);
  bool locked=DuelOrder!=null||duelConfirmLeave||duelGuideOpen;
  bool restore=GUI.enabled;
  GUI.enabled=restore&&!locked;
  if(DuelButton(new Rect(893,30,128,56),"对战规则",true,16))duelGuideOpen=true;
  if(DuelButton(new Rect(1037,30,145,56),duelEditing?"关闭构筑":duelPackName!=null?"返回套牌":"返回旅团"))
   GoBackFromDuelLobby();
  if(duelState!=null){
   if(duelEditing)DrawDuelCollection();
   else if(DuelMatch==null)DrawDuelLobby();
  }
  if(!locked){
   DrawDuelError(new Rect(25,746,1150,44));
   if(Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)&&!duelLoading){
    if(duelEditing&&GUI.GetNameOfFocusedControl()=="duel-library-search")GUI.FocusControl(null);
    else GoBackFromDuelLobby();
    Event.current.Use();
   }
  }
  GUI.enabled=restore;
  if(duelGuideOpen)DrawDuelGuide();
  if(DuelOrder!=null)DrawDuelWord();
  if(duelConfirmLeave)DrawDuelExit();
 }

 void GoBackFromDuelLobby(){
  if(duelGuideOpen)duelGuideOpen=false;
  else if(duelLibraryCard!=null)duelLibraryCard=null;
  else if(duelChooseOpponent)duelChooseOpponent=false;
  else if(duelEditing)duelEditing=false;
  else if(duelPackName!=null)duelPackName=null;
  else ReturnFromCardDuel();
 }

 void ReturnFromCardDuel(bool saveClock=false){
  if(saveClock)DuelSend("clock");
  duelMenuOpen=cardDuelOpen=false;
  StartCoroutine(RefreshStudyAfterDuel());
 }

 IEnumerator RefreshStudyAfterDuel(){
  busy=true;
  try{
   while(duelLoading)yield return null;
   yield return ReadQuickReview();
  }finally{busy=false;}
 }

 string DuelTodayStudyCaption()=>duelTodayRatings is int count?"今日对决评分 "+count+" 次":"今日对决评分 —";
 string DuelAvailableStudyCaption()=>duelAvailableCards is int count?"当前可抽 "+count+" 张":"可抽数量待核对";

 string DuelStateCaption(){
  if(duelState==null)return duelLoading?"正在读取对局…":"连接对局";
  string source=(bool?)duelState["demo"]==true?"学习来源 · 旅团示例":"学习来源 · 当前 Anki 牌组";
  if(DuelMatch==null||duelEditing)return source+"   ·   胜 "+duelState["wins"]+"   ·   负 "+duelState["losses"];
  return source+"   ·   对手 "+DuelMatch["opponent"]+"   ·   "+((string)DuelMatch["phase"]=="opening"?"选择起手":"第 "+DuelMatch["turn"]+" 回合");
 }

 void DrawDuelError(Rect r){
  if(duelError=="")return;
  Fill(r,new Color(.37f,.12f,.16f));
  DuelLabel(new Rect(r.x+12,r.y,r.width-145,r.height),duelError,15,DuelText);
  if(DuelButton(new Rect(r.xMax-126,r.y+4,119,r.height-8),"重试",duelRetry!=null,15))
   StartCoroutine(DuelRequest((JObject)duelRetry.DeepClone()));
 }

 void DrawDuelCollection(){
  var available=DuelRows(duelState["collection"]).Values<string>().Select(DuelCard).Where(c=>c!=null).ToArray();
  var themes=new[]{"全部系列","基础卡"}.Concat(available.Select(c=>(string)c["theme"])
   .Where(theme=>!string.IsNullOrEmpty(theme)).Distinct()).ToArray();
  bool enabled=GUI.enabled;
  GUI.enabled=enabled&&duelLibraryCard==null;
  DuelLabel(new Rect(27,111,720,44),"收藏与构筑  ·  "+duelDraft.Count+" / 40",26,DuelText);
  DuelLabel(new Rect(770,115,399,31),"点牌面查看完整技能",15,DuelMuted,TextAnchor.MiddleRight);
  var edit=new Rect(134,160,393,38);
  DuelLabel(new Rect(28,160,104,37),"名称 / 技能",15,DuelMuted);
  GUI.SetNextControlName("duel-library-search");
  var searchStyle=new GUIStyle(GUI.skin.textField){font=UiFontFor(duelLibraryQuery),fontSize=16,
   alignment=TextAnchor.MiddleLeft,padding=new RectOffset(9,9,0,0)};
  string query=GUI.TextField(edit,duelLibraryQuery,36,searchStyle);
  if(query!=duelLibraryQuery){duelLibraryQuery=query;duelPage=0;}
  if(DuelButton(new Rect(538,160,169,38),themes[duelLibraryTheme]+"  ▾",true,15)){
   duelLibraryTheme=(duelLibraryTheme+1)%themes.Length;duelPage=0;
  }
  string[] kinds={"全部类型","随从","法术","护符"};
  if(DuelButton(new Rect(717,160,145,38),kinds[duelLibraryKind]+"  ▾",true,15)){
   duelLibraryKind=(duelLibraryKind+1)%kinds.Length;duelPage=0;
  }
  if(DuelButton(new Rect(873,160,158,38),duelLibraryInDeck?"已编入  ✓":"只看已编入",true,15)){
   duelLibraryInDeck=!duelLibraryInDeck;duelPage=0;
  }
  var list=available.Where(card=>{
   string theme=(string)card["theme"]??"基础卡";
   string type=DuelCardTypeName(card);
   string haystack=(string)card["name"]+" "+(string)card["description"]+" "+(string)card["category"];
   return (duelLibraryTheme==0||themes[duelLibraryTheme]==theme)&&
    (duelLibraryKind==0||kinds[duelLibraryKind]==type)&&
    (!duelLibraryInDeck||duelDraft.Values<string>().Contains((string)card["id"]))&&
    haystack.IndexOf(duelLibraryQuery.Trim(),StringComparison.OrdinalIgnoreCase)>=0;
  }).OrderBy(card=>(int)card["price"]).ToArray();
  DuelLabel(new Rect(1036,160,134,38),list.Length+" / "+available.Length+" 张",15,DuelGold,TextAnchor.MiddleRight);
  if(list.Length==0)DuelLabel(new Rect(28,223,1145,60),"当前条件下没有匹配的卡牌。",19,DuelMuted);
  duelPage=Mathf.Min(duelPage,Mathf.Max(0,(list.Length-1)/9));
  for(int i=0;i<9&&duelPage*9+i<list.Length;i++){
   var card=list[duelPage*9+i];string id=(string)card["id"];
   float x=26+i%3*387,y=212+i/3*153;
   var rect=new Rect(x,y,366,99);
   Fill(rect,DuelPanel);
   DrawDuelArtwork(new Rect(x+5,y+5,91,89),card);
   DuelLabel(new Rect(x+107,y+7,249,32),card["price"]+" PP   "+card["name"],19,DuelText);
   DuelLabel(new Rect(x+107,y+42,249,22),
    (string)card["kind"]=="unit"?card["attack"]+" 攻 / "+card["hp"]+" 命":DuelCardTypeName(card),14,DuelMuted);
   DrawDuelPackParagraph(new Rect(x+107,y+65,249,31),(string)card["description"],12,DuelMuted);
   if(GUI.Button(rect,GUIContent.none,GUIStyle.none))duelLibraryCard=id;
   int copies=duelDraft.Values<string>().Count(key=>key==id);
   if(DuelButton(new Rect(x,y+103,81,37),"减 1",copies>0)){
    var old=duelDraft.First(token=>(string)token==id);old.Remove();
   }
   DuelLabel(new Rect(x+86,y+103,174,37),"编入 "+copies+" / 3",17,DuelText,TextAnchor.MiddleCenter);
   if(DuelButton(new Rect(x+279,y+103,87,37),"加 1",copies<3&&duelDraft.Count<40))duelDraft.Add(id);
  }
  if(DuelButton(new Rect(26,695,123,45),"上一页",duelPage>0))duelPage--;
  if(DuelButton(new Rect(164,695,123,45),"下一页",(duelPage+1)*9<list.Length))duelPage++;
  DuelLabel(new Rect(300,695,169,45),(duelPage+1)+" / "+Mathf.Max(1,(list.Length+8)/9)+" 页",16,DuelMuted);
  if(DuelButton(new Rect(899,681,271,58),"保存 40 张牌组",duelDraft.Count==40))DuelSend("saveDeck","cards",duelDraft.DeepClone());
  GUI.enabled=enabled;
  if(duelLibraryCard!=null)DrawDuelLibraryCard(DuelCard(duelLibraryCard));
 }

 void DrawDuelLibraryCard(JObject card){
  Fill(DuelTable,new Color(.012f,.026f,.045f,.87f));
  DuelFrame(new Rect(154,159,892,465),DuelGold,DuelGlass);
  DrawDuelArtwork(new Rect(171,177,299,425),card,true);
  DuelLabel(new Rect(492,184,525,63),(string)card["name"],36,DuelText);
  string type=(string)card["kind"]=="unit"?card["attack"]+" 攻 / "+card["hp"]+" 命":DuelCardTypeName(card);
  DuelLabel(new Rect(494,249,525,35),card["price"]+" PP  ·  "+type+"  ·  "+
   ((string)card["theme"]??"基础卡"),17,DuelGold);
  DrawDuelPackParagraph(new Rect(494,303,507,226),(string)card["description"],21,DuelText);
  if(DuelButton(new Rect(738,546,277,51),"返回构筑"))duelLibraryCard=null;
 }

 void DuelCommit(string command,JToken target){
  var body=Op("cardDuel");body["action"]=command;body["revision"]=DuelMatch["revision"];body["target"]=target;
  if(command=="play"){
   body["index"]=duelPick;
   BeginDuelReviewPresentation(duelPick);
  }
  else body["unit"]=duelAttacker;
  WriteDuelClock(body);
  StartCoroutine(DuelRequest(body));
 }

 bool IsDuelTarget(string key){
  if(duelEvolution!=null)return DuelEvolutionOptions(duelEvolution).Values<string>().Contains(key);
  if(duelPick!=-1)return DuelRows(duelState["legalPlay"]).Skip(duelPick).Take(1).SelectMany(DuelRows).Values<string>().Contains(key);
  if(duelAttacker==null)return false;
  var legal=DuelRows(duelState["legalAttack"]).FirstOrDefault(x=>(string)x["id"]==duelAttacker);
  return DuelRows(legal?["targets"]).Values<string>().Contains(key);
 }

 void DrawDuelExit(){
  Fill(new Rect(0,0,1200,800),new Color(0,0,0,.72f));
  Fill(new Rect(299,261,602,277),DuelPanel);
  DuelLabel(new Rect(328,283,548,66),"结束本场对决？",27,DuelText,TextAnchor.MiddleCenter);
  DuelLabel(new Rect(328,347,548,55),(string)DuelMatch?["phase"]=="opening"?
   "返回牌组选择。":"当前对局计为弃权，已完成的复习会保留。",17,DuelMuted,TextAnchor.MiddleCenter);
  if(DuelButton(new Rect(330,440,245,58),"继续对局"))duelConfirmLeave=false;
  if(DuelButton(new Rect(619,440,245,58),"确认结束"))
   DuelSend((string)DuelMatch?["phase"]=="opening"?"leave":"forfeit");
 }
}
