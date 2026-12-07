using System.Linq;
using UnityEngine;

public partial class Brigade {
 bool DrawEquipmentCraftConfirmation(){
  bool forge=equipmentConfirmOp=="equipmentForge";
  if(!forge&&equipmentConfirmOp!="equipmentCraft")return false;
  var e=Event.current;
  if(e.type==EventType.KeyDown&&BackShortcut(e)&&!busy){equipmentConfirm=null;e.Use();return true;}
  var item=equipmentItems.FirstOrDefault(x=>x.item_id==equipmentConfirmItem);
  if(item==null){equipmentConfirm=null;return true;}
  var material=equipmentItems.FirstOrDefault(x=>x.item_id==item.material);
  int cost=forge?(item.rank==1?10:item.rank==2?30:90):item.cost;
  int have=forge?MaterialCount("装备合成碎片"):material?.available??0;
  bool outer=GUI.enabled;GUI.enabled=!busy&&pendingEquipmentCommand==null;
  Fill(new Rect(0,0,1200,800),new Color(.02f,.04f,.09f,.70f));
  EquipmentSurface(new Rect(240,155,720,490),paper);
  EquipmentRibbon(new Rect(248,163,704,52));Type(new Rect(263,167,674,44),forge?"装备锻造确认":"装备制作确认",27,Color.white);
  EquipmentPageIcon(new Rect(281,239,108,116),item,RecipeSlot(item));
  Type(new Rect(418,242,490,38),item.name+" ×1",26,navy,TextAnchor.MiddleLeft);
  Type(new Rect(418,287,490,32),"持有数量  "+item.owned+" → "+(item.owned+1),21,navy,TextAnchor.MiddleLeft);
  Type(new Rect(418,327,490,26),"制作完成后加入空闲库存",17,sky,TextAnchor.MiddleLeft);
  Fill(new Rect(276,374,648,1),new Color(.70f,.78f,.85f));
  Type(new Rect(280,389,620,30),"消耗材料",20,navy,TextAnchor.MiddleLeft);
  if(forge)GrowthMaterialArt(new Rect(280,430,76,78),"装备合成碎片");
  else if(material!=null)EquipmentPageIcon(new Rect(280,430,76,78),material,RecipeSlot(material));
  string label=forge?"装备合成碎片":material?.name??"材料不可用";
  Type(new Rect(375,425,530,31),label+" ×"+cost,21,navy,TextAnchor.MiddleLeft);
  Type(new Rect(375,465,530,31),(forge?"持有":"空闲")+"  "+have+" → "+(have-cost),22,have>=cost?navy:rose,TextAnchor.MiddleLeft);
  Type(new Rect(280,518,640,28),have<cost?"材料不足，请返回配方补齐":forge?"确认后消耗以上碎片，获得 1 件装备。":"仅消耗空闲材料，已穿戴装备保留。",17,have<cost?rose:sky);
  if(Tile(new Rect(282,568,258,54),"取消"))equipmentConfirm=null;
  if(Tile(new Rect(659,568,258,54),"确认制作",true,have>=cost)){
   equipmentConfirm=null;EquipmentCommand(equipmentConfirmOp,item.item_id);equipmentSlotSelect=-1;
  }
  GUI.enabled=outer;return true;
 }
}
