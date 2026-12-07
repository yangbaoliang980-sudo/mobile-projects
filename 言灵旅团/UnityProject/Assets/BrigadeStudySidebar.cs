using System;
using System.Collections;
using System.IO;
using System.Linq;
using UnityEngine;

public partial class Brigade {
 GUIStyle sidebarText,bottomStudyShell;
 string studyFeedback="";
 bool studyCardExpanded;
 string IsolatedFastKeysPath=>Path.Combine(StudyAcceptanceDirectory,"acceptance-fast-keys");
 bool? isolatedFastKeys;
 bool FastStudyKeys{
  get{
   if(StudyAcceptanceDirectory==null)return PlayerPrefs.GetInt("FastStudyKeys",0)==1;
   if(!isolatedFastKeys.HasValue)
    isolatedFastKeys=File.Exists(IsolatedFastKeysPath)&&File.ReadAllText(IsolatedFastKeysPath)=="1";
   return isolatedFastKeys.Value;
  }
 }
 void ToggleFastStudyKeys(){
  bool next=!FastStudyKeys;
  if(StudyAcceptanceDirectory!=null){
   File.WriteAllText(IsolatedFastKeysPath,next?"1":"0");isolatedFastKeys=next;return;
  }
  PlayerPrefs.SetInt("FastStudyKeys",next?1:0);PlayerPrefs.Save();
 }
 bool StudyCanInput=>!busy&&!studyCardExpanded&&fxBefore==null&&!shattering&&dragging==null
  &&session?.frame?.outcome=="ONGOING"&&session.pending==null&&session.pending_end==null&&session.pending_action==null;

 Card VisibleStudyCard(){
  var hand=session?.hand;
  if(hand==null)return null;
  return selected==null?hand.FirstOrDefault():hand.FirstOrDefault(card=>card.token==selected.token);
 }

 void FlipVisibleStudyCard(){
  var card=VisibleStudyCard();
  if(StudyCanInput&&card!=null&&string.IsNullOrEmpty(answer))StartCoroutine(FlipStudyCard(card,0));
 }

 void RateVisibleStudyCard(int rating){
  var card=VisibleStudyCard();
  if(!StudyCanInput||card==null)return;
  if(!string.IsNullOrEmpty(answer)&&selected?.token==card.token){
   if(selected.swipe==0||selected.swipe==rating)Act("rate",null,rating);
   return;
  }
  StartCoroutine(FlipStudyCard(card,FastStudyKeys?rating:0));
 }

 IEnumerator FlipStudyCard(Card card,int rating){
  if(selected==null){
   picked=card;
   yield return Perform("front",null,0);
  }
  if(notice!=""||selected?.token!=card.token)yield break;
  if(selected.flipped){yield return Perform("resumeCard",null,0);yield break;}
  yield return Perform("back",null,rating);
 }

 string RatingKeys(int start){
  EnsureShortcuts();
  return shortcuts.Skip(start).Take(4).Where(key=>key.key!=KeyCode.None).Select(ShortcutLabel).FirstOrDefault()??"";
 }
 bool StudyRatingButton(Rect rect,string caption,int keyOffset,out string hoveredKeys){
  string keys=RatingKeys(keyOffset);
  hoveredKeys="";
  if(keys=="")return HudButton(rect,caption);
  string full=caption+" · "+keys;
  int size=rect.width<155?14:17;
  bool fits=full.Length*size*.61f<=rect.width-12;
  if(!fits&&rect.Contains(Event.current.mousePosition))hoveredKeys=full;
  return HudButton(rect,fits?full:caption,true,size);
 }

 void DrawBattleStudySidebar(Frame frame){
  // Scripted decision points retain the authored continue/UB controls.
  if(Application.platform==RuntimePlatform.Android&&!session.sentry_wait&&!BossDecisionPoint){
   DrawMobileStudySidebar(frame);return;
  }
  DrawTemplateStudy(frame,false);
 }

 void DrawStudyFace(Rect content,string plain,string rich,int fontSize){
  plain=plain??"";
  if(plain.Length<24&&plain.IndexOf('\n')<0)Type(content,plain,fontSize+6,navy,TextAnchor.MiddleCenter,true);
  else DrawSidebarContent(content,rich??plain,rich!=null,fontSize);
 }

 void DrawSidebarContent(Rect bounds,string text,bool rich,int font=0){
  if(sidebarText==null)sidebarText=new GUIStyle(label){wordWrap=true,alignment=TextAnchor.UpperLeft,clipping=TextClipping.Clip};
  sidebarText.font=UiFontFor(text);sidebarText.fontSize=font>0?font:StudyLayout.font;sidebarText.richText=rich;sidebarText.normal.textColor=navy;
  while(sidebarText.fontSize>16&&sidebarText.CalcHeight(new GUIContent(text),bounds.width)>bounds.height)sidebarText.fontSize--;
  GUI.Label(bounds,text,sidebarText);
 }

 void DrawExpandedStudyCard(){
  DrawTemplateStudy(fxAfter??session.frame,true);
 }
}
