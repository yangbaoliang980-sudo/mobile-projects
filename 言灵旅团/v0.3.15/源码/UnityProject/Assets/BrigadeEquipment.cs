using System;
using System.Linq;
using System.Collections;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using UnityEngine;
public partial class Brigade {
 [Serializable] public class EquipmentStats {public int max_hp,attack,defense,atk_phys,atk_magic;}
 [Serializable] public class CharacterSkillPreview {public string key,label;public int before,after;}
 // 养成层物魔细分（后端 equipment_system.CATALOG.bonuses5）。旧 3 维仍用于战斗与战力，
 // 这里只做真实数值的展示；bonuses5 缺失时回退到 3 维，不编造细分值。
 [Serializable] public class EquipmentStats5 {public int max_hp,atk_phys,atk_magic,def_phys,def_magic;}
 [Serializable] public class EquipmentCharacter {public string character_id,attack_kind;public CharacterSkillPreview[] skill_previews;public EquipmentStats stats,combat_stats;public int power;public string[] skill_names;
  // T4：后端真实技能数据。skill_effect 为 PROFILES 的效果类型代号，skill_steps 为回合序列。
  // 两者都直接来自后端 character_skills.PROFILES，前端不生成、不推测文案与数值。
  public string skill_effect;public int[] skill_steps;}
 [Serializable] public class EquipmentLoadout {public string character_id,slot,item_id;}
 bool equipmentOpen,equipmentGrowthPage,equipmentLedgerPage,equipmentBlossomPage,equipmentActivityPage;int equipmentCharacter,equipmentSelection,equipmentMemoryShards;long equipmentRevision;
 Newtonsoft.Json.Linq.JObject equipmentActivities,equipmentAffinity,equipmentProfile,equipmentRecruitResult;
 int equipmentFilter;bool equipmentAvailableOnly,equipmentBattlePinned;
 int equipmentSlotSelect=-1; // 角色详情页：当前选中要装备的槽索引（-1=未选中，0-5 对应六个槽）
 EquipmentDrop[] equipmentItems;EquipmentCharacter[] equipmentCharacters;EquipmentLoadout[] equipmentLoadouts;
 JObject equipmentGrowth;JArray equipmentMaterials,equipmentLedger;
 // T5：养成确认弹窗的真实 before/after 预览。来源 equipmentInventory 响应的 previews 字段，
 // 全部由后端按既有公式从真实存档推导；后端没给预览时为 null，弹窗保留原占位并标注「暂无描述」。
 Newtonsoft.Json.Linq.JObject equipmentPreviews;
 JObject equipmentFillPreviews;
 // A2：每件装备的强化预览（后端 equipment_upgrade 真实等级算出）。后端没给就不显示。
 Newtonsoft.Json.Linq.JObject equipmentUpgradePreviews;
 Vector2 equipmentScroll,equipmentLedgerScroll;
 JObject pendingEquipmentCommand;
 string missionClaimMessage;
 bool equipmentRequestRejected;
 string equipmentActionFailure;
 string equipmentConfirm, equipmentConfirmOp,equipmentConfirmItem,equipmentConfirmSlot,equipmentInfo,equipmentInfoTitle;
 string EquipmentSlotName(string slot){return slot.StartsWith("weapon")?"武器":slot.StartsWith("armor")?"防具":"饰品";}
 string StatText(EquipmentStats stats){return "生命 +"+stats.max_hp+"   攻击 +"+stats.attack+"   防御 +"+stats.defense;}
 // 装备详情用：把同一数值按物/魔归属展开，总和与 StatText 的攻击/防御一致。
 string StatText5(EquipmentDrop item){
  if(item.bonuses5==null)return StatText(item.bonuses);
  var b=item.bonuses5;
  return "生命 +"+item.bonuses.max_hp+"   物攻 +"+b.atk_phys+"   魔攻 +"+b.atk_magic+"   物防 +"+b.def_phys+"   魔防 +"+b.def_magic;
 }
 int MaterialCount(string name){return (int?)equipmentMaterials?.FirstOrDefault(x=>(string)x["name"]==name)?["amount"]??0;}
 void OpenEquipmentInventory(int targetTab=-1){
  if(targetTab!=4){
   if(desk&&tab=="队伍"&&!rosterOpen)OpenCharacterGrowth(featured,targetTab==1?1:targetTab==3?2:0);
   else OpenCharacterSelection();
   return;
  }
  BeginEquipmentInventory(targetTab);
 }
 void BeginEquipmentInventory(int targetTab=-1){
  // Entering from a member detail must retain that member's stable identity.
  if(desk&&tab=="队伍"&&!rosterOpen&&equipmentCharacters!=null){
   int memberIndex=Array.FindIndex(equipmentCharacters,c=>IdentityIndex(c.character_id)==featured);
   if(memberIndex>=0)equipmentCharacter=memberIndex;
  }
  equipmentPageOverlay=0;equipmentPageOwner=-1;
  equipmentUniquePage=false;equipmentSkillsPage=false;
  equipmentOpen=true;equipmentSPOpen=false;equipmentItems=null;equipmentConfirm=null;equipmentInfo=null;PlayerPrefs.SetInt("equipEntrySeen",1);PlayerPrefs.Save();
  if(targetTab==0){equipmentGrowthPage=false;equipmentLedgerPage=false;}
  else if(targetTab==1){equipmentGrowthPage=true;equipmentLedgerPage=false;}
  else if(targetTab==2){equipmentGrowthPage=false;equipmentLedgerPage=true;}
  else if(targetTab==3){equipmentBlossomPage=true;equipmentGrowthPage=false;equipmentLedgerPage=false;}
  else if(targetTab==4){equipmentActivityPage=true;equipmentBlossomPage=false;equipmentGrowthPage=false;equipmentLedgerPage=false;}
  if(targetTab!=3)equipmentBlossomPage=false;
  if(targetTab!=4)equipmentActivityPage=false;
  StartCoroutine(LoadEquipmentInventory());}
 void ReadEquipment(JObject j){
  equipmentItems=j["items"].ToObject<EquipmentDrop[]>();equipmentLoadouts=j["loadouts"].ToObject<EquipmentLoadout[]>();
  equipmentCharacters=j["characters"].ToObject<EquipmentCharacter[]>();equipmentRevision=(long)j["revision"];
  equipmentGrowth=j["growth"] as JObject;equipmentMaterials=j["materials"] as JArray;equipmentLedger=j["ledger"] as JArray;
  if(j["player"] is JObject latestPlayer)playerProfile=(JObject)latestPlayer.DeepClone();
  else if(playerProfile!=null&&equipmentMaterials!=null)playerProfile["materials"]=equipmentMaterials.DeepClone();
  equipmentBattlePinned=(bool?)j["active_battle_pinned"]??false;
  equipmentMemoryShards=(int?)j["memory_shards"]??0;
  equipmentActivities=j["activities"] as Newtonsoft.Json.Linq.JObject;
  equipmentAffinity=j["affinity"] as Newtonsoft.Json.Linq.JObject;
  equipmentProfile=j["profile"] as Newtonsoft.Json.Linq.JObject;
  // T5：读取后端只读预览（character_id -> op -> 预览对象）。后端未返回时保持 null。
  equipmentPreviews=j["previews"] as Newtonsoft.Json.Linq.JObject;
  equipmentFillPreviews=j["fill_previews"] as JObject;
  equipmentUpgradePreviews=j["upgrade_previews"] as Newtonsoft.Json.Linq.JObject;
  if(j["recruit_result"] is Newtonsoft.Json.Linq.JObject rr){equipmentRecruitResult=rr;OpenRecruitPresentation();}
  else equipmentRecruitResult=j["last_recruit_result"] as JObject;
  // Refresh both cached navigation snapshots after gear mutations without replacing base stats.
  foreach(var snapshot in new[]{view,residenceState}){
   if(snapshot==null)continue;
   foreach(var list in new[]{snapshot["roster"] as JArray,snapshot["party"]?["members"] as JArray}){
    if(list==null)continue;
    foreach(var member in list){
     var current=j["characters"].FirstOrDefault(x=>(string)x["character_id"]==(string)member["character_id"]);
     if(current!=null)foreach(string key in new[]{"power","combat_stats","power_version"})member[key]=current[key]?.DeepClone();
    }
   }
  }
  equipmentCharacter=Mathf.Clamp(equipmentCharacter,0,Mathf.Max(0,equipmentCharacters.Length-1));
 }
 IEnumerator LoadEquipmentInventory(){busy=true;notice="";yield return Fetch("studyAdventure",Op("equipmentInventory"),ReadEquipment);busy=false;}
 void AskEquipment(string text,string op,string item=null,string slot=null){equipmentConfirmScroll=Vector2.zero;equipmentConfirm=text;equipmentConfirmOp=op;equipmentConfirmItem=item;equipmentConfirmSlot=slot;}
 // T5：从后端 previews 取当前角色 + 当前 op 的真实预览。取不到返回 null（前端保留原占位）。
 Newtonsoft.Json.Linq.JObject EquipmentPreview(){
  // A2：单件强化取该装备的真实预览；批量强化取当前角色的批量预览。
  if(equipmentConfirmOp=="equipmentUpgrade"){
   if(equipmentUpgradePreviews==null||string.IsNullOrEmpty(equipmentConfirmItem))return null;
   return equipmentUpgradePreviews[equipmentConfirmItem] as Newtonsoft.Json.Linq.JObject;
  }
  if(equipmentConfirmOp=="equipmentBatchUpgrade"){
   if(equipmentPreviews==null||equipmentCharacters==null||equipmentCharacters.Length==0)return null;
   string batchCid=equipmentCharacters[equipmentCharacter].character_id;
   var batchChar=equipmentPreviews[batchCid] as Newtonsoft.Json.Linq.JObject;
   if(batchChar==null)return null;
   return batchChar["equipmentBatchUpgrade"] as Newtonsoft.Json.Linq.JObject;
  }
  if(equipmentPreviews==null||equipmentCharacters==null||equipmentCharacters.Length==0)return null;
  string cid=equipmentCharacters[equipmentCharacter].character_id;
  var byChar=equipmentPreviews[cid] as Newtonsoft.Json.Linq.JObject;
  if(byChar==null)return null;
  return byChar[equipmentConfirmOp] as Newtonsoft.Json.Linq.JObject;
 }
 // T5：按指定 op 取当前角色的后端预览（只读预览入口用；不依赖 equipmentConfirmOp）。
 Newtonsoft.Json.Linq.JObject EquipmentPreviewFor(string op){
  if(equipmentPreviews==null||equipmentCharacters==null||equipmentCharacters.Length==0)return null;
  string cid=equipmentCharacters[equipmentCharacter].character_id;
  var byChar=equipmentPreviews[cid] as Newtonsoft.Json.Linq.JObject;
  if(byChar==null)return null;
  return byChar[op] as Newtonsoft.Json.Linq.JObject;
 }
 // T5：战力口径与装备页显示完全一致（BrigadeEquipment.cs 的 power 计算）：
 // 战力 = (生命 + 攻击*4 + 防御*2) + Rank*50 + 技能等级和*3。这里只用于展示差值，
 // before/after 的属性值全部来自后端，本方法不引入任何新数值。
 int PreviewPower(Newtonsoft.Json.Linq.JObject p,bool after){
  if(p==null)return 0;
  var st=p[after?"after":"before"] as Newtonsoft.Json.Linq.JObject;
  if(st==null)return 0;
  int hp=(int?)st["max_hp"]??0,atk=(int?)st["attack"]??0,def=(int?)st["defense"]??0;
  int rank=(int?)(after?(p["after_rank"]??p["rank"]):p["rank"])??1;
  var sk=p["skills"] as Newtonsoft.Json.Linq.JObject;int s=0;
  // 口径与装备页显示完全一致：只计 ub / skill1 / skill2，**不含 ex**（见装备页 power 公式）。
  if(sk!=null){s+=(int?)sk["ub"]??0;s+=(int?)sk["skill1"]??0;s+=(int?)sk["skill2"]??0;}
  return hp+atk*4+def*2+((string)p["op"]=="equipmentUpgrade"?0:rank*50+s*3);
 }
 // T5：确认弹窗里的真实 before → after 对比。行数据全部来自后端 previews.rows。
 void DrawPreviewRows(Newtonsoft.Json.Linq.JObject p,float y){
  var rows=p["rows"] as Newtonsoft.Json.Linq.JArray;
  if(rows==null||rows.Count==0)return;
  Fill(new Rect(300,y,600,26),new Color(.94f,.90f,.78f));
  Type(new Rect(300,y,180,26),"属性",15,new Color(.42f,.30f,.06f),TextAnchor.MiddleLeft);
  Type(new Rect(470,y,160,26),"当前 → 提升后",15,new Color(.42f,.30f,.06f),TextAnchor.MiddleLeft);
  Type(new Rect(800,y,100,26),"差值",15,new Color(.42f,.30f,.06f),TextAnchor.MiddleRight);
  y+=28;
  for(int i=0;i<rows.Count;i++){
   var r=rows[i];
   string label=(string)r["label"]??"";if(label=="攻击"&&equipmentCharacters!=null)label=CharacterAttackLabel(equipmentCharacters[equipmentCharacter]);
   int before=(int?)r["before"]??0,after=(int?)r["after"]??0,delta=(int?)r["delta"]??0;
   Fill(new Rect(300,y,600,24),i%2==0?new Color(1,1,1,.55f):new Color(1,1,1,.18f));
   Type(new Rect(308,y,120,24),label,17,navy,TextAnchor.MiddleLeft);
   Type(new Rect(470,y,170,24),before+" → "+after,17,navy,TextAnchor.MiddleLeft);
   Type(new Rect(800,y,92,24),(delta>0?"+":"")+delta,17,delta>0?new Color(.16f,.50f,.30f):new Color(.42f,.50f,.60f),TextAnchor.MiddleRight);
   y+=26;
  }
  int pb=PreviewPower(p,false),pa=PreviewPower(p,true);
  Fill(new Rect(300,y,600,26),new Color(.90f,.95f,1f));
  Type(new Rect(308,y,180,26),(string)p["op"]=="equipmentUpgrade"?"装备属性评分":"战力",16,navy,TextAnchor.MiddleLeft);
  Type(new Rect(470,y,170,26),pb.ToString("N0")+" → "+pa.ToString("N0"),16,navy,TextAnchor.MiddleLeft);
  Type(new Rect(800,y,92,26),(pa-pb>0?"+":"")+(pa-pb),16,pa>pb?new Color(.16f,.50f,.30f):new Color(.42f,.50f,.60f),TextAnchor.MiddleRight);
 }
 // T4：后端效果类型代号 -> 中文标签。仅为既有代号的翻译对照表，
 // 不新增任何效果语义；后端未返回代号时显示「暂无描述」，绝不编造。
 static readonly Dictionary<string,string> SkillEffectLabels=new Dictionary<string,string>{
  {"self_heal","自身回复"},{"party_shield","全队护盾"},{"blast","魔力爆发"},
  {"strike","物理连击"},{"heal","治疗回复"},{"self_shield","自身护盾"}};
 string SkillEffectLabel(string code){
  if(string.IsNullOrEmpty(code))return "暂无描述";
  return SkillEffectLabels.TryGetValue(code,out var label)?label:code;
 }
 // T4：技能回合序列（后端 skill_steps）渲染成「技能1 → 技能2 → 技能1」这类真实顺序。
 string SkillStepText(int[] steps,string[] names){
  if(steps==null||steps.Length==0)return "";
  var parts=new System.Collections.Generic.List<string>();
  foreach(var s in steps){
   if(s==0){parts.Add("普通攻击");continue;}
   int i=s-1;
   if(i>=0&&i<names.Length&&i<2)parts.Add(names[i]);
  }
  return parts.Count==0?"":string.Join(" → ",parts);
 }
 // T5：生成预览的纯文本（供只读预览入口与确认弹窗共用）。
 // 内容全部来自后端 previews.rows / note / cost，前端不推算任何数值。
 string PreviewLines(Newtonsoft.Json.Linq.JObject p,out string costLine){
  costLine="";
  if(p==null)return "";
  var rows=p["rows"] as Newtonsoft.Json.Linq.JArray;
  if(rows==null||rows.Count==0)return "";
  var sb=new System.Text.StringBuilder();
  int pb=PreviewPower(p,false),pa=PreviewPower(p,true);
  foreach(var r in rows){
   string label=(string)r["label"]??"";
   int before=(int?)r["before"]??0,after=(int?)r["after"]??0,delta=(int?)r["delta"]??0;
   sb.Append(label+"  "+before+" → "+after+"  （"+(delta>0?"+":"")+delta+"）\n");
  }
  sb.Append("战力  "+pb.ToString("N0")+" → "+pa.ToString("N0")+"  （"+(pa-pb>0?"+":"")+(pa-pb)+"）");
  var cost=p["cost"] as Newtonsoft.Json.Linq.JObject;
  if(cost!=null)foreach(var kv in cost)costLine+=(costLine!=""?" · ":"")+kv.Key+" "+kv.Value;
  return sb.ToString();
 }
 Vector2 equipmentConfirmScroll;
 void DrawEquipmentFillBill(JArray slots,string attack){
  Fill(new Rect(282,167,636,40),new Color(.86f,.92f,.98f));
  Type(new Rect(298,167,312,40),"空槽与装备",18,navy,TextAnchor.MiddleLeft);
  Type(new Rect(624,167,83,40),"生命",17,navy);
  Type(new Rect(718,167,90,40),attack,17,navy);
  Type(new Rect(812,167,90,40),"防御",17,navy);
  for(int i=0;i<slots.Count;i++){
   var row=slots[i];var b=row["bonuses"];string slot=(string)row["slot"];float y=213+i*48;
   Fill(new Rect(282,y,636,45),i%2==0?new Color(.92f,.95f,.98f):new Color(.98f,.97f,.94f));
   Type(new Rect(298,y,312,45),EquipmentSlotName(slot)+(slot.EndsWith("2")?" 2":" 1")+" · "+row["name"],18,navy,TextAnchor.MiddleLeft);
   Type(new Rect(624,y,83,45),"+"+b["max_hp"],18,navy);
   Type(new Rect(718,y,90,45),"+"+b["attack"],18,navy);
   Type(new Rect(812,y,90,45),"+"+b["defense"],18,navy);
  }
  Type(new Rect(292,534,616,55),"共 "+slots.Count+" 件 · 使用仓库空闲装备 · 已穿装备保留",18,navy);
 }
 void DrawEquipmentConfirmDialog(){
  if(equipmentConfirm==null)return;
  if(DrawSkillUpgradeConfirmation())return;
  if(DrawEquipmentCraftConfirmation())return;
  if(DrawGrowthPageConfirmation())return;
  var e=Event.current;
  if(e.type==EventType.KeyDown&&BackShortcut(e)&&!busy){equipmentConfirm=null;e.Use();return;}
  bool outer=GUI.enabled;GUI.enabled=!busy;
  var pv=EquipmentPreview();
  string heading=(equipmentConfirmOp=="tenPull"||equipmentConfirmOp=="singlePull")?"召唤确认":equipmentConfirmOp=="claimMission"?"领取奖励":equipmentConfirmOp=="equipmentRankUp"?"RANK 晋升确认":equipmentConfirmOp=="blossom"?"才能开花确认":equipmentConfirmOp=="unlockUnique"?"专属装备解锁":equipmentConfirmOp=="upgradeUnique"?"专属装备强化":equipmentConfirmOp=="upgradeUniqueSP"?"专武 SP 强化确认":"成长确认";
  var character=equipmentCharacters?.ElementAtOrDefault(equipmentCharacter);
  var fill=equipmentConfirmOp=="equipmentFillEmpty"&&character!=null?equipmentFillPreviews?[character.character_id] as JArray:null;
  if(fill?.Count>0)heading="一键装备确认";
  Fill(new Rect(0,0,1200,800),new Color(.025f,.045f,.09f,.68f));
  Sheet(new Rect(260,85,680,630),paper);
  Fill(new Rect(268,93,664,57),sky);Type(new Rect(280,98,640,47),heading,27,Color.white);
  if(fill?.Count>0)DrawEquipmentFillBill(fill,CharacterAttackLabel(character));
  else DrawEquipmentConfirmBody(pv);
  Fill(new Rect(282,621,636,1),new Color(.72f,.79f,.86f));
  if(Tile(new Rect(300,640,260,54),"取消"))equipmentConfirm=null;
  if(Tile(new Rect(640,640,260,54),"确认",true)){equipmentConfirm=null;EquipmentCommand(equipmentConfirmOp,equipmentConfirmItem,equipmentConfirmSlot);equipmentSlotSelect=-1;}
  GUI.enabled=outer;
 }
 void DrawEquipmentConfirmBody(JObject pv){
  int count=(pv?["rows"] as JArray)?.Count??0;
  float contentHeight=pv!=null?470+count*26:320;
  equipmentConfirmScroll=GUI.BeginScrollView(new Rect(280,168,640,440),equipmentConfirmScroll,new Rect(280,0,620,Mathf.Max(435,contentHeight)));
  inRecordList=true;
  float y=8;
  if(pv!=null){
   Type(new Rect(300,y,590,30),(string)pv["note"]??"成长前后对比",18,navy);y+=38;
   DrawPreviewRows(pv,y);y+=56+count*26;
   string costText="";var cost=pv["cost"] as JObject;
   if(cost!=null)foreach(var kv in cost)costText+=(costText!=""?" · ":"")+kv.Key+" "+kv.Value;
   Type(new Rect(300,y,590,42),"本次消耗："+(costText!=""?costText:"请查看下方操作说明"),17,sky);y+=48;
  }
  Type(new Rect(300,y,590,160),equipmentConfirm,18,navy,TextAnchor.UpperLeft);y+=168;
  if(equipmentConfirmOp=="singlePull")Type(new Rect(300,y,590,42),"当前持有：冒险扭蛋机会 "+((int?)equipmentActivities?["recruit"]?["tickets"]??0)+" 次",17,sky);
  else if(equipmentConfirmOp!="claimMission")Type(new Rect(300,y,590,42),"当前持有：记忆碎片 "+equipmentMemoryShards+" · 原石 "+MaterialCount("属性原石")+" · 晶石 "+MaterialCount("远征强化晶石"),15,sky);
  inRecordList=false;GUI.EndScrollView();
 }
 void EquipmentCommand(string op,string item=null,string slot=null){
  if(busy||pendingEquipmentCommand!=null)return;
  var body=Op(op);body["item_id"]=item;body["slot"]=slot;body["character_id"]=equipmentCharacters[equipmentCharacter].character_id;
  body["revision"]=equipmentRevision;body["request_id"]="equipment."+Guid.NewGuid().ToString("N");
  pendingEquipmentCommand=body;ArmGrowthReceipt((string)body["character_id"]);ArmPower();StartCoroutine(SendEquipmentCommand());
 }
 IEnumerator SendEquipmentCommand(){
  if(busy||pendingEquipmentCommand==null)yield break;
  string note=PowerOperationName(pendingEquipmentCommand);
  string op=(string)pendingEquipmentCommand["op"];
  string item=(string)pendingEquipmentCommand["item_id"];
  int target=Array.FindIndex(equipmentCharacters,c=>c.character_id==(string)pendingEquipmentCommand["character_id"]);
  if(target>=0)equipmentCharacter=target;
  busy=true;notice="";equipmentActionFailure=null;equipmentRequestRejected=false;bool received=false;
  yield return Fetch("studyAdventure",pendingEquipmentCommand,j=>{
   ReadEquipment(j);received=true;
   var receipt=j["mission_claim"];
   if(op=="claimMission"&&receipt!=null){
    int count=(receipt["names"] as JArray)?.Count??0;
    var rewards=receipt["rewards"];
    missionClaimMessage=count==0?"任务奖励已领取":"已领取 "+count+" 项 · 记忆 +"+rewards?["shards"]+" · 原石 +"+rewards?["stones"]+" · 晶石 +"+rewards?["crystals"];
   }
  },code=>equipmentRequestRejected=code==409);
  if(notice==""&&received){
   pendingEquipmentCommand=null;
   if((op=="equipmentCraft"||op=="equipmentForge")&&equipmentPageOverlay==2&&recipeReturnOverlay==0&&equipmentRecipePath.Count==1&&equipmentRecipePath[0]==item)recipeCreatedItem=item;
   if(op=="equipmentEquip"||op=="equipmentFillEmpty"||op=="equipmentRankUp"||op=="equipmentUnequip"){
    if(op=="equipmentEquip"&&recipeCreatedItem==item){recipeCreatedItem=null;equipmentPageOverlay=0;}
    SelectEquipmentPageSlot(equipmentPageSlot);
   }
   CommitPower(note);CommitGrowthReceipt(op);
  }
  else if(notice=="")notice="未收到成长结果，请重试原操作。";
  if(!received||notice!="")equipmentActionFailure=note+"："+notice;
  busy=false;
 }
 IEnumerator RefreshRejectedEquipment(){
  yield return LoadEquipmentInventory();
  if(notice==""){
   pendingEquipmentCommand=null;
   equipmentRequestRejected=false;
   equipmentActionFailure=null;
   SelectEquipmentPageSlot(equipmentPageSlot);
  }else equipmentActionFailure="刷新失败："+notice;
 }
 string PowerOperationName(JObject body){
  if(body==null)return "装备成长";
  switch((string)body["op"]){
   case "equipmentEquip":return "穿戴装备";
   case "equipmentUnequip":return "卸下装备";
   case "equipmentFillEmpty":return "一键装备";
   case "equipmentForge":return "碎片锻造";
   case "equipmentCraft":return "装备合成";
   case "equipmentRankUp":return "RANK 晋升";
   case "equipmentSkillUp":return "技能强化";
   case "equipmentUpgrade":return "装备强化";
   case "equipmentBatchUpgrade":return "批量强化";
   case "blossom":return "才能开花";
   case "unlockUnique":return "专属解锁";
   case "upgradeUnique":return "专武强化";
   case "upgradeUniqueSP":return "专武SP强化";
   case "singlePull":return "冒险单抽";
   case "tenPull":return "召唤升星";
   default:return "装备成长";
  }
 }
 void DrawEquipmentInventory(){
  if(recruitPresentationOpen){DrawRecruitPresentation();return;}
  if(!equipmentLedgerPage&&!equipmentActivityPage){DrawEquipmentPage();return;}
  if(Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)&&!busy){if(equipmentInfo!=null)equipmentInfo=null;else if(equipmentConfirm!=null)equipmentConfirm=null;else if(equipmentSPOpen)equipmentSPOpen=false;else equipmentOpen=false;Event.current.Use();return;}
  Sheet(new Rect(25,25,1150,750),paper);TopGlowFill(new Rect(27,27,1146,28));Fill(new Rect(33,33,1134,51),sky);TopGlowFill(new Rect(35,35,1130,22));Type(new Rect(33,33,1134,51),"角色成长 · 装备 / Rank / 技能",27,Color.white);
  if(equipmentItems==null||equipmentCharacters==null||equipmentCharacters.Length==0){
   Type(new Rect(100,240,1000,80),busy?"正在读取装备…":notice,22,navy);
   if(Tile(new Rect(450,620,300,50),"返回",false,!busy))equipmentOpen=false;return;
  }
  if(equipmentSPOpen){DrawUniqueSP();return;}
  if(equipmentActivityPage){DrawRecruitLobby();return;}
  bool previousEnabled=GUI.enabled;GUI.enabled=previousEnabled&&!busy&&equipmentConfirm==null&&equipmentInfo==null;
  for(int i=0;i<equipmentCharacters.Length;i++)if(Tile(new Rect(44+i*158,95,151,42),Skins[IdentityIndex(equipmentCharacters[i].character_id)].name,i==equipmentCharacter))equipmentCharacter=i;
  var character=equipmentCharacters[equipmentCharacter];var g=equipmentGrowth?[character.character_id];int rank=(int?)g?["rank"]??1;
  // Use the same frozen-backend projection as roster, detail and formation.
  // Recomputing growth here omitted EX passives while power already included them.
  var combat=character.combat_stats??character.stats;
  var bonus=new EquipmentStats {max_hp=combat.max_hp-character.stats.max_hp,
   attack=combat.attack-character.stats.attack,defense=combat.defense-character.stats.defense};
  int power=character.power;
  Type(new Rect(47,141,190,34),"战力 "+power.ToString("N0"),22,new Color(.88f,.62f,.12f),TextAnchor.MiddleLeft);
  Type(new Rect(240,141,910,34),"RANK "+rank+"    出战：生命 "+(character.stats.max_hp+bonus.max_hp)+"（+"+bonus.max_hp+"）   攻击 "+(character.stats.attack+bonus.attack)+"（+"+bonus.attack+"）   防御 "+(character.stats.defense+bonus.defense)+"（+"+bonus.defense+"）",21,navy,TextAnchor.MiddleLeft);
  bool canChange=!busy&&pendingEquipmentCommand==null;
  string[] slots={"weapon","armor","accessory","weapon2","armor2","accessory2"};
  for(int i=0;i<6;i++){
   int col=i/3,rowIndex=i%3;
   float x=col==0?47:863,y=182+rowIndex*52;var loadout=equipmentLoadouts.FirstOrDefault(v=>v.character_id==character.character_id&&v.slot==slots[i]);
   var item=loadout==null?null:equipmentItems.First(v=>v.item_id==loadout.item_id);
   // 品级色框：空槽灰、铜1/银2/金3，对齐日服装备稀有度色边
   Color frame=item==null?new Color(.72f,.76f,.81f):item.rank>=3?new Color(.95f,.76f,.28f):item.rank==2?new Color(.76f,.83f,.90f):new Color(.82f,.58f,.35f);
   Sheet(new Rect(x,y,290,48),ivory);
   Fill(new Rect(x,y,6,48),frame);
   Type(new Rect(x+13,y+2,180,44),EquipmentSlotName(slots[i])+" "+(col+1)+" · "+(item?.name??"空位"),16,item==null?new Color(.5f,.56f,.63f):navy);
   if(item!=null)Type(new Rect(x+184,y+15,36,18),"品"+item.rank,13,frame,TextAnchor.MiddleCenter);
   if(Tile(new Rect(x+226,y+6,58,36),"卸下",false,canChange&&loadout!=null))EquipmentCommand("equipmentUnequip",null,slots[i]);
  }
  // 中央角色立绘：6 槽左右环绕，对齐日服「装備」页槽位环绕立绘的排版
  DrawCultureCard(new Rect(352,178,500,166),IdentityIndex(character.character_id));
  bool allOff=!equipmentGrowthPage&&!equipmentLedgerPage&&!equipmentBlossomPage&&!equipmentActivityPage;
  if(Tile(new Rect(47,342,170,40),"装备与合成",allOff))SetEquipmentSection(0);
  if(Tile(new Rect(227,342,170,40),"Rank 与技能",equipmentGrowthPage))SetEquipmentSection(1);
  if(Tile(new Rect(407,342,170,40),"材料账本",equipmentLedgerPage)){equipmentLedgerPage=true;equipmentGrowthPage=false;equipmentBlossomPage=false;equipmentActivityPage=false;}
  if(Tile(new Rect(587,342,170,40),"开花 / 专武",equipmentBlossomPage))SetEquipmentSection(2);
  if(Tile(new Rect(767,342,170,40),"旅团活动",equipmentActivityPage)){equipmentActivityPage=true;equipmentGrowthPage=false;equipmentLedgerPage=false;equipmentBlossomPage=false;}
  if(equipmentBlossomPage){
   // 开花页自带碎片/晶石持有量，顶部材料状态行让位给「入手途径」入口，避免与第 4 页签重叠。
   if(Tile(new Rect(945,342,198,40),"碎片入手途径",false,true)){
    equipmentInfoTitle="角色记忆碎片 · 入手途径";
    equipmentInfo="普通关卡：战斗胜利后按既有确定性掉落结算，每场 3~6 个。\n\n远征：开启宝箱时随机获得 10 / 20 / 30 个，随结算写入存档。\n\n永久商店：远征金币 300 兑换 10 个（需先结束远征）。\n\n以上均为真实产出，不生成任何测试数值。";}
  }
  // 原顶部材料状态行已移除：它与第 4 页签「开花 / 专武」相撞，且
  // Rank 清单 / 装备锻造按钮 / 开花页 / 材料账本均已就地显示真实材料数值，无需重复。
  if(equipmentActivityPage)DrawActivities(character,canChange);
  else if(equipmentBlossomPage)DrawBlossom(character,g,canChange);
  else if(equipmentLedgerPage)DrawEquipmentLedger();
  else if(equipmentGrowthPage)DrawEquipmentGrowth(character,g,rank,canChange);
  else {
   string[] filters={"全部","武器","防具","饰品"},types={"","weapon","armor","accessory"};
   // 筛选行原本与上方页签行（342..382）重叠 27px，页签文字会被盖住；这里整体下移到页签之下。
   if(Tile(new Rect(47,386,180,39),"类型："+filters[equipmentFilter])){equipmentFilter=(equipmentFilter+1)%4;equipmentScroll=Vector2.zero;}
   if(Tile(new Rect(240,386,317,39),equipmentAvailableOnly?"仅看空闲装备":"显示全部库存")){equipmentAvailableOnly=!equipmentAvailableOnly;equipmentScroll=Vector2.zero;}
   var visible=equipmentItems.Select((item,index)=>new{item,index}).Where(x=>(equipmentFilter==0||x.item.slot==types[equipmentFilter])&&(!equipmentAvailableOnly||x.item.available>0)).ToArray();
   equipmentScroll=GUI.BeginScrollView(new Rect(47,431,510,186),equipmentScroll,new Rect(0,0,485,Mathf.Max(205,visible.Length*52)));
   inRecordList=true;
   for(int i=0;i<visible.Length;i++){
    var item=visible[i].item;int index=visible[i].index;
    // 蓝图 §6：稀有度色框（金/银/铜）+ 品级角标 + 已穿戴角色标记，不再是纯文字行。
    Color frame=item.rank>=3?new Color(.95f,.76f,.28f):item.rank==2?new Color(.76f,.83f,.90f):new Color(.82f,.58f,.35f);
    var row=new Rect(8,i*52,475,48);
    if(Tile(row,item.name+"  ·  可用 "+item.available+" / 持有 "+item.owned,index==equipmentSelection))equipmentSelection=index;
    Fill(new Rect(1,i*52+6,5,36),frame);
    var tierRect=new Rect(row.x+8,i*52+10,52,26);
    Fill(tierRect,new Color(frame.r,frame.g,frame.b,.92f));
    Type(tierRect,item.rank>=3?"金 R3":item.rank==2?"银 R2":"铜 R"+item.rank,12,item.rank==2?navy:Color.white);
    // A2：强化等级角标只显示后端真实等级，未强化（Lv.1）不贴角标。
    if(item.level>1){
     var lvRect=new Rect(row.x+64,i*52+10,54,26);
     Fill(lvRect,new Color(.30f,.58f,.84f,.92f));
     Type(lvRect,"强化 Lv."+item.level,11,Color.white);
    }
    int wornBy=equipmentLoadouts==null?0:equipmentLoadouts.Count(x=>x.item_id==item.item_id);
    if(wornBy>0){
     var wornRect=new Rect(row.xMax-96,i*52+10,88,26);
     Fill(wornRect,new Color(.22f,.48f,.76f,.92f));
     Type(wornRect,"已穿戴 "+wornBy,12,Color.white);
    }
    // 已穿戴装备加角色头像角标：只标数量，避免文字过长挤压名称。
    if(index==equipmentSelection)Fill(new Rect(row.x,i*52+46,row.width,2),gold);
   }
   if(visible.Length==0)Type(new Rect(15,30,450,100),"暂无符合条件的装备。\n可切换筛选，或通过关卡掉落、锻造获得。",21,navy);
   inRecordList=false;
   GUI.EndScrollView();
   var selected=equipmentItems[Mathf.Clamp(equipmentSelection,0,equipmentItems.Length-1)];
   Sheet(new Rect(578,386,565,252),ivory);Type(new Rect(593,387,340,38),selected.name+" · 品级 "+selected.rank,24,navy);
   // A2：真实强化等级（后端 equipment_upgrade.level）；未强化显示 Lv.1。
   Type(new Rect(933,389,196,32),"强化 Lv."+selected.level+" / "+selected.upgrade_max,17,sky,TextAnchor.MiddleRight);
   Type(new Rect(593,427,530,30),"生命 "+selected.bonuses.max_hp+" · "+CharacterAttackLabel(character)+" "+selected.bonuses.attack+" · 防御 "+selected.bonuses.defense,15,sky);
   for(int i=0;i<2;i++)if(Tile(new Rect(596+i*266,463,251,38),"装备到"+EquipmentSlotName(selected.slot)+(i+1),true,canChange&&selected.available>0)){
    string target=selected.slot+(i==0?"":"2");var old=equipmentLoadouts.FirstOrDefault(x=>x.character_id==character.character_id&&x.slot==target);
    AskEquipmentPageEquip(selected,target,old);
   }
   var material=equipmentItems.FirstOrDefault(x=>x.item_id==selected.material);
   // A2：单件强化 + 批量强化。消耗与属性差值全部读后端真实预览，前端不推算。
   var upPrev=equipmentUpgradePreviews?[selected.item_id] as Newtonsoft.Json.Linq.JObject;
   int upCost=0;
   if(upPrev!=null){var upCostObj=upPrev["cost"] as Newtonsoft.Json.Linq.JObject;if(upCostObj!=null)foreach(var kv in upCostObj)upCost=(int?)kv.Value??0;}
   bool canUpgrade=canChange&&upPrev!=null&&selected.owned>0&&selected.level<selected.upgrade_max&&MaterialCount("远征强化晶石")>=upCost;
   if(Tile(new Rect(596,507,251,38),"强化 +1 · "+upCost+" 晶石",true,canUpgrade))
    AskEquipment("消耗远征强化晶石 "+upCost+"，「"+selected.name+"」强化 Lv."+selected.level+" → Lv."+(selected.level+1)+"。\n属性按后端真实加成提升，下一场战斗生效。\n⚠ 不可撤销，请确认后再执行。","equipmentUpgrade",selected.item_id);
   var batchPrev=EquipmentPreviewFor("equipmentBatchUpgrade");
   int batchCost=0;string batchCostText="后端未返回消耗数据";
   if(batchPrev!=null){var bc=batchPrev["cost"] as Newtonsoft.Json.Linq.JObject;if(bc!=null)foreach(var kv in bc){batchCost=(int?)kv.Value??0;batchCostText=kv.Key+" "+kv.Value;}}
   bool canBatch=canChange&&batchPrev!=null&&MaterialCount("远征强化晶石")>=batchCost;
   if(Tile(new Rect(862,507,251,38),"批量强化",true,canBatch))
    AskEquipment("对当前角色已穿戴的全部装备各强化 1 级。\n消耗："+batchCostText+"（持有 "+MaterialCount("远征强化晶石")+"）。\n先预览再确认；材料不足时整单不执行，不会半扣。","equipmentBatchUpgrade");
   if(Tile(new Rect(596,596,262,32),material==null?"获取途径 · 查看":material.name+" × "+selected.cost+"（空闲 "+material.available+"）",false,material!=null)){equipmentSelection=Array.FindIndex(equipmentItems,x=>x.item_id==material.item_id);equipmentFilter=0;equipmentAvailableOnly=false;equipmentScroll=Vector2.zero;}
   int shards=selected.rank==1?10:selected.rank==2?30:90;
   int haveShards=MaterialCount("装备合成碎片");
   bool canForge=canChange&&haveShards>=shards;
   if(Tile(new Rect(596,549,251,42),"碎片锻造 · "+shards,true,canForge))AskEquipment("消耗装备合成碎片 "+shards+"，获得「"+selected.name+"」×1。", "equipmentForge",selected.item_id);
   bool canCraft=canChange&&material!=null&&material.available>=selected.cost;
   if(Tile(new Rect(862,549,251,42),"装备合成",false,canCraft))AskEquipment("消耗 "+material.name+" ×"+selected.cost+"，获得「"+selected.name+"」×1。已穿戴装备不会被消耗。","equipmentCraft",selected.item_id);
   // 蓝图 §6 / §13：禁用按钮的具体缺口见下方底部状态行（红字）。
   if(Tile(new Rect(866,596,260,32),"适用角色与来源",false,true)){
    equipmentInfoTitle="适用角色与来源";
    string[] targets=equipmentCharacters.Select(ch=>{
     int filled=equipmentLoadouts.Count(load=>load.character_id==ch.character_id&&(load.slot==selected.slot||load.slot==selected.slot+"2"));
     string space=filled==2?"可替换":(2-filled)+" 个空槽";
     return heroNames[IdentityIndex(ch.character_id)]+" · "+space+" · "+CharacterAttackLabel(ch)+" +"+selected.bonuses.attack;
    }).ToArray();
    equipmentInfo="可用于所有已招募角色的"+EquipmentSlotName(selected.slot)+" 1/2。空闲库存 "+selected.available+" 件。\n"+string.Join("\n",targets)+"\n\n"+EquipmentSourceText(selected);
   }
  }
  // 缺材料时把具体缺口显示在底部状态行（红字），避免与「获取途径」按钮抢版面。
  string shortageHint="";
  if(!equipmentActivityPage&&!equipmentBlossomPage&&!equipmentGrowthPage&&!equipmentLedgerPage&&equipmentItems!=null&&equipmentItems.Length>0&&equipmentMaterials!=null){
   var sel=equipmentItems[Mathf.Clamp(equipmentSelection,0,equipmentItems.Length-1)];
   int need=sel.rank==1?10:sel.rank==2?30:90,have=MaterialCount("装备合成碎片");
   var mat=equipmentItems.FirstOrDefault(x=>x.item_id==sel.material);
   if(have<need)shortageHint="碎片锻造不可用：缺少装备合成碎片 "+(need-have)+"（持有 "+have+" / 需要 "+need+"）";
   else if(mat!=null&&mat.available<sel.cost)shortageHint="装备合成不可用：缺少 "+mat.name+" ×"+(sel.cost-mat.available);
  }
  string status=notice!=""?notice:shortageHint!=""?shortageHint:equipmentBattlePinned?"已有战斗使用入场时固定的装备、Rank与技能；这里的改动只影响新战斗。":"装备、Rank和技能加成在下一场战斗生效；学习与 UB 蓄力规则保持不变。";
  Type(new Rect(50,640,1090,40),status,17,notice!=""||shortageHint!=""?rose:sky);
  if(pendingEquipmentCommand==null&&Tile(new Rect(400,314,430,28),"一键装备（填满空槽）",true,canChange))AskEquipment("只填当前角色的空槽，优先高品级空闲装备；不替换已穿戴装备，不占用其他角色装备。","equipmentFillEmpty");
  if(pendingEquipmentCommand!=null){
   if(Tile(new Rect(50,692,255,48),"重试原操作",true,!busy))StartCoroutine(SendEquipmentCommand());
   if(Tile(new Rect(320,692,255,48),"刷新装备",false,!busy)){pendingEquipmentCommand=null;StartCoroutine(LoadEquipmentInventory());}
  }
  if(Tile(new Rect(860,692,260,48),"返回",false,!busy))equipmentOpen=false;
  GUI.enabled=previousEnabled;
  // 确认框由 OnGUI 末尾统一绘制，避免与角色详情页重复渲染导致按钮双触发。
  if(equipmentInfo!=null){
   Fill(new Rect(0,0,1200,800),new Color(0,0,0,.65f));Sheet(new Rect(240,165,720,440),paper);
   Type(new Rect(270,183,660,52),equipmentInfoTitle??"装备获取途径",28,navy);
   Type(new Rect(290,255,620,225),equipmentInfo,20,navy,TextAnchor.UpperLeft);
   if(Tile(new Rect(290,500,300,56),"前往冒险关卡",true,!busy)){equipmentInfo=null;equipmentOpen=false;labyrinthOpen=false;Visit("冒险");}
   if(Tile(new Rect(640,500,250,56),"关闭"))equipmentInfo=null;
  }
 }
 void DrawEquipmentGrowth(EquipmentCharacter character,JToken g,int rank,bool canChange){
  var worn=equipmentLoadouts.Where(x=>x.character_id==character.character_id).ToArray();
  bool condRank=rank<4,condSlots=EquipmentSlotKeys.All(slot=>worn.Any(x=>x.slot==slot));
  bool ready=condRank&&condSlots;
  Sheet(new Rect(47,390,510,227),ivory);Type(new Rect(62,400,480,40),"RANK "+rank+" → "+(rank<4?(rank+1).ToString():"MAX"),27,navy);
  // 5.5 改造：集齐六件即升，不再额外收取属性原石；清单减为 3 项条件 + 一条规则说明。
  string[] checks={
   condRank?"✓ 当前 Rank "+rank+" 未达上限 4":"✓ 已达本版最高 Rank 4",
   condRank?(condSlots?"✓ ":"✗ ")+"六槽已装满 "+worn.Length+" / 6":"✓ 本版 Rank 晋升流程已完成",
   condRank?"· 无装备品级门槛":"· 已开放技能可强化至 Lv.20"};
  bool[] oks={true,!condRank||condSlots,true};
  for(int i=0;i<checks.Length;i++)
   Type(new Rect(70,444+i*30,465,28),checks[i],17,oks[i]?new Color(.18f,.52f,.32f):rose,TextAnchor.MiddleLeft);
  Type(new Rect(70,534,465,26),condRank?"· 集齐六件即升，不再额外消耗属性原石":"· 可继续穿戴装备、强化技能与培养专武",15,sky,TextAnchor.MiddleLeft);
  var retained=new EquipmentStats();foreach(var row in worn){var stats=equipmentItems.First(x=>x.item_id==row.item_id).bonuses;retained.max_hp+=stats.max_hp;retained.attack+=stats.attack;retained.defense+=stats.defense;}
  if(Tile(new Rect(90,575,420,42),rank>=4?"已达本版最高 Rank":"晋升 Rank",true,canChange&&ready))
   AskEquipment("消耗当前六件装备，Rank "+rank+" → "+(rank+1)+"。\n永久保留："+StatText(retained)
    +"\n技能上限 "+(rank*5)+" → "+((rank+1)*5)+"。\n晋升额外获得成长属性；六槽清空后可再次穿戴。\n⚠ 不可撤销，请确认后再执行。","equipmentRankUp");
  string[] keys={"ub","skill1","skill2","ex"},tags={"UB","技能1","技能2","EX"},
   names={BurstTitles[Mathf.Clamp(IdentityIndex(character.character_id),0,BurstTitles.Length-1)],
          character.skill_names?[0]??"自动技能 1",character.skill_names?[1]??"自动技能 2",(string)g?["ex_skill"]?["name"]??"EX 被动"};
  // 四类技能（对齐日服 UB/技能1/技能2/EX）：行距压到 56 以在 227px 内容区容纳 4 行。
  for(int i=0;i<4;i++){
   string key=keys[i];int level=(int?)g?["skills"]?[key]??1;float y=390+i*56;
   Sheet(new Rect(578,y,565,52),ivory);
   // 同名技能（如 UB 与自动技能都叫「公主斩击」）靠角色标签区分，不改后端技能名。
   var tagRect=new Rect(592,y+5,54,20);
   Fill(tagRect,i==0?new Color(.60f,.45f,.16f):i==3?new Color(.42f,.36f,.72f):new Color(.22f,.48f,.76f));
   Type(tagRect,tags[i],12,Color.white);
   var nameRect=new Rect(654,y+2,276,24);
   Type(nameRect,names[i]+"  Lv."+level+" / "+rank*5,15,navy);
   if(key=="ex"){
    var passive=g?["ex_skill"] as JObject;
    var nextPassive=g?["ex_skill_next"] as JObject;
    bool capped=level>=rank*5;
    int crystalOwned=MaterialCount("远征强化晶石"),crystalCost=level*5;
    bool lacksCrystal=crystalOwned<crystalCost;
    string label=(string)passive?["label"]??"属性";
    int amount=(int?)passive?["amount"]??0,nextAmount=(int?)nextPassive?["amount"]??amount;
    string line=passive==null?"效果尚未配置 · 不消耗材料":capped?"开战"+label+" +"+amount+" · 已达当前上限":"开战"+label+" +"+amount+" → +"+nextAmount+" · 晶石 "+level*5;
    if(passive!=null&&!capped)line="开战"+label+" +"+amount+" → +"+nextAmount+" · 晶石 "+crystalOwned+" / "+crystalCost;
    Type(new Rect(592,y+27,330,22),line,13,!capped&&lacksCrystal?rose:sky,TextAnchor.MiddleLeft);
    if(Tile(new Rect(932,y+8,190,36),passive==null?"暂未开放":capped?"已达上限":lacksCrystal?"晶石不足":"强化",true,canChange&&passive!=null&&nextPassive!=null&&!capped&&!lacksCrystal))
     AskEquipment("消耗 "+level*5+" 远征强化晶石，"+names[i]+" Lv."+level+" → Lv."+(level+1)+"。\n开战"+label+"加成 +"+amount+" → +"+nextAmount+"。\n下一场战斗生效；当前战斗继续使用入场时的属性。\n不改变四卡评分、技能顺序或 UB 蓄力规则。","equipmentSkillUp",null,key);
    if(canChange&&UiButton(nameRect,GUIContent.none,GUIStyle.none)){
     equipmentInfoTitle=names[i]+" · EX 被动";
     equipmentInfo=passive==null?"此角色的 EX 效果尚未配置，本页不会消耗材料。":"当前 Lv."+level+" / 上限 "+rank*5+"。\n\n"+(string)passive["description"]+"。\n开战属性已计入角色属性和战力预览；每场只应用一次。\n\n"+(nextPassive!=null?"下一级："+(string)nextPassive["description"]+"。\n消耗远征强化晶石 "+level*5+" 个（持有 "+MaterialCount("远征强化晶石")+" 个）。":"已达当前 Rank 上限。"+ (rank<4?"晋升 Rank 后可继续强化。":"已达本版最高等级。"))+"\n\n学习版原创被动随角色开放，上限为 Rank × 5。\n已投入等级保留；不追溯修改进行中的战斗。";
    }
    continue;
   }
   // 5.4：点击技能名查看完整说明，数值全部来自真实等级/上限/材料持有量。
   // T4：补充后端真实技能效果类型与回合序列，并给出「下一级 +X」的具体数值。
   if(canChange&&UiButton(nameRect,GUIContent.none,GUIStyle.none)){
    int cap=rank*5;
    string effectLabel=key=="skill2"?"对当前目标追加伤害":SkillEffectLabel(character.skill_effect);
    if(key=="ub")effectLabel="对敌伤害"+(new[]{"heal","self_heal","party_shield","self_shield"}.Contains(character.skill_effect)?"，并附加"+SkillEffectLabel(character.skill_effect):"");
    string steps=SkillStepText(character.skill_steps,character.skill_names??new string[0]);
    int curPct=(level-1)*2,nextPct=level*2;
    var body=new System.Text.StringBuilder();
    body.Append("当前 Lv."+level+" / 上限 "+cap+"。\n\n");
    body.Append("技能效果："+effectLabel+"\n");
    if(key!="ub"&&steps!="")body.Append("普通行动循环："+steps+"\n");
    if(key=="ub")body.Append("UB 蓄积就绪后手动释放，完成四张词卡后执行。\n");
    body.Append("\n每提升 1 级技能效果 +2%，当前累计 +"+curPct+"%。\n");
    if(level<cap)body.Append("下一级 Lv."+(level+1)+"：累计 +"+nextPct+"%（本级 +2%）。\n");
    else if(rank<4)body.Append("已达 Rank "+rank+" 上限，晋升 Rank "+(rank+1)+" 后上限提高到 "+((rank+1)*5)+"。\n");
    else body.Append("已达本版最高技能等级 Lv.20，暂无后续晋升。\n");
    if(level<cap)body.Append("\n下一级消耗 远征强化晶石 "+(level*5)+" 个（持有 "+MaterialCount("远征强化晶石")+" 个）。");
    equipmentInfoTitle=names[i]+" · 技能说明";
    equipmentInfo=body.ToString();
   }
   bool atCap=level>=rank*5;
   // T4：把「下级 +2%」写成真实累计值「下级 +N%（累计 +M%）」，数值由当前等级推导。
   string nextLine=atCap
    ?(rank>=4?"已达本版最高等级 Lv.20":"已达 Rank "+rank+" 上限，需晋升 Rank "+(rank+1))
    :"下级 +2%（累计 +"+(level*2)+"%）· 强化晶石 "+level*5;
   Type(new Rect(592,y+27,330,22),nextLine,13,atCap?rose:sky,TextAnchor.MiddleLeft);
   if(atCap){if(Tile(new Rect(932,y+8,190,36),rank>=4?"已达上限":"查看晋升",false,canChange&&rank<4)){equipmentInfoTitle="技能晋升指引";equipmentInfo="技能「"+names[i]+"」已达 Rank "+rank+" 上限 Lv."+level+"。\n\n晋升到 Rank "+(rank+1)+" 后，技能上限提高到 "+((rank+1)*5)+"。\n\n晋升条件：穿齐六槽装备，无品级门槛；晋升消耗六件装备，属性永久保留，不额外消耗原石。\n当前已装 "+worn.Length+" / 6。";}}
   else if(Tile(new Rect(932,y+8,190,36),"强化",true,canChange&&MaterialCount("远征强化晶石")>=level*5))AskEquipment("消耗 "+level*5+" 强化晶石，"+names[i]+" 升到 Lv."+(level+1)+"。不会改变技能触发顺序或学习要求。","equipmentSkillUp",null,key);
  }
 }
 // 才能开花 / 专属装备（5.2、5.3）。所有数值均来自后端真实字段与真实材料持有量，
 // 碎片不足时只显示差额，不生成任何占位数值。
 void DrawBlossom(EquipmentCharacter character,JToken g,bool canChange){
  // JSON null 在 Newtonsoft 里是 JValue.Null（不是 C# null），直接对 JToken 取子值会抛
  // InvalidOperationException。统一 as JObject 做类型安全判空。
  var gj=g as JObject;
  int star=(int?)gj?["star"]??1,max=(int?)gj?["star_max"]??6,cost=(int?)gj?["blossom_cost"]??0;
  int invested=(int?)gj?["invested"]??0;
  var ud=gj?["unique_definition"] as JObject;
  var u=gj?["unique"] as JObject;
  var unlock=gj?["unique_unlock"] as JObject;
  Sheet(new Rect(47,390,510,227),ivory);
  Type(new Rect(62,398,480,38),"才能开花    ★"+star+" / ★"+max,25,navy);
  for(int i=0;i<max;i++)Type(new Rect(66+i*62,438,58,32),i<star?"★":"☆",28,i<star?gold:new Color(.72f,.76f,.82f));
  Type(new Rect(66,470,470,25),"持有记忆碎片 "+equipmentMemoryShards+"    本角色累计投入 "+invested,17,sky,TextAnchor.MiddleLeft);
  Type(new Rect(66,496,470,22),"每星：生命 +20 / 攻击 +3 / 防御 +2 · 下一场战斗生效",15,new Color(.42f,.5f,.6f),TextAnchor.MiddleLeft);
  bool canBlossom=canChange&&star<max&&equipmentMemoryShards>=cost;
  if(Tile(new Rect(90,522,420,40),star>=max?"已达满星 ★"+max:"才能开花 · 消耗 "+cost,true,canBlossom))
   AskEquipment("消耗角色记忆碎片 "+cost+" 个，★"+star+" → ★"+(star+1)+"。\n生命 +20 / 攻击 +3 / 防御 +2 永久生效。\n⚠ 不可撤销，请确认后再执行。","blossom");
  if(equipmentMemoryShards<cost&&star<max)Type(new Rect(66,565,470,22),"碎片不足：还需 "+(cost-equipmentMemoryShards)+" 个",15,rose,TextAnchor.MiddleLeft);
  // T5：只读预览入口。材料不足导致执行按钮禁用时，仍允许查看后端真实 before/after，
  // 满足「执行前先看到会变成什么」；本入口只读，不触发任何养成命令、不写存档。
  var bprev=EquipmentPreviewFor("blossom");
  if(bprev!=null&&star<max&&!canBlossom){
   string costLine;
   string lines=PreviewLines(bprev,out costLine);
   if(Tile(new Rect(66,588,470,28),"查看升级前后预览（只读）",false,true)){
    equipmentInfoTitle="才能开花 · 升级前后预览";
    equipmentInfo=(string)bprev["note"]+"\n\n"+lines
     +"\n\n消耗："+(costLine!=""?costLine:"后端未返回消耗数据")
     +"\n当前持有记忆碎片 "+equipmentMemoryShards+" / 需要 "+cost
     +"\n（材料不足时可先查看预览，攒够碎片后再执行）";
   }
  }

  Sheet(new Rect(578,390,565,227),ivory);
  string uname=(string)ud?["name"]??"专属装备";
  Fill(new Rect(592,402,34,30),gold);
  Type(new Rect(592,402,34,30),(string)ud?["glyph"]??"装",21,navy);
  Type(new Rect(636,398,346,38),"专武 · "+uname,25,navy);
  if(Tile(new Rect(985,400,145,34),(int?)u?["sp_level"]>0?"SP 已强化":"SP 强化",true))equipmentSPOpen=true;
  if(u==null){
   int needStar=(int?)unlock?["star"]??3,needShards=(int?)unlock?["shards"]??50,needStones=(int?)unlock?["stones"]??30;
   Type(new Rect(592,442,540,28),"尚未解锁 · 主属性 "+((string)ud?["kind"]=="magic"?"魔攻":"物攻"),18,sky,TextAnchor.MiddleLeft);
   bool[] oks={star>=needStar,equipmentMemoryShards>=needShards,MaterialCount("属性原石")>=needStones};
   string[] conds={
    (oks[0]?"✓ ":"✗ ")+"星级达到 ★"+needStar+"（当前 ★"+star+"）",
    (oks[1]?"✓ ":"✗ ")+"记忆碎片 "+equipmentMemoryShards+" / "+needShards,
    (oks[2]?"✓ ":"✗ ")+"属性原石 "+MaterialCount("属性原石")+" / "+needStones};
   for(int i=0;i<3;i++)Type(new Rect(596,476+i*30,530,26),conds[i],16,oks[i]?new Color(.18f,.52f,.32f):rose,TextAnchor.MiddleLeft);
   if(Tile(new Rect(700,562,320,42),"解锁专属装备",true,canChange&&oks.All(x=>x)))
    AskEquipment("消耗记忆碎片 "+needShards+"、属性原石 "+needStones+"，解锁「"+uname+"」。\n解锁后 Lv.1，主属性 +2，之后可用晶石与碎片强化。\n"+((string)EquipmentPreviewFor("unlockUnique")?["unique_skill_after"]?["description"]??""),"unlockUnique");
  }else{
   int lv=(int?)u["level"]??1,lvMax=(int?)gj?["unique_max_level"]??10;
   var nc=u["next_cost"] as JObject;int cc=(int?)nc?["crystal"]??0,cs=(int?)nc?["shards"]??0;
   var uniqueEffect=u["skill_effect"] as JObject;
   string uniqueDescription=(string)uniqueEffect?["description"]??"当前角色无专武技能增强";
   Type(new Rect(592,438,540,28),"Lv."+lv+" / "+lvMax+"    "+((string)ud?["kind"]=="magic"?"魔攻":"物攻")+" +"+((int?)u["bonuses"]?["attack"]??0),18,navy,TextAnchor.MiddleLeft);
   Type(new Rect(592,467,540,26),uniqueDescription,15,navy,TextAnchor.MiddleLeft);
   Type(new Rect(592,494,540,25),lv>=lvMax?"专武已达上限":"下一级：强化晶石 "+cc+" · 记忆碎片 "+cs,16,sky,TextAnchor.MiddleLeft);
   Type(new Rect(592,520,540,25),"当前持有：晶石 "+MaterialCount("远征强化晶石")+" · 碎片 "+equipmentMemoryShards,16,new Color(.42f,.5f,.6f),TextAnchor.MiddleLeft);
   bool canUp=canChange&&lv<lvMax&&MaterialCount("远征强化晶石")>=cc&&equipmentMemoryShards>=cs;
   if(Tile(new Rect(700,548,320,44),lv>=lvMax?"已达 Lv."+lvMax+" 上限":"强化专武 → Lv."+(lv+1),true,canUp))
    AskEquipment("消耗强化晶石 "+cc+"、记忆碎片 "+cs+"，专武 Lv."+lv+" → Lv."+(lv+1)+"。\n"+((string)ud?["kind"]=="magic"?"魔攻":"物攻")+" +2。\n"+uniqueDescription+"\n"+(uniqueEffect!=null?"技能1增强 +"+(int)uniqueEffect["bonus_percent"]+"% → +"+((int)uniqueEffect["bonus_percent"]+5)+"%；普通攻击与UB倍率不变。":""),"upgradeUnique");
  }
  // 入手途径入口放在页签行右侧（见 DrawEquipmentInventory），此处不再放按钮，
  // 避免与页面底部「下一场战斗生效」说明文字重叠。
 }
 // 旅团活动：每日任务（D04）+ 词卡招募十连（D07）。所有数值来自后端真实表。
 void DrawActivities(EquipmentCharacter character,bool canChange){
  var act=equipmentActivities;
  Sheet(new Rect(47,390,510,227),ivory);
  Type(new Rect(62,398,480,34),"今日任务 · 日本时间 12:00 重置",22,navy);
  var ms=act?["missions"]?["missions"] as Newtonsoft.Json.Linq.JArray;
  if(ms!=null)for(int i=0;i<ms.Count&&i<3;i++){
   var m=ms[i];float y=440+i*46;
   bool done=(bool?)m["done"]??false,claimed=(bool?)m["claimed"]??false;
   Sheet(new Rect(62,y,480,40),new Color(.96f,.98f,1f));
   Type(new Rect(70,y+4,286,32),(string)m["name"],16,navy,TextAnchor.MiddleLeft);
   Type(new Rect(360,y+4,92,32),claimed?"已领取":done?"可领取":"未完成",14,
    claimed?new Color(.45f,.55f,.65f):done?new Color(.18f,.52f,.32f):rose,TextAnchor.MiddleLeft);
   if(Tile(new Rect(462,y+5,74,30),"领取",true,canChange&&done&&!claimed))
    AskEquipment("领取每日任务「"+(string)m["name"]+"」\n奖励：记忆碎片 +5 / 属性原石 +5 / 强化晶石 +10","claimMission",(string)m["id"]);
  }
  Type(new Rect(62,582,480,26),"完成研习任务，领取今日成长材料",13,sky,TextAnchor.MiddleLeft);
  Sheet(new Rect(578,390,565,227),ivory);
  var rc=act?["recruit"];
  Type(new Rect(592,398,540,34),"记忆召唤 · 学习招募",22,navy);
  if(rc!=null){
   int used=(int?)rc["used"]??0,limit=(int?)rc["limit"]??3,rem=(int?)rc["remaining"]??0;
   int shards=(int?)rc["shards"]??0,cost=(int?)rc["cost"]??30;
   double single=(double?)rc["single_rate"]??0,ten=(double?)rc["ten_rate"]??0;
   bool enabled=(bool?)rc["enabled"]??false;
   Type(new Rect(592,436,540,26),"今日 "+used+" / "+limit+" 次   剩余 "+rem+" 次",16,navy,TextAnchor.MiddleLeft);
   Type(new Rect(592,462,540,26),"★5 单抽 "+Mathf.RoundToInt((float)single*100)+"% / 十连至少一个 "+Mathf.RoundToInt((float)ten*100)+"%",14,sky,TextAnchor.MiddleLeft);
   Type(new Rect(592,488,540,26),"每次消耗 角色记忆碎片 "+cost+" 个（持有 "+shards+"）",14,navy,TextAnchor.MiddleLeft);
   if(Tile(new Rect(700,520,320,42),"十连招募",true,canChange&&enabled&&rem>0&&shards>=cost))
    AskEquipment("消耗角色记忆碎片 "+cost+" 个进行十连招募。\n★5 每抽固定 "+Mathf.RoundToInt((float)single*100)+"%，其余为通用记忆碎片。","tenPull");
   var res=equipmentRecruitResult?["results"] as Newtonsoft.Json.Linq.JArray;
   if(res!=null&&res.Count==10&&Tile(new Rect(884,566,240,30),"查看上次召唤结果")){OpenRecruitPresentation();recruitRevealStart=Now-10;}
   if(!enabled||rem<=0||shards<cost)Type(new Rect(592,565,285,28),!enabled?"学习招募尚未开启":rem<=0?"今日次数已用完":"还需记忆碎片 "+Mathf.Max(0,cost-shards),14,rose);
  }
  Type(new Rect(592,600,540,16),"概率由最近四卡成绩决定 · 奖励结算后可查看",12,new Color(.42f,.5f,.6f),TextAnchor.MiddleLeft);
 }
 void DrawEquipmentLedger(){
  Sheet(new Rect(47,390,1096,227),ivory);Type(new Rect(62,400,1066,40),"材料消耗账本 · 最近 30 条",24,navy);
  var entries=equipmentLedger?.ToArray()??new JToken[0];
  if(entries.Length==0){Type(new Rect(80,455,1040,90),"还没有材料消耗记录。\n锻造、合成装备、晋升 Rank 或强化技能后，这里会逐条记录消耗的材料与用途。",20,navy,TextAnchor.UpperLeft);return;}
  equipmentLedgerScroll=GUI.BeginScrollView(new Rect(62,445,1066,170),equipmentLedgerScroll,new Rect(0,0,1040,entries.Length*40));
  inRecordList=true;
  for(int i=0;i<entries.Length;i++){
   var row=entries[i];float y=i*40;string op=(string)row["op"];
   string label=op=="equipmentForge"?"锻造":op=="equipmentCraft"?"合成":op=="equipmentRankUp"?"晋升":op=="equipmentSkillUp"?"技能":"其他";
   Type(new Rect(4,y,80,36),label,18,op=="equipmentRankUp"?gold:op=="equipmentSkillUp"?mint:sky,TextAnchor.MiddleLeft);
   Type(new Rect(96,y,400,36),"消耗 "+(string)row["name"]+"  ×"+((int)row["amount"]),19,navy,TextAnchor.MiddleLeft);
   Type(new Rect(500,y,540,36),(string)row["detail"],17,new Color(.42f,.5f,.6f),TextAnchor.MiddleLeft);
  }
  inRecordList=false;
  GUI.EndScrollView();
 }
 string EquipmentSourceText(EquipmentDrop item){
  int shards=item.rank==1?10:item.rank==2?30:90;
  var material=equipmentItems.FirstOrDefault(x=>x.item_id==item.material);
  string head="「"+item.name+"」 · 品级 "+item.rank+"\n\n";
  string p1=item.rank==1?"获取途径 1 · 普通关卡：完成「冒险」普通关卡胜利后有概率掉落。\n\n获取途径 2 · 碎片锻造：消耗 装备合成碎片 ×"+shards+" 直接锻造一件。"
    :"获取途径 1 · 碎片锻造：消耗 装备合成碎片 ×"+shards+" 直接锻造一件。\n\n获取途径 2 · 装备合成："+(material!=null?"消耗 "+material.name+" ×"+item.cost+" 合成（已穿戴装备不会被消耗）。":"暂无可用的合成材料。");
  return head+p1+"\n\n装备合成碎片来源：普通战斗掉落或远征宝箱结算。";
 }
}


