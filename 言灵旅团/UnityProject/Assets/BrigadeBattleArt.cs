using System.Collections.Generic;
using UnityEngine;

public partial class Brigade {
 readonly Dictionary<string,Texture2D> battleArt=new Dictionary<string,Texture2D>();
 readonly Dictionary<string,GUIStyle> battleSlices=new Dictionary<string,GUIStyle>();
 void LoadBattleArt(){
  foreach(var original in Resources.LoadAll<Texture2D>("LiveBattle")){
   var item=ContentTexture("LiveBattle/"+original.name,original);
   item.name=original.name;
   battleArt[item.name]=item;
   int x=Mathf.Max(1,Mathf.Min(item.width/3,14)),y=Mathf.Max(1,Mathf.Min(item.height/3,12));
   var style=new GUIStyle{border=new RectOffset(x,x,y,y)};style.normal.background=item;battleSlices[item.name]=style;
   // Preserve the original horizontal end caps; no vertical slicing of gradients.
   if(item.name=="battle_gauge_bg"||item.name=="battle_gauge_bar_hp"||item.name=="battle_gauge_bar_energy"){
    int cap=item.name=="battle_gauge_bg"?8:6;
    battleSlices["portrait_"+item.name]=new GUIStyle(style){border=new RectOffset(cap,cap,0,0)};
   }
   if(item.name=="common_iframe_bg")style.border=new RectOffset(10,10,10,10);
  }
 }
 void PortraitGauge(Rect r,float value,string fill){
  Slice(r,"portrait_battle_gauge_bg");
  float amount=Mathf.Clamp01(value);
  var inside=new Rect(r.x+3,r.y+3,r.width-6,r.height-6);
  if(amount<=0||Event.current.type!=EventType.Repaint)return;
  // Clip tiny nonzero values instead of squeezing both rounded caps together.
  GUI.BeginGroup(new Rect(inside.x,inside.y,inside.width*amount,inside.height));
  Slice(new Rect(0,0,Mathf.Max(12,inside.width*amount),inside.height),"portrait_"+fill);
  GUI.EndGroup();
 }
 void Slice(Rect r,string key){
  if(Event.current.type==EventType.Repaint&&r.width>0&&r.height>0&&battleSlices.TryGetValue(key,out var style))
   style.Draw(r,GUIContent.none,false,false,false,false);
 }
 void Flare(Vector2 center,float size,Color tint,string key){
  if(!battleArt.TryGetValue(key,out var texture))return;
  var saved=GUI.color;GUI.color=tint;
  UiTexture(new Rect(center.x-size/2,center.y-size/2,size,size),texture,ScaleMode.ScaleToFit);
  GUI.color=saved;
 }
 // Arc drawn from short quads: the charge ring on the portrait cards needs a partial
 // sweep, and there is no arc sprite in the battle atlas.
 void Ring(Vector2 center,float radius,float width,Color color,float fromDeg,float sweep){
  if(radius<=0||width<=0)return;
  float span=Mathf.Abs(sweep);int steps=Mathf.Clamp(Mathf.CeilToInt(span/9f),3,64);
  for(int i=0;i<steps;i++){
   float a0=(fromDeg+sweep*i/steps)*Mathf.Deg2Rad,a1=(fromDeg+sweep*(i+1)/steps)*Mathf.Deg2Rad;
   Stroke(center+new Vector2(Mathf.Cos(a0),Mathf.Sin(a0))*radius,center+new Vector2(Mathf.Cos(a1),Mathf.Sin(a1))*radius,width,color);
  }
 }
 void LifeGauge(Rect r,float hp,float recent,bool enemy,bool boss){
  string back=boss?"battle_gauge_bg_boss":"battle_gauge_bg";
  Slice(r,back);if(boss)Slice(new Rect(r.x-8,r.y-2,r.width+16,r.height+4),"battle_gauge_frame_boss");var track=new Rect(r.x+3,r.y+2,r.width-6,r.height-4);
  if(recent>hp)Slice(new Rect(track.x,track.y,track.width*Mathf.Clamp01(recent),track.height),"battle_gauge_bar_damaged_boss");
  Slice(new Rect(track.x,track.y,track.width*Mathf.Clamp01(hp),track.height),boss?"battle_gauge_bar_boss_purple":enemy?"battle_gauge_bar_enemy":"battle_gauge_bar_hp");
 }
}
