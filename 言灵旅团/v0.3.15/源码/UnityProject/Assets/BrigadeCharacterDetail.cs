using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 int characterDetailTab;
 Vector2 characterStatsScroll;
 void DetailToGrowth(int section){equipmentPageOverlay=0;equipmentInfo=null;SetEquipmentSection(section);}
 string CharacterAttackLabel(EquipmentCharacter c){return c.attack_kind=="magic"?"魔法攻击":"物理攻击";}
 void DrawCharacterExperience(string id){
  var up=view?["nav"]?["upgrades"]?[id];
  var next=view?["learning_view"]?["previews"]?[id]?["after"] as JObject;
  float xp=(float?)up?["xp_total"]??0,need=(float?)up?["requires_xp_total"]??0;
  string status=up==null?"经验待读取":next==null?"已达当前等级上限 · 累计 EXP "+xp.ToString("0"):
   xp>=need?"经验已满足 · 可查看升级费用":"距下一级还需 EXP "+(need-xp).ToString("0");
  Type(new Rect(162,464,340,28),status,17,navy);
  Fill(new Rect(193,497,279,10),new Color(.65f,.70f,.76f));
  float start=(float?)up?["level_start_xp"]??0;
  if(up!=null&&next!=null)Fill(new Rect(195,499,275*Mathf.Clamp01((xp-start)/Mathf.Max(1,need-start)),6),new Color(.25f,.78f,.56f));
 }
 void DrawCharacterDetailPage(){
  bool outer=GUI.enabled;GUI.enabled=outer&&!busy;
  try{DrawAuthoredTemplate("growth.details",GrowthDetailsTemplateData());}
  finally{GUI.enabled=outer;}
 }

}
