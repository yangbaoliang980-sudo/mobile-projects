using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 Vector2 levelListScroll;
 JObject levelUsePlan;
 IEnumerator LoadExperiencePlan(string cid,string pack,int quantity){
  busy=true;notice="";
  yield return Fetch("trainingPreview",new JObject{["character_id"]=cid,["pack"]=pack,["quantity"]=quantity},j=>levelUsePlan=j);
  busy=false;
  if(notice==""){featured=IdentityIndex(cid);trainConfirm=true;}
  else{trainConfirm=false;levelUsePlan=null;equipmentInfoTitle="经验预览失败";equipmentInfo=notice;}
 }
 void DrawExperienceConfirm(){DrawAuthoredTemplate("growth.confirm.level",ExperienceConfirmTemplateData(levelUsePlan));}
}
