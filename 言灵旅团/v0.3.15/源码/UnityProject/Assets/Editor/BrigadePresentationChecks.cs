using UnityEngine;
public static class BrigadePresentationChecks {
 public static void Run(){
  foreach(bool ub in new[]{false,true}){
   float hit=BattleTiming.Impact(ub),end=BattleTiming.Duration(ub);
   Require(!BattleTiming.Contact(hit-.001f,ub),"no premature hit");
   Require(BattleTiming.Contact(hit,ub),"contact at impact");
   Require(Mathf.Abs(BattleTiming.Travel(hit,ub)-1)<.001f,"actor at target on impact");
   Require(Mathf.Abs(BattleTiming.Travel(end,ub))<.001f,"actor home before handoff");
   for(float t=0;t<end;t+=.005f)Require(BattleTiming.Travel(t,ub)>=-.05f&&BattleTiming.Travel(t,ub)<=1.001f,"bounded travel");
  }
  Debug.Log("PRESENTATION_CHECKS_PASS: normal and UB contact/return timings");
 }
 static void Require(bool value,string message){if(!value)throw new System.Exception("Presentation: "+message);}
}
