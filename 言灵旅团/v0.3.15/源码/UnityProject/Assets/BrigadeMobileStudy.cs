using System;
using System.Linq;
using UnityEngine;
public partial class Brigade {
 bool mobileStudyExpanded,mobileBackHeld,mobileBackMeasured;
 Vector2 mobileStudyScroll,mobileStudyDown,mobileScrollDown;
 string mobileStudyFace;
 string mobilePreferredCard;
 bool mobileStudyDragging,mobileStudyGesture;
 int mobileStudyPointerControl;
 bool mobileTouchQA;
 void TouchEvidence(string action){
  if(!mobileTouchQA)return;
  var row=new Newtonsoft.Json.Linq.JObject{["action"]=action,["scroll_y"]=mobileStudyScroll.y,["font"]=MobileStudyFont,["expanded"]=mobileStudyExpanded,["held"]=mobileBackHeld,["rows"]=StudyLayout.rows,["columns"]=StudyLayout.columns};
  System.IO.File.AppendAllText(AcceptancePath("touch.jsonl"),row.ToString(Newtonsoft.Json.Formatting.None)+"\n");
 }
 float MobileStudyFont => Mathf.Clamp(PlayerPrefs.GetFloat("MobileStudyFont",24),16,38);
 bool MobileReadingPaused => Application.platform==RuntimePlatform.Android&&mobileBackHeld&&!string.IsNullOrEmpty(answer);
 void ResetMobileBackReading(){mobileBackHeld=false;mobileBackMeasured=false;}
 void MobileFont(float delta){PlayerPrefs.SetFloat("MobileStudyFont",Mathf.Clamp(MobileStudyFont+delta,16,38));PlayerPrefs.Save();TouchEvidence("font");}
 void MobileRate(Card card,int rating){
  if(busy||LearningPaused||card==null||fxBefore!=null)return;
  mobileStudyGesture=false;GUIUtility.hotControl=0;
  TouchEvidence("rating-"+rating);
  if(selected==null)StartCoroutine(CommitDrag(card,rating));else Act(selected.flipped&&selected.swipe==0?"rate":"back",null,rating);
 }
 // Long content scrolls; the footer accepts rating swipes without confusing reading with grading.
 void MobileStudyPointer(Rect body,Rect swipe,Card card,bool back,bool overflow){
  var e=Event.current;
  int control=GUIUtility.GetControlID("MobileStudyPointer".GetHashCode(),FocusType.Passive);
  if(e.type==EventType.MouseDown&&e.button==0&&(body.Contains(e.mousePosition)||swipe.Contains(e.mousePosition))){
   if(busy&&!back)return;
   mobileStudyGesture=swipe.Contains(e.mousePosition)||!overflow;
   mobileStudyDown=e.mousePosition;mobileScrollDown=mobileStudyScroll;mobileStudyDragging=false;
   GUIUtility.hotControl=control;mobileStudyPointerControl=control;e.Use();
  }else if(mobileStudyPointerControl!=0&&GUIUtility.hotControl==mobileStudyPointerControl){
   if(e.type==EventType.MouseDrag){
    Vector2 delta=e.mousePosition-mobileStudyDown;mobileStudyDragging|=delta.sqrMagnitude>100;
    if(!mobileStudyGesture){mobileStudyScroll.y=Mathf.Max(0,mobileScrollDown.y-delta.y);if(back&&selected?.swipe>0)mobileBackHeld=true;}
    e.Use();
   }else if(e.type==EventType.MouseUp){
    Vector2 delta=e.mousePosition-mobileStudyDown;
    bool rating=mobileStudyGesture&&!back&&Mathf.Abs(delta.y)>32&&Mathf.Abs(delta.y)>Mathf.Abs(delta.x);
    GUIUtility.hotControl=0;mobileStudyPointerControl=0;e.Use();
    TouchEvidence(rating?"swipe-"+(delta.y<0?3:1):mobileStudyDragging?"scroll":"tap");
    if(rating)MobileRate(card,delta.y<0?3:1);
    else if(!mobileStudyDragging&&!busy&&!back&&card!=null&&body.Contains(mobileStudyDown))StartCoroutine(FlipStudyCard(card,0));
   }
  }
 }
 void DrawMobileStudySidebar(Frame f){
  if(NativeBurstActive)return;
  var action=fxAction??session.action;
  var actor=action==null?null:f.units.FirstOrDefault(u=>u.unit_id==action.actor);
  var hand=session.hand??new Card[0];
  var card=hand.FirstOrDefault(c=>c.token==selected?.token)??hand.FirstOrDefault(c=>c.token==mobilePreferredCard)??hand.FirstOrDefault();
  bool back=!string.IsNullOrEmpty(answer);
  bool gradedBack=back&&selected?.swipe>0;
  string plain=back?answer:card?.Face??session.draw_issue??"等待下一次行动";
  string rich=back?answerRich:card?.front_rich;
  if(mobileTouchQA){plain=(back?"示例背面":"示例正面")+" · 仅用于触摸验收\n"+string.Join("\n",Enumerable.Range(1,18).Select(i=>"第 "+i+" 行：上下拖动阅读完整内容，评分请用底部手势区或按钮。"))+"\n【末行：完整内容已显示】";rich=null;}
  string face=(card?.token??"")+":"+back;
  if(face!=mobileStudyFace){mobileStudyFace=face;mobileStudyScroll=Vector2.zero;mobileStudyPointerControl=0;}
  Rect shell=mobileStudyExpanded?new Rect(35,92,1130,674):StudyLayoutRect;
  Sheet(shell,ivory);
  var heading=new Rect(shell.x+14,shell.y+8,Mathf.Max(90,shell.width-300),32);
  if(selected==null&&hand.Length>1){
   int index=Array.IndexOf(hand,card);
   if(HudButton(heading,"选卡 "+(index+1)+"/"+hand.Length+" · 切换",!busy)){mobilePreferredCard=hand[(index+1)%hand.Length].token;TouchEvidence("choose-card");}
  }else Type(heading,(actor==null?"词卡":CharacterTitle(actor))+" · "+(action?.ratings?.Length??0)+"/4",18,navy,TextAnchor.MiddleLeft);
  if(HudButton(new Rect(shell.xMax-270,shell.y+8,48,32),"字−"))MobileFont(-2);
  if(HudButton(new Rect(shell.xMax-216,shell.y+8,48,32),"字+"))MobileFont(2);
  if(HudButton(new Rect(shell.xMax-162,shell.y+8,68,32),"尺寸")){settingsCategory=3;OpenSettingsHub();OpenStudyLayoutPreview();}
  if(HudButton(new Rect(shell.xMax-88,shell.y+8,74,32),mobileStudyExpanded?"收起":"展开")){mobileStudyExpanded=!mobileStudyExpanded;TouchEvidence("expand");}
  Rect body=new Rect(shell.x+16,shell.y+48,shell.width-32,Mathf.Max(44,shell.height-112));
  Rect swipe=new Rect(shell.x+16,shell.yMax-55,Mathf.Max(100,shell.width-272),42);
  Fill(body,new Color(.92f,.93f,.96f));
  if(sidebarText==null)sidebarText=new GUIStyle(label){wordWrap=true,alignment=TextAnchor.UpperLeft,clipping=TextClipping.Clip};
  sidebarText.font=UiFontFor(plain);sidebarText.fontSize=Mathf.RoundToInt(MobileStudyFont);sidebarText.richText=rich!=null;sidebarText.normal.textColor=navy;
  string content=System.Text.RegularExpressions.Regex.Replace(rich??plain,@"</?size(?:=[^>]*)?>","",System.Text.RegularExpressions.RegexOptions.IgnoreCase);
  float width=body.width-30,height=Mathf.Max(body.height-12,sidebarText.CalcHeight(new GUIContent(content),width));
  bool overflow=height>body.height-12+1;
  if(gradedBack&&!mobileBackMeasured){mobileBackMeasured=true;mobileBackHeld=overflow;}
  MobileStudyPointer(body,swipe,card,gradedBack,overflow);
  mobileStudyScroll.y=Mathf.Clamp(mobileStudyScroll.y,0,Mathf.Max(0,height-(body.height-12)));
  GUI.BeginGroup(body);GUI.Label(new Rect(8,6-mobileStudyScroll.y,width,height),content,sidebarText);
  if(overflow){float ratio=(body.height-12)/height;float thumb=Mathf.Max(18,(body.height-12)*ratio);
   float y=6+(body.height-12-thumb)*mobileStudyScroll.y/Mathf.Max(1,height-(body.height-12));
   Fill(new Rect(body.width-10,6,4,body.height-12),new Color(.7f,.73f,.78f));Fill(new Rect(body.width-10,y,4,thumb),sky);
  }
  GUI.EndGroup();
  Type(swipe,gradedBack?(mobileBackHeld?"上下拖动阅读 · 等待确认":"核对答案中"):(overflow?"内容可滚动\n此处上滑良好 / 下滑忘记":"上滑良好 / 下滑忘记"),14,navy);
  if(gradedBack){
   if(HudButton(new Rect(shell.xMax-246,shell.yMax-55,112,42),"撤回",undoWindow||CanUndoReview)){ResetMobileBackReading();RequestReviewUndo();}
   if(HudButton(new Rect(shell.xMax-126,shell.yMax-55,110,42),mobileBackHeld?"继续结算":"暂停阅读",undoWindow)){mobileBackHeld=!mobileBackHeld;TouchEvidence("reading-hold");}
  }else{
   if(HudButton(new Rect(shell.xMax-246,shell.yMax-55,112,42),"↓ 忘记",!busy&&card!=null))MobileRate(card,1);
   if(HudButton(new Rect(shell.xMax-126,shell.yMax-55,110,42),"↑ 良好",!busy&&card!=null))MobileRate(card,3);
  }
  if(!busy&&session.short_finish_available&&HudButton(new Rect(390,530,260,34),"短收尾 · 学一张出手"))Act("shortFinish");
  if(!back&&CanUndoReview&&HudButton(new Rect(20,530,210,34),"撤回上一张"))RequestReviewUndo();
  if(!busy&&(session.pending!=null||session.pending_action!=null||session.pending_end!=null)){
   if(HudButton(new Rect(390,530,260,34),"核对战况 · 继续行动"))Act("recover");
  }else if(!busy&&notice!=""){
   Type(new Rect(20,478,700,42),notice,16,rose);if(HudButton(new Rect(390,530,260,34),"刷新战况"))Act("status");
  }
  if(!busy&&hand.Length==0&&fxBefore==null&&HudButton(new Rect(shell.x+16,shell.y+48,shell.width-32,42),"检查新到期词卡"))Act("refreshEmpty");
 }
}
