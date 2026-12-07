using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 [Serializable] public class DawnEnemyProfile {public string id,name,role,art_asset,attack_art,hurt_art,death_art;public int art,attack,armour_percent,max_hp;}
 Texture2D dawnMonsterAtlas;
 void DrawDawnMonster(int art,Vector2 foot,float height,bool dead=false,bool hit=false){
  if(!dawnMonsterAtlas)dawnMonsterAtlas=ContentTexture("Dawn/monster-atlas-v1");
  if(!dawnMonsterAtlas)return;
  art=Mathf.Clamp(art,0,7);var old=GUI.color;
  if(dead)GUI.color=new Color(old.r,old.g,old.b,old.a*.24f);else if(hit)GUI.color=old*new Color(1,.6f,.6f,1);
  float h=height*1.3f,w=h*(Screen.height/800f)/(Screen.width/1200f);
  UiTextureUV(new Rect(foot.x-w*.5f,foot.y-h*.82f,w,h),dawnMonsterAtlas,new Rect(art%4*.25f+.025f,(art<4?.5f:0)+.1f,.2f,.3f));
  GUI.color=old;
 }
 DawnEnemyProfile BattleMonster(Unit u)=>session?.frame?.enemy_profiles?.FirstOrDefault(e=>e.id==u.unit_id);
 string SummonAppearance(DawnEnemyProfile profile,string pose){
  if(profile==null)return null;
  string overrideArt=pose=="attack"?profile.attack_art:pose=="hurt"?profile.hurt_art:pose=="death"?profile.death_art:null;
  return string.IsNullOrEmpty(overrideArt)?profile.art_asset:overrideArt;
 }
 void DawnMapRewards(Vector2 p,JToken rewards){
  if(!(rewards is JObject))return;
  int chests=(int?)rewards["chests"]??0;
  int count=2+((bool?)rewards["recruit"]==true?1:0)+((bool?)rewards["relic"]==true?1:0);
  float start=p.x-count*39+3;
  for(int i=0;i<count;i++){
   var r=new Rect(start+i*78,p.y+48,72,36);
   DawnSoftPanel(r,new Color(.96f,.97f,1,.96f),8);
   if(i==0){Type(new Rect(r.x+3,r.y,66,18),"金币",14,navy);Type(new Rect(r.x+2,r.y+15,68,19),rewards["coins"].ToString(),16,navy);}
   else if(i==1){if(!dawnNodeProps)dawnNodeProps=ContentTexture("Dawn/node-props-v3");if(dawnNodeProps)UiTextureUV(new Rect(r.x+3,r.y,30,25),dawnNodeProps,new Rect(.75f,0,.25f,1));Type(new Rect(r.x+34,r.y,35,26),"×"+chests,16,navy);Type(new Rect(r.x+2,r.y+20,68,15),"宝箱",13,navy);}
   else {DawnItem(new Rect(r.x+25,r.y,22,22),i==2?"sign":"study_hourglass");Type(new Rect(r.x+2,r.y+20,68,15),i==2?"招募":"遗物选择",13,navy);}
  }
 }
}
