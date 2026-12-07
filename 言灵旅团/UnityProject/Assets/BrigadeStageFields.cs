using UnityEngine;
using System.Linq;

public partial class Brigade {
 const string PlazaStage = "MOCK_P07_STAGE_001";
 const string TowerStage = "MOCK_P07_STAGE_002";
 static bool BossField(string id){if(id==null)return false;int n;return int.TryParse(id.Substring(id.LastIndexOf('_')+1),out n)&&(n==2||n==4||n==5||n>=6&&(n%5==4||n%5==0));}
 Texture2D plazaView, towerView;
 readonly Texture2D[] expansionFields=new Texture2D[8];
 static readonly string[] expansionFieldIds={"100011","100021","100151","100002","100121","100231","100061","100001"};
 static int ExpansionField(string id){int n;if(id==null||!int.TryParse(id.Substring(id.LastIndexOf('_')+1),out n)||n<6||n>25)return -1;return (n-6)/5*2+(BossField(id)?1:0);}
 string ActiveStageId { get { return session?.admission?.stage_id; } }
 void LoadStageViews(){
  plazaView=ContentTexture("StageFields/plaza-battle-source");
  towerView=ContentTexture("StageFields/tower-battle-source");
  for(int i=0;i<expansionFields.Length;i++)expansionFields[i]=ContentTexture("StageFields/expansion-"+expansionFieldIds[i]);

 }
 Texture2D StageView(string id){
  int expansion=ExpansionField(id);if(expansion>=0)return expansionFields[expansion];
  return BossField(id)?towerView:plazaView?plazaView:field;
 }
 void DrawStageView(Rect area,string id){
  bool whole=area.x==0&&area.y==0&&area.width==1200;
  DrawCurrentBattleBackground(whole?new Rect(0,0,1200,800):area,id,whole&&(!camp&&!desk||watchingBattle));
 }
 void DrawCurrentBattleBackground(Rect area,string id,bool useExpedition){
  if(useExpedition&&!string.IsNullOrEmpty(session?.labyrinth)){
   string name=session.labyrinth_label??"";
   string kind=name.EndsWith("NORMAL")?"normal":name.EndsWith("EXTREME")?"extreme":name.EndsWith("HELL")?"hell":"boss";
   DrawDawnCombatField(area,kind);return;
  }
  var stage=stages?.FirstOrDefault(row=>row.stage_id==id);
  var texture=ManagedTexture(stage?.art_asset);
  if(!texture)texture=StageView(id);
  if(!texture)return;
  DrawStageCamera(area,texture);
 }
 void DrawStageCamera(Rect area,Texture2D texture){
  // Crop the camera to the physical viewport; never widen a square background.
  float destination=area.width*Screen.width/1200f/(area.height*Screen.height/800f);
  float source=texture.width/(float)texture.height;
  float w=destination<source?destination/source:1f,h=destination>source?source/destination:1f;
  UiTextureUV(area,texture,new Rect((1-w)*.5f,(1-h)*.5f,w,h));
 }
 float BattleActorHeight(Unit unit){return (Rig(unit)?.height??164)*(unit.side=="PLAYER"?.93f:1f)*(BattleStudyExpanded?1f:1.12f);}
 int BattleSlot(Unit unit){
  if(unit.side=="PLAYER" && session?.admission?.party?.members!=null){
   string key=Skins[IdentityIndex(unit.definition_id)].member;
   foreach(var m in session.admission.party.members)if(m.character_id==key)return Mathf.Clamp(m.slot,0,4);
  }
  return unit.slot;
 }
 // Stable intrinsic order, packed into separate army zones. Dead units retain their
 // station so deaths and action animations never shuffle the surviving formation.
 Vector2 Foot(Unit unit){
  var all=session?.frame?.units;
  var side=all==null?new[]{unit}:all.Where(u=>u.side==unit.side).OrderBy(u=>u.slot).ThenBy(u=>u.unit_id).ToArray();
  int index=System.Array.FindIndex(side,u=>u.unit_id==unit.unit_id);index=Mathf.Max(0,index);
  float y=BattleStudyExpanded?342:452;
  if(unit.side=="ENEMY"){
   if(side.Length==1)return new Vector2(930,y+8);
   float step=Mathf.Min(140,280f/Mathf.Max(1,side.Length-1));
   return new Vector2(820+index*step,y+(index%2==0?20:-24));
  }
  float spacing=Mathf.Min(112,448f/Mathf.Max(1,side.Length-1));
  return new Vector2(568-index*spacing,y+(index%2==0?16:-24));
 }
}
