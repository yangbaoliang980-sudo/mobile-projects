using System.Collections;
using UnityEngine;
public partial class Brigade {
 bool CanUndoReview => Volley&&!busy&&selected==null&&!string.IsNullOrEmpty(session?.undo_review);
 void RequestReviewUndo(){
  if(undoWindow){undoPressed=true;return;}
  if(busy)return;
  if(selected?.flipped==true&&!string.IsNullOrEmpty(answer)){
   studyFeedback="已撤回翻面 · 本张评分未提交";
   Act("undoBack");return;
  }
  if(CanUndoReview)StartCoroutine(UndoLastReview());
  else notice="当前不能撤回：请在打开下一张卡前操作；已结算攻击或跨会话评分不支持倒退。";
 }
 IEnumerator UndoLastReview(){
  busy=true;notice="";dragging=picked=null;
  string word=session.undo_card??"上一张词卡";
  yield return Call(new Cmd{op="undoReview",battle=session.id,request=session.undo_review});
  if(notice==""){ClearFace();dealt=Now;studyFeedback="已撤回评分 · "+word;}
  busy=false;
 }
 void DrawReviewUndo(){
  if(!Volley||session.frame.outcome!="ONGOING")return;
  if(lastCardGrace&&undoWindow){
   float remaining=Mathf.Max(0,BackSeconds+FinalCardPause-(Now-backShown));
   bool grace=Now-backShown>=BackSeconds;
   string action=session.action?.kind=="ub"?"自动释放 UB":"自动攻击";
   Type(new Rect(20,549,220,44),action+" · "+remaining.ToString("0.0")+" 秒",17,Color.white);
   Type(new Rect(20,593,220,40),grace?"出手前仍可 "+ShortcutText(8)+" 撤回":"查看答案后自动出手",14,mint);
   Fill(new Rect(28,638,204,3),ink);
   Fill(new Rect(28,638,204*Mathf.Clamp01(remaining/(BackSeconds+FinalCardPause)),3),mint);
  }
  if(undoWindow||CanUndoReview){
   if(HudButton(new Rect(20,507,220,34),undoWindow?"撤回本次翻卡 · "+ShortcutText(8):"撤回上一张 · "+ShortcutText(8)))RequestReviewUndo();
  }
 }
}
