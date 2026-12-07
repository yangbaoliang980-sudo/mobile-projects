using UnityEngine;
public partial class Brigade {
 void OnApplicationPause(bool paused){
#if UNITY_ANDROID && !UNITY_EDITOR
  if(paused)using(var bridge=new AndroidJavaClass("com.yanlingbrigade.mobile.UnityBridge"))bridge.CallStatic("suspend",false);
#endif
 }
 void OnApplicationQuit(){
#if UNITY_ANDROID && !UNITY_EDITOR
  using(var bridge=new AndroidJavaClass("com.yanlingbrigade.mobile.UnityBridge"))bridge.CallStatic("suspend",true);
#endif
 }
}
