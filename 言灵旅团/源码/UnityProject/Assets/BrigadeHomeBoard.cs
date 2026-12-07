using System;
using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 static readonly string[] homeUnits={"105811","105911","106011","100111","100211","100311","101011"};
 readonly Texture2D[] homeMotion=new Texture2D[7];
 readonly JObject[] homeClips=new JObject[7];
 readonly Vector2[] homeEyeAnchors={
  new Vector2(.66f,.27f),new Vector2(.44f,.35f),new Vector2(.50f,.19f),
  new Vector2(.42f,.17f),new Vector2(.46f,.19f),new Vector2(.55f,.21f),new Vector2(.47f,.26f)};
 int[] homeDraft;
 int boardPick=-1,boardChoice=-1,boardMove=-1;
 float homeTalkUntil;
 int activeHomeSlot=-1;
 float homeMessageUntil;
 void GreetHome(){homeTalkUntil=Now+2.5f;homeMessageUntil=Now+8f;}
 void DrawHomeGreeting(){
  if(Now>homeMessageUntil)return;
  var r=new Rect(938,358,313,137);Sheet(r,new Color(1,1,1,.94f));
  Fill(new Rect(945,366,299,28),new Color(.89f,.39f,.61f));
  Type(new Rect(954,366,280,28),heroNames[homeHero],18,Color.white,TextAnchor.MiddleLeft);
  string[] lines={"吃饱了才有精神！\n一起开始今天的冒险吧。","主人，准备好了吗？\n今天也让我陪您一起学习吧。","别光盯着我看啦。\n今天的词卡也要认真复习哦！","今天也要精神满满！\n一起挑战新的关卡吧！","一点一点来就好。\n今天也一起加油吧。","准备好了就出发。\n练习会让我们变得更强。","欢迎回来。\n先休息一下，再一起学习吧。"};
  bool waiting=HasExpedition()&&(session.hand?.Length??0)==0&&!string.IsNullOrEmpty(session.draw_issue)&&session.pending_action==null;
  string context=waiting?"第 "+session.frame.turn+" 回合还在等到期卡。准备好后从原行动接着学。":
   HasExpedition()?"手记记到第 "+session.frame.turn+" 回合。准备好了，我们接着来。":
   quickReviewNotes==0&&homeRatedToday>0?"今天已经评分 "+homeRatedToday+" 次，当前到期卡都复习过了。":
   quickReviewNotes==0?"现在没有到期卡。可以先看看复习安排。":
   quickReviewNotes>0?"当前还有 "+quickReviewNotes+" 条可用笔记。要一起复习第一组吗？":lines[homeHero];
  Type(new Rect(954,400,280,80),context,19,navy,TextAnchor.UpperLeft);
 }
 int[] SavedHomeSlots(){
  var a=residenceState?["home_slots"] as JArray;
  if(a==null)return new[]{homeHero,-1,-1,-1,-1};
  return a.Select(x=>x.Type==JTokenType.Null?-1:IdentityIndex((string)x)).ToArray();
 }
 void BeginHomeBoard(){homeDraft=SavedHomeSlots();boardPick=boardChoice=boardMove=-1;}
 void CycleHomeBoard(int delta){
  var slots=SavedHomeSlots();
  if(activeHomeSlot<0||activeHomeSlot>=slots.Length||slots[activeHomeSlot]!=homeHero)activeHomeSlot=Array.IndexOf(slots,homeHero);
  int start=activeHomeSlot<0?0:activeHomeSlot;
  for(int step=1;step<=slots.Length;step++){
   int target=(start+delta*step+slots.Length*2)%slots.Length;
   if(slots[target]<0||slots[target]>=7)continue;
   activeHomeSlot=target;previousHero=homeHero;homeHero=slots[target];heroChanged=Now;GreetHome();break;
  }
 }
 void DrawHomeMotion(int hero,Rect r,bool animate,bool alignEyes=false){
  var authored=ManagedMemberArt(hero,"portrait");
  if(authored){UiTexture(r,authored,ScaleMode.ScaleToFit);return;}
  if(hero<0||hero>=7)return;
  if(!homeMotion[hero]){homeMotion[hero]=ContentTexture("HomeMotion/"+homeUnits[hero]);var json=Resources.Load<TextAsset>("HomeMotion/"+homeUnits[hero]);if(json)homeClips[hero]=JObject.Parse(json.text);}
  var t=homeMotion[hero];if(!t)return;
  var seq=homeClips[hero]?[animate&&Now<homeTalkUntil?"talk":"idle"] as JArray;
  int frame=animate&&seq!=null?(int)seq[Mathf.FloorToInt(Now*30)%seq.Count]:0;
  float aspect=(t.width/4f)/t.height;
  float height=r.height,width=height*aspect;
  var placement=new Rect(r.center.x-width/2,r.y,width,height);
  if(alignEyes){
   var eye=homeEyeAnchors[hero];
   float eyeX=r.center.x,eyeY=r.y+123;
   width=Mathf.Min(width,Mathf.Min(409/eye.x,405/(1-eye.x)));
   height=width/aspect;
   placement=new Rect(eyeX-eye.x*width,eyeY-eye.y*height,width,height);
  }
  UiTextureUV(placement,t,new Rect(frame*.25f,0,.25f,1));
 }
 IEnumerator SaveHomeBoard(){
  busy=true;notice="";
  var a=new JArray(homeDraft.Select(x=>x<0?null:Skins[x].member));
  yield return Fetch("homeBoard",new JObject{["slots"]=a},j=>{
   residenceState["home_slots"]=j["home_slots"];residenceState["home_member"]=j["member"];
   previousHero=homeHero;homeHero=IdentityIndex((string)j["member"]);heroChanged=Now;activeHomeSlot=Array.FindIndex(homeDraft,x=>x>=0);GreetHome();homePanelKind=HomePanel.None;
  });busy=false;
 }
 void DrawHomeBoard(){
  var e=Event.current;
  if(e.type==EventType.KeyDown&&e.keyCode!=KeyCode.Escape&&BackShortcut(e)&&!busy){
   if(boardPick>=0)boardPick=-1;else homePanelKind=HomePanel.None;
   e.Use();return;
  }
  bool picker=boardPick>=0;
  DrawAuthoredTemplate(picker?"home.board-picker":"home.board",HomeBoardTemplateData(picker));
 }

}
