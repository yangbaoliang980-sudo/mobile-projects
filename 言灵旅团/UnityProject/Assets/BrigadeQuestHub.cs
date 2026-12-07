using System.Linq;
using UnityEngine;

public partial class Brigade {
 readonly Texture2D[] questIcons=new Texture2D[6];
 Texture2D plazaRibbon,towerRibbon,mainRoute,questValley,questTitle,questResources,hubPlate;
 readonly Texture2D[] prepIcons=new Texture2D[4];
 static readonly string[] prepNames={"牌组","行动额度","字段映射","等级强化"};
 void LoadQuestIcons(){
  string[] prepKeys={"deck","limits","fields","level"};
  for(int i=0;i<prepIcons.Length;i++)prepIcons[i]=ContentTexture("QuestIcons/hub-"+prepKeys[i]);
  questValley=ContentTexture("QuestIcons/quest-valley-original");
  questTitle=ContentTexture("QuestIcons/quest-title");
  questResources=ContentTexture("QuestIcons/quest-resources");
  plazaRibbon=ContentTexture("QuestIcons/chapter-plaza");
  towerRibbon=ContentTexture("QuestIcons/chapter-tower");
  mainRoute=ContentTexture("QuestIcons/main-route");
  hubPlate=ContentTexture("QuestIcons/hub-plate");
  string[] names={"training","party","cards","records","arena","tower"};
  for(int i=0;i<names.Length;i++)questIcons[i]=ContentTexture("QuestIcons/hub-"+names[i]);
 }
 void DrawQuestValley(){
  if(!questValley){UiTexture(new Rect(0,0,1200,718),chapter,ScaleMode.ScaleAndCrop);return;}
  // Use one crop of the complete original scene. Never stretch the short
  // water strip left over from a screenshot to fill the bottom of the page.
  UiTextureUV(new Rect(0,0,1200,739.56f),questValley,new Rect(0,.10f,1,.78f));
 }
 void DrawHubHeading(){
  PageBackTitle("冒险任务",CloseQuestLayer);
  DrawQuestResources();
 }
 void DrawQuestResources(){
  var strip=new Rect(493,17,702,57);
  if(questResources)UiTexture(strip,questResources);else Sheet(strip,paper);
  var p=playerProfile;
  int level=(int?)p?["player_level"]??1,xp=(int?)p?["exp"]??0,need=(int?)p?["exp_to_next"]??100;
  string coins=residenceState?["economy"]?["balance"]?.ToString()??"—";
  Type(new Rect(508,20,220,27),"玩家 Lv."+level+"  EXP "+xp+" / "+need,17,navy);
  Meter(new Rect(516,55,205,7),Mathf.Clamp01((float)xp/Mathf.Max(1,need)),mint);
  Type(new Rect(735,22,110,42),"体力 ∞",22,navy);
  DrawTrainingToken(new Rect(860,34,21,21));
  Type(new Rect(890,22,115,42),"代币 "+coins,19,navy,TextAnchor.MiddleLeft);
  Type(new Rect(1010,22,174,42),"扭蛋机会 "+((int?)p?["gacha_tickets"]??0)+" ›",18,navy);
  if(HubHit(new Rect(1008,19,180,50),"使用冒险扭蛋机会"))OpenEquipmentInventory(4);

 }
 bool HubHit(Rect rect,string action){
  bool available=GUI.enabled && !busy;
  bool over=available && rect.Contains(Event.current.mousePosition);
  if(over){
   bool pressed=Input.GetMouseButton(0);
   if(pressed) Fill(rect,new Color(.09f,.17f,.25f,.16f));
   var edge=pressed ? new Color(.20f,.43f,.65f,.90f) : new Color(.43f,.69f,.89f,.82f);
   const float inset=4f, thickness=2f;
   Fill(new Rect(rect.x+inset,rect.y+inset,rect.width-inset*2,thickness),edge);
   Fill(new Rect(rect.x+inset,rect.yMax-inset-thickness,rect.width-inset*2,thickness),edge);
   Fill(new Rect(rect.x+inset,rect.y+inset+thickness,thickness,rect.height-(inset+thickness)*2),edge);
   Fill(new Rect(rect.xMax-inset-thickness,rect.y+inset+thickness,thickness,rect.height-(inset+thickness)*2),edge);
  }
  return available && UiButton(rect,new GUIContent("",action),GUIStyle.none);
 }
 void DrawQuestHub(){DrawAuthoredTemplate("adventure.hub",AdventureHubTemplateData());}
 int adventureCategory;
 Vector2 adventureListScroll;

 void DrawAdventureStageList(){DrawAuthoredTemplate("adventure.stage-list",AdventureListTemplateData());}

 Rect HubCell(int slot){
  if(slot>=6)return new Rect(662+(slot-6)*263,532,251,143);
  return new Rect(662+slot%3*176,115+slot/3*205,163,194);
 }
 void HubTileArt(Rect r,string name,Texture2D art,bool landscape=false){
  if(hubPlate)UiTexture(r,hubPlate);else Sheet(r,paper);
  var picture=new Rect(r.x+8,r.y+8,r.width-16,r.height-47);
  if(art)UiTexture(picture,art,landscape?ScaleMode.ScaleAndCrop:ScaleMode.ScaleToFit);
  Type(new Rect(r.x+4,r.yMax-38,r.width-8,34),name,21,navy);
 }
 void DrawHubTile(int slot,int action,string name,Texture2D icon){
  Rect r=HubCell(slot);HubTileArt(r,name,icon);
  if(!HubHit(r,name))return;
  if(action==1){Visit("角色");rosterOpen=false;culturePage=2;}
  else Visit(action==0?"角色":action==2?"手记":action==3?"词卡":name);
 }
}
