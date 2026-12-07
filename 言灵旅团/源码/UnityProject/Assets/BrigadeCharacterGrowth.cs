using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 void OpenCharacterSelection(){
  equipmentOpen=false;equipmentPageOverlay=0;equipmentInfo=null;
  studyHubOpen=growthHubOpen=false;labyrinthOpen=false;
  Visit("角色");
 }
 void OpenCharacterGrowth(int identity,int section=0){
  growthSourceCharacter=-1;featured=lastRoster=identity;rosterOpen=false;culturePage=0;
  studyHubOpen=growthHubOpen=false;equipmentPageOverlay=0;equipmentPageOwner=-1;
  equipmentConfirm=null;equipmentInfo=null;trainConfirm=false;levelUsePlan=null;levelListScroll=Vector2.zero;
  SetEquipmentSection(section);equipmentOpen=true;
  // partyView and equipmentInventory are loaded together by the character list.
  // Resolve by stable identity, never by the list's current sort position.
  if(equipmentCharacters!=null){
   int index=Array.FindIndex(equipmentCharacters,c=>IdentityIndex(c.character_id)==identity);
   if(index>=0)equipmentCharacter=index;
  }
  if(equipmentItems==null&&!busy)StartCoroutine(LoadEquipmentInventory());
 }
 void CloseCharacterGrowth(){
  equipmentOpen=false;equipmentPageOverlay=0;equipmentInfo=null;trainConfirm=false;levelUsePlan=null;
  if(rewardGrowthBattle!=null&&rewardGrowthBattle==session?.id){
   rewardGrowthBattle=null;desk=camp=false;return;
  }
  rosterOpen=true;culturePage=0;
 }
 void DrawCharacterLevelPage(EquipmentCharacter character,bool canChange){DrawAuthoredTemplate("growth.level",LevelTrainingData(character,canChange));}
}
