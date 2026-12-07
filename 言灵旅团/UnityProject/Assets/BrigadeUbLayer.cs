using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

public partial class Brigade {
 bool shattering;float shatterStart;
 readonly List<UbRequest> localUb=new List<UbRequest>();
 bool HasOverlay {get{return session?.suspended!=null;}}
 bool BossDecisionPoint=>session?.review_rules=="manual-v1"&&string.IsNullOrEmpty(session.labyrinth)&&session.admission?.stage_id=="MOCK_P07_STAGE_004"&&session.pending_end!=null;
 void StoreLocalUbRequests(){if(session!=null){PlayerPrefs.SetString("UB.pending."+session.id,JsonConvert.SerializeObject(localUb));PlayerPrefs.Save();}}
 void RestoreLocalUbRequests(){
  if(session==null)return;
  localUb.Clear();localUb.AddRange(JsonConvert.DeserializeObject<List<UbRequest>>(PlayerPrefs.GetString("UB.pending."+session.id,"[]")));
 }
 bool UbPending(string actor){return localUb.Any(r=>r.actor==actor)||(session.ub_requests??new UbRequest[0]).Any(r=>r.actor==actor&&(r.state=="queued"||r.state=="active"));}
 void QueueUb(string actor){
  if(UbPending(actor))return;
  dragging=null;
  localUb.Add(new UbRequest{id=Guid.NewGuid().ToString("N"),actor=actor,state="queued"});StoreLocalUbRequests();
  if(!busy)StartCoroutine(SendUbRequests());
 }
 IEnumerator SendUbRequests(){busy=true;notice="";yield return AdvanceBattle();busy=false;}
 IEnumerator FlushUbRequests(){
  while(localUb.Count>0&&notice==""){
   if(session.frame.outcome!="ONGOING"){localUb.Clear();StoreLocalUbRequests();yield break;}
   var r=localUb[0];yield return Call(new Cmd{op="ub",battle=session.id,request=r.id,actor=r.actor});
   if(notice==""){localUb.RemoveAt(0);StoreLocalUbRequests();}
  }
 }
 IEnumerator AdvanceBattle(){
  for(int step=0;step<16&&notice==""&&session!=null&&!battleSyncRequested;step++){
   while(LearningPaused&&!battleSyncRequested)yield return null;
   if(battleSyncRequested)yield break;
   if(session.timeline!=null){yield return PlayStudioTimeline();continue;}
   yield return FlushUbRequests();if(notice!="")yield break;
   if(!string.IsNullOrEmpty(session.overlay_exit)){
    yield return ShatterUbLayer();if(battleSyncRequested)yield break;
    yield return Call(new Cmd{op="recover",battle=session.id});
    if(notice==""&&session.action!=null)studyFeedback="已恢复原行动 · "+session.action.ratings.Length+"/"+session.action.Required;
    continue;
   }
   bool readyQueue=!HasOverlay&&session.action?.kind!="ub"&&session.selected?.flipped!=true&&(session.ub_requests??new UbRequest[0]).Any(r=>r.state=="queued");
   if(BossDecisionPoint&&!readyQueue)break;
   if(session.sentry_wait&&!HasOverlay&&!readyQueue)break;
   if(session.pending!=null||session.pending_action!=null||session.pending_end!=null||readyQueue){
    if(!readyQueue)yield return new WaitForSecondsRealtime(.06f);
    yield return FlushUbRequests();if(notice!="")yield break;
    while(LearningPaused&&!battleSyncRequested)yield return null;
   if(battleSyncRequested)yield break;
    yield return Call(new Cmd{op="recover",battle=session.id});continue;
   }
   break;
  }
 }
 void DrawUbButtons(Frame f){
  if(!Volley||f.outcome!="ONGOING")return;
  foreach(var u in f.units){
   if(u.side!="PLAYER")continue;
   int charge=session.charge!=null&&session.charge.TryGetValue(u.unit_id,out var value)?value:0;
   bool queued=UbPending(u.unit_id);
   PortraitButton(f,u,charge,queued,HasOverlay&&session.action?.actor==u.unit_id,charge>=10&&u.hp>0&&!queued);
  }
 }
 void DrawSuspendedCards(){
  var held=session.suspended?.hand;if(held==null)return;
  var tint=GUI.color;GUI.color=new Color(1,1,1,shattering?1:.38f);
  for(int i=0;i<held.Length;i++){var r=HandRect(i,held.Length);r.y+=shattering?0:15;CardFace(r,held[i].Face,FanAngle(i,held.Length),false,false,null);}
  GUI.color=tint;
 }
 void DrawUbCardLayer(){
  if(!HasOverlay)return;
  DrawSuspendedCards();
  float w=Mathf.Max(462,HandRect(0,4).width*3.79f+16);
  var area=new Rect(600-w/2,568,w,227);
  if(shattering){DrawShards(area);return;}
  var actor=UbLayerActor();
  Color tone=UbTone(actor);
  var wash=Color.Lerp(new Color(.10f,.12f,.15f),tone,.18f);
  wash.a=.64f;StudySurface(area,wash);
  Art2FiligreeCorners(area);
  if(actor!=null){
   int kind=IdentityIndex(actor.definition_id);
   if(kind<Skins.Length-1)FaceBox(new Rect(area.x+12,area.y+5,34,35),kind);
   Type(new Rect(area.x+53,area.y+4,158,35),CharacterTitle(actor)+" · UB",16,Color.white,TextAnchor.MiddleLeft);
  }
  Fill(new Rect(area.x,area.y,area.width,2),tone);
  Fill(new Rect(area.x,area.yMax-2,area.width,2),tone);
  for(int i=0;i<4;i++){
   var mark=new Rect(area.center.x-50+i*26,area.y+18,21,3);
   Fill(mark,i<session.action.ratings.Length?tone:new Color(1,1,1,.30f));
   if(actor!=null&&presentationMotion!="none"){
    var slot=HandRect(i,4);
    DrawWeaponContact(actor,new Vector2(slot.center.x,slot.y-10),(Now-dealt-i*.08f),false);
   }
  }
  var old=session.suspended.action;
  string restore=old==null?"UB 后继续敌方回合":"UB 后继续"+CharacterTitle(session.frame.units.First(u=>u.unit_id==old.actor))+"普通行动 · "+old.ratings.Length+"/4";
  var resumeHint=new Rect(area.center.x-230,538,460,26);
  StudyPlate(resumeHint,tone);
  Type(resumeHint,restore,17,Color.white);
 }
 Unit UbLayerActor(){
  var id=session?.action?.actor;
  return session?.frame?.units?.FirstOrDefault(u=>u.unit_id==id);
 }
 Color UbTone(Unit actor){
  switch(IdentityIndex(actor?.definition_id)){
   case 0:return new Color(1,.77f,.37f);
   case 1:return new Color(.49f,.90f,.74f);
   case 2:return new Color(.53f,.73f,1);
   case 3:return new Color(1,.72f,.32f);
   case 4:return new Color(1,.67f,.77f);
   case 5:return new Color(.57f,.76f,1);
   case 6:return new Color(.85f,.72f,1);
   default:return gold;
  }
 }
 IEnumerator ShatterUbLayer(){
  ClearFace();shattering=true;shatterStart=Now;
  if(!string.IsNullOrEmpty(qaCaptureDirectory))CapturePresentation(90,"overlay-before-shatter");
  float duration=presentationMotion=="none"?0:presentationMotion=="reduced"?.18f:.55f;
  bool captured=false;
  while(!battleSyncRequested&&Now-shatterStart<duration){if(!captured&&Now-shatterStart>.22f){captured=true;CapturePresentation(90,"shattering");}yield return null;}
  shattering=false;
 }
 void DrawShards(Rect area){
  float p=Mathf.Clamp01((Now-shatterStart)/.55f);
  if(presentationMotion=="none")return;
  var tint=GUI.color;var tone=UbTone(UbLayerActor());tone.a=1-p;
  if(presentationMotion=="reduced"){Fill(area,tone);GUI.color=tint;return;}
  // Fixed 24 textured fragments; only the decorative cover breaks, never text.
  for(int y=0;y<3;y++)for(int x=0;x<8;x++){
   float w=area.width/8,h=area.height/3;var r=new Rect(area.x+x*w,area.y+y*h,w-3,h-3);
   float direction=x-3.5f;r.x+=direction*25*p;r.y+=(y-1)*45*p+110*p*p;
   var matrix=GUI.matrix;GUIUtility.RotateAroundPivot(direction*18*p+(y-1)*12*p,r.center);
   Fill(r,new Color(tone.r*.43f,tone.g*.43f,tone.b*.43f,tone.a));Fill(new Rect(r.x,r.y,r.width,2),tone);
   GUI.matrix=matrix;
  }
  GUI.color=tint;
 }
}


