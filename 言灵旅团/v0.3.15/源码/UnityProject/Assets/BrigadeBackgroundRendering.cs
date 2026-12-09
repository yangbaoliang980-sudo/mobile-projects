using UnityEngine;
public partial class Brigade {
 bool backgroundLimited;
 int foregroundSync,foregroundRate;
 void OnApplicationFocus(bool focused){
  if(!focused&&!backgroundLimited){
   foregroundSync=QualitySettings.vSyncCount;
   foregroundRate=Application.targetFrameRate;
   QualitySettings.vSyncCount=0;
   Application.targetFrameRate=30;
   backgroundLimited=true;
  }else if(focused&&backgroundLimited){
   QualitySettings.vSyncCount=foregroundSync;
   Application.targetFrameRate=foregroundRate;
   backgroundLimited=false;
  }
 }
}
