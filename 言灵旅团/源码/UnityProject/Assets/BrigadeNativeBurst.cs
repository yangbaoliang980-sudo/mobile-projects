using System.Linq;
using UnityEngine;
public partial class Brigade {
 bool NativeBurstActive {
  get {
   if(fxBefore==null||!fxUB||presentationMotion=="none"||presentationMotion=="reduced"||FxTime/BattleTiming.Scale>3.15f)return false;
   var actor=fxBefore.units.FirstOrDefault(u=>u.unit_id==sourceIdFx);
   var rig=actor==null?null:Rig(actor);
   return actor!=null&&IdentityIndex(actor.definition_id)<7&&rig!=null&&rig.lookup.ContainsKey("ub");
  }
 }
 void DrawBurstRig(ActorRig rig,string state,float frame,Vector2 foot,float size,bool right){
  GUI.BeginGroup(new Rect(0,87,1200,415));
  DrawRigFrame(rig,state,frame,foot-new Vector2(0,87),size,right);
  GUI.EndGroup();
 }
 // Dedicated source clip per character; never substitute a common burst atlas.
 void DrawNativeBurst(){
  if(fxBefore==null||!fxUB||presentationMotion=="none"||presentationMotion=="reduced")return;
  var actor=fxBefore.units.FirstOrDefault(u=>u.unit_id==sourceIdFx);if(actor==null)return;
  var rig=Rig(actor);if(rig==null||!rig.lookup.TryGetValue("ub",out var clip))return;
  int key=IdentityIndex(actor.definition_id);if(key>=7)return;
  // Author the cut-in in canonical seconds; gameplay speed scales every phase equally.
  float t=FxTime/BattleTiming.Scale,impact=2.2f,end=3.15f;
  if(t>end)return;
  float fade=Mathf.Clamp01(t/.12f)*(1-Mathf.Clamp01((t-2.98f)/.17f));
  var color=GUI.color;GUI.color=new Color(1,1,1,fade);
  Fill(new Rect(0,87,1200,415),new Color(.025f,.035f,.075f,.98f));
  Art2Radial(new Rect(0,87,1200,415),.32f*fade);
  // Original character still establishes identity before the actual skill0 motion.
  if(t<.5f){
   float enter=Mathf.SmoothStep(0,1,t/.25f);
   DrawCultureCard(new Rect(80-(1-enter)*160,90,690,407),key);
   if(!Art2NameBar(new Rect(700,280,470,55)))Slice(new Rect(700,280,470,55),"battle_bg_skillname_blue");
   Type(new Rect(705,280,460,55),BurstTitle(actor),30,BurstColors[key]);
  }else{
   float start=.5f;
   float frame=t<impact?Mathf.Lerp(0,clip.peak,Mathf.Clamp01((t-start)/(impact-start))):Mathf.Lerp(clip.peak,clip.count-1,Mathf.Clamp01((t-impact)/(2.98f-impact)));
   // Framing follows the native motion: melee has room to cross, staff users stay centered.
   float progress=Mathf.SmoothStep(0,1,Mathf.Clamp01((t-.8f)/(impact-.8f)));
   float x=key==0?380+185*progress:key==3?350+220*progress:key==5?410+140*progress:600;
   float size=key==0?286:key==3?260:key==5?280:key==2?292:key==1?270:key==4?260:278;
   // Fit the complete authored clip (including long weapons), not just idle body height.
   size=Mathf.Min(size,340f*rig.pixelsHigh/clip.height);
   float footY=150+clip.pivotY*size/rig.pixelsHigh;
   DrawBurstRig(rig,"ub",frame,new Vector2(x,footY),size,true);
   {
    var target=fxBefore.units.FirstOrDefault(u=>u.unit_id==targetIdFx);
    if(target!=null){
     var result=fxAfter?.units.FirstOrDefault(u=>u.unit_id==target.unit_id);
     bool hit=t>=impact&&result!=null&&(result.hp<target.hp||result.shield<target.shield);
     var targetFoot=new Vector2(895+(hit?12*Mathf.Sin(Mathf.Clamp01((t-impact)/.3f)*Mathf.PI):0),465);
     float targetSize=BattleActorHeight(target)*1.35f;
     var monster=fxBefore.enemy_profiles?.FirstOrDefault(enemy=>enemy.id==target.unit_id);
     if(monster!=null){
      GUI.BeginGroup(new Rect(0,87,1200,415));
      DrawDawnMonster(monster.art,targetFoot-new Vector2(0,87),targetSize,false,hit);
      GUI.EndGroup();
     }else if(Rig(target) is ActorRig foeRig){
      string state=hit?"hurt":"idle";
      var sequence=foeRig.lookup[state];
      float index=hit?Mathf.Clamp01((t-impact)/.28f)*(sequence.count-1):0;
      DrawBurstRig(foeRig,state,index,targetFoot,targetSize,false);
     }
    }
   }
   Type(new Rect(40,98,1120,50),BurstTitle(actor),30,BurstColors[key]);
   if(t>=impact&&fxAfter!=null)foreach(var unit in fxAfter.units){
    var before=fxBefore.units.FirstOrDefault(u=>u.unit_id==unit.unit_id);if(before==null)continue;
    int delta=unit.hp-before.hp,shield=unit.shield-before.shield;
    if(delta==0&&shield<=0)continue;
    string receipt=delta>0?"+"+delta:delta<0?(-delta).ToString():"护盾 +"+shield;
    float px=unit.side=="ENEMY"?875:230+unit.slot*145;
    Type(new Rect(px-85,185-(t-impact)*35,170,52),receipt,delta<0?34:26,delta<0?gold:mint);
   }
  }
  GUI.color=color;
 }
}
