using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 void DrawTrainingToken(Rect area){
  float size=Mathf.Min(area.width,area.height);
  var coin=new Rect(area.center.x-size*.5f,area.center.y-size*.5f,size,size);
  DrawCircle(coin,new Color(.51f,.31f,.13f));
  DrawCircle(Inset(coin,size*.10f),new Color(1,.75f,.33f));
  DrawCircle(Inset(coin,size*.24f),new Color(.92f,.54f,.16f));
  Type(coin,"训",Mathf.Max(10,Mathf.RoundToInt(size*.62f)),navy);
 }
 void DrawBootItemArt(Rect area){
  float s=Mathf.Min(area.width,area.height)/50f;
  var p=area.center-new Vector2(25*s,25*s);
  Color sole=new Color(.22f,.16f,.22f),leather=new Color(.42f,.23f,.31f),trim=new Color(.82f,.62f,.37f);
  Fill(new Rect(p.x+21*s,p.y+4*s,17*s,29*s),sole);
  Fill(new Rect(p.x+11*s,p.y+28*s,27*s,14*s),sole);
  Fill(new Rect(p.x+6*s,p.y+34*s,32*s,9*s),sole);
  Fill(new Rect(p.x+23*s,p.y+7*s,13*s,29*s),leather);
  Fill(new Rect(p.x+10*s,p.y+34*s,26*s,6*s),leather);
  for(int i=0;i<3;i++)Fill(new Rect(p.x+22*s,p.y+(10+7*i)*s,11*s,2*s),trim);
  Fill(new Rect(p.x+7*s,p.y+42*s,31*s,3*s),trim);
 }
 void DrawVoucherItemArt(Rect area){
  float s=Mathf.Min(area.width,area.height)/50f;
  var p=area.center-new Vector2(24*s,14*s);
  Fill(new Rect(p.x,p.y,48*s,28*s),new Color(.52f,.25f,.36f));
  Fill(new Rect(p.x+2*s,p.y+2*s,44*s,24*s),new Color(.89f,.61f,.67f));
  for(int i=0;i<5;i++)Fill(new Rect(p.x+34*s,p.y+(3+i*5)*s,2*s,2*s),ivory);
  Fill(new Rect(p.x+8*s,p.y+7*s,18*s,3*s),ivory);
  Fill(new Rect(p.x+8*s,p.y+14*s,14*s,3*s),ivory);
  Fill(new Rect(p.x+8*s,p.y+20*s,10*s,2*s),ivory);
 }
 Texture2D growthItemAtlas;
 bool GrowthItemArt(Rect rect,int index){
  if(!growthItemAtlas)growthItemAtlas=ContentTexture("Equipment/growth-items-v1");
  if(!growthItemAtlas)return false;
  // The atlas is one 4 x 3 sheet, ordered left to right from its top row.
  UiTextureUV(rect,growthItemAtlas,new Rect((index%4)/4f,1f-(index/4+1)/3f,.25f,1f/3f));
  return true;
 }
 int UniqueArtIndex(JObject definition){
  switch((string)definition?["name"]){
   case "誓约之剑":return 0;case "守护之枪":return 1;
   case "星辉法杖":return 2;case "斗志拳套":return 3;
   case "治愈法杖":return 4;case "疾风之剑":return 5;
   case "祈愿法杖":return 6;default:return -1;
  }
 }
 void GrowthMaterialArt(Rect rect,string name){
  if(name=="记忆碎片"||name=="角色记忆碎片"){
   FaceBox(rect,IdentityIndex(equipmentCharacters[equipmentCharacter].character_id));return;
  }
  int index=name=="属性原石"?7:name=="远征强化晶石"?8:9;
  if(!GrowthItemArt(rect,index))Type(rect,name=="属性原石"?"石":"晶",30,sky);
 }
}
