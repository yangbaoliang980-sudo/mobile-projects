using System;
using System.Linq;
using UnityEngine;
public partial class Brigade {
 static readonly string[] BurstTitles={"公主斩击","精灵祝福","暗影爆发","燃烧冲击","全体治愈","风刃连斩","童话星愿"};
 static readonly Color[] BurstColors={new Color(1,.72f,.26f),new Color(.42f,1,.68f),new Color(.76f,.35f,1),new Color(1,.42f,.18f),new Color(1,.67f,.86f),new Color(.36f,.75f,1),new Color(.83f,.63f,1)};
 string BurstTitle(Unit actor){int k=IdentityIndex(actor.definition_id);return k<BurstTitles.Length?BurstTitles[k]:"Union Burst";}
 void DrawRoleEffects(Frame frame){
  if(fxBefore==null||miss)return;
  float age=(FxTime-BattleTiming.Impact(fxUB))/BattleTiming.Scale;if(age<0||age>.68f)return;
  if(fxBefore.boss_pressure?.fracture_bonus==0&&frame.boss_pressure?.fracture_bonus>0){
   var boss=frame.units.FirstOrDefault(u=>u.side=="ENEMY"&&u.hp>0);
   if(boss!=null){
    var point=Foot(boss)+new Vector2(0,-BattleActorHeight(boss)*.68f);
    Flare(point,92*(1-age/.75f),new Color(.92f,.70f,1), "spark");
    Type(new Rect(point.x-115,point.y-95,230,42),"封印破裂",29,gold);
   }
  }
  foreach(var group in (frame.relic_triggers??Array.Empty<RelicTrigger>()).Where(trigger=>trigger.unit_id!=null).GroupBy(trigger=>trigger.unit_id)){
   var target=frame.units.FirstOrDefault(unit=>unit.unit_id==group.Key);
   if(target==null)continue;
   var point=Foot(target)+new Vector2(0,-BattleActorHeight(target)-22);
   var tags=group.Select(trigger=>trigger.effect=="poison"?"中毒":trigger.effect=="curse"?"诅咒":trigger.effect=="black_flame"?"黑焰":"遗物").Distinct();
   Type(new Rect(point.x-70,point.y-14,140,28),string.Join(" · ",tags),16,new Color(.84f,.69f,1));
  }
  var actor=frame.units.FirstOrDefault(u=>u.unit_id==sourceIdFx);if(actor==null)return;
  int k=IdentityIndex(actor.definition_id);if(k>=7)return;
  float p=age/.68f;Color c=BurstColors[k];c.a=1-p;
  foreach(var u in frame.units){
   if(!fxOld.TryGetValue(u.unit_id,out var old))continue;
   int healing=u.hp-old.hp,shield=u.shield-old.shield;
   if(healing<=0&&shield<=0)continue;
   Vector2 center=Foot(u)+new Vector2(0,-65);
   for(int j=0;j<7;j++){
    float a=j*Mathf.PI*2/7+age*2;var point=center+new Vector2(Mathf.Cos(a)*42,Mathf.Sin(a)*18-60*p);
    Flare(point,18*(1-p),new Color(.5f,1,.72f,1-p),"spark");
   }
   Type(new Rect(center.x-90,center.y-95-p*25,180,40),healing>0?"+"+healing:"护盾 +"+shield,26,new Color(.45f,1,.65f,1-p*.5f));
  }
 }
 void DrawEquipmentDrop(Rect rect,EquipmentDrop drop){
  Sheet(rect,new Color(.73f,.66f,.87f));Fill(new Rect(rect.x+3,rect.y+3,rect.width-6,rect.height-6),ivory);
  var center=new Vector2(rect.center.x,rect.y+37);Color metal=new Color(.3f,.43f,.65f);
  // Nested scroll views clip rotated GUI strokes in the wrong coordinate space.
  // Use the same readable item glyph as other receipt tiles inside that viewport.
  if(inRecordList)Type(new Rect(rect.x,rect.y+4,rect.width,57),drop.glyph,35,metal);
  else if(drop.glyph=="剑"){Stroke(center+new Vector2(-18,19),center+new Vector2(20,-19),7,metal);Stroke(center+new Vector2(-20,3),center+new Vector2(-3,20),5,gold);}
  else if(drop.glyph=="杖"){Stroke(center+new Vector2(-15,23),center+new Vector2(10,-16),6,gold);Flare(center+new Vector2(12,-18),28,new Color(.56f,.35f,.85f),"spark");}
  else Type(new Rect(rect.x,rect.y+4,rect.width,57),drop.glyph,35,metal);
  Type(new Rect(rect.x,rect.y+64,rect.width,27),drop.name,16,navy);
  Type(new Rect(rect.x,rect.y+93,rect.width,26),"× "+drop.amount,20,navy);
  Type(new Rect(rect.x-10,rect.yMax+7,rect.width+20,25),"持有 "+drop.owned,15,sky);
 }
}
