using UnityEngine;

// Pure presentation timing: no health, charge, rating or reward mutations.
// Speed 由玩家设置（战斗设置 / 主页「看板与设置」），同时缩放演出总长与命中点，
// 让「四张卡提交后 → 角色动作结束」这一段可以压到不足一秒。
public static class BattleTiming {
 public static float Speed=0.55f;
 static float? actionScale;
 public static float Scale => actionScale??Mathf.Clamp(Speed,0.15f,1.5f);
 static float S => Scale;
 public static void BeginAction(){actionScale=Mathf.Clamp(Speed,0.15f,1.5f);}
 public static void EndAction(){actionScale=null;}
 public static float Duration(bool ub){return (ub?3.6f:1.05f)*S;}
 public static float Impact(bool ub){return (ub?2.2f:.42f)*S;}
 public static float Travel(float t,bool ub){
  float start=(ub?1.8f:.12f)*S, hit=Impact(ub), retreat=hit+.13f*S, end=Duration(ub)-.08f*S;
  if(t<start)return -.045f*Mathf.Sin(Mathf.PI*t/Mathf.Max(.001f,start));
  if(t<hit)return Mathf.SmoothStep(0,1,(t-start)/Mathf.Max(.001f,hit-start));
  if(t<retreat)return 1;
  return 1-Mathf.SmoothStep(0,1,(t-retreat)/Mathf.Max(.001f,end-retreat));
 }
 public static bool Contact(float t,bool ub){return t>=Impact(ub);}
 public static string Phase(float t,bool ub){
  if(ub&&t<1.8f*S)return "UB · 蓄力";
  if(t<(ub?1.9f:.18f)*S)return "起手";
  if(!Contact(t,ub))return "接近目标";
  if(t<Impact(ub)+.13f*S)return "命中";
  return "收招归位";
 }
}
