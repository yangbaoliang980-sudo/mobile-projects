using UnityEngine;

public partial class Brigade {
 Texture2D equipmentLandscape;
 GUIStyle equipmentFrame,equipmentInset;
 readonly GUIStyle[] equipmentItemFrames=new GUIStyle[4];
 void EquipmentItemSurface(Rect r,int rank,bool empty){
  int key=empty?0:Mathf.Clamp(rank,1,3);
  if(equipmentItemFrames[key]==null)equipmentItemFrames[key]=MakeEquipmentFrame(empty?new Color(.85f,.88f,.92f):ivory,empty?new Color(.55f,.60f,.68f):EquipmentRankColor(rank));
  if(Event.current.type==EventType.Repaint)equipmentItemFrames[key].Draw(r,GUIContent.none,false,false,false,false);
 }
 GUIStyle EquipmentFrame(bool inset=false){
  if(equipmentFrame==null){
   equipmentFrame=MakeEquipmentFrame(new Color(.99f,.99f,.97f,.97f),new Color(.61f,.52f,.32f));
   equipmentInset=MakeEquipmentFrame(new Color(.95f,.97f,.99f,.94f),new Color(.77f,.80f,.84f));
  }
  return inset?equipmentInset:equipmentFrame;
 }
 GUIStyle MakeEquipmentFrame(Color body,Color border){
  const int size=48;var tex=new Texture2D(size,size,TextureFormat.RGBA32,false){filterMode=FilterMode.Bilinear,wrapMode=TextureWrapMode.Clamp};
  for(int y=0;y<size;y++)for(int x=0;x<size;x++){
   float dx=Mathf.Max(10-x,x-37),dy=Mathf.Max(10-y,y-37);
   float d=Mathf.Sqrt(Mathf.Max(0,dx)*Mathf.Max(0,dx)+Mathf.Max(0,dy)*Mathf.Max(0,dy));
   float edge=10-d;Color color=edge<0?Color.clear:edge<1.2f?border:edge<2.6f?Color.white:edge<3.6f?new Color(.84f,.76f,.54f):body;
   tex.SetPixel(x,y,color);
  }
  tex.Apply(false,true);var style=new GUIStyle{border=new RectOffset(12,12,12,12)};style.normal.background=tex;return style;
 }
 void EquipmentSurface(Rect r,Color unused,bool inset=false){
  if(Event.current.type!=EventType.Repaint)return;
  var style=EquipmentFrame(inset);var old=GUI.color;
  GUI.color=old*new Color(0,0,0,.18f);style.Draw(new Rect(r.x+1,r.y+3,r.width,r.height),GUIContent.none,false,false,false,false);
  GUI.color=old;style.Draw(r,GUIContent.none,false,false,false,false);
 }
 void EquipmentRibbon(Rect r,bool ornaments=true){
  for(int i=0;i<32;i++)Fill(new Rect(r.x,r.y+i*r.height/32,r.width,r.height/32+1),Color.Lerp(new Color(.30f,.60f,.86f),new Color(.12f,.26f,.59f),i/31f));
  for(float x=r.x+20;x<r.xMax-15;x+=30){
   var c=new Color(1,1,1,.045f);var p=new Vector2(x,r.center.y);
   Stroke(p-new Vector2(14,0),p-new Vector2(0,18),13,c);Stroke(p+new Vector2(0,18),p+new Vector2(14,0),13,c);
  }
  Fill(new Rect(r.x,r.y,r.width,2),new Color(.92f,.83f,.55f));Fill(new Rect(r.x,r.yMax-2,r.width,2),new Color(.78f,.65f,.36f));
  if(ornaments){EquipmentFlourish(new Vector2(r.x+4,r.y+4),1,1);EquipmentFlourish(new Vector2(r.xMax-4,r.y+4),-1,1);}
 }
 void EquipmentFlourish(Vector2 origin,float sx,float sy){
  // Transparent vector scrolls: footer end caps contain an opaque white rail.
  for(int side=0;side<2;side++){
   Vector2 center=origin+new Vector2(sx*8,sy*(side==0?9:33));
   Vector2 previous=center;
   for(int i=0;i<=48;i++){
    float t=i/48f,a=t*Mathf.PI*2.3f,radius=1+t*8;
    Vector2 next=center+new Vector2(sx*Mathf.Cos(a)*radius,sy*(side==0?1:-1)*Mathf.Sin(a)*radius);
    if(i>0){Stroke(previous,next,3,new Color(.60f,.42f,.15f));Stroke(previous,next,1.4f,new Color(1,.88f,.49f));}
    previous=next;
   }
  }
  Stroke(origin+new Vector2(sx*2,sy*8),origin+new Vector2(sx*2,sy*34),2,new Color(.98f,.84f,.44f));
  Stroke(origin+new Vector2(sx*3,sy*21),origin+new Vector2(sx*13,sy*17),2,new Color(.98f,.84f,.44f));
  Stroke(origin+new Vector2(sx*3,sy*21),origin+new Vector2(sx*13,sy*25),2,new Color(.98f,.84f,.44f));
 }
 void EquipmentBackdrop(){
  if(!equipmentLandscape)equipmentLandscape=ContentTexture("Equipment/equipment-landscape-v1");
  if(equipmentLandscape)UiTexture(new Rect(0,0,1200,800),equipmentLandscape,ScaleMode.StretchToFill);
  else if(cultureMeadow)UiTexture(new Rect(0,0,1200,800),cultureMeadow,ScaleMode.ScaleAndCrop);
 }
 bool EquipmentTab(Rect r,string caption,bool active){
  EquipmentSurface(r,paper,true);
  if(active){EquipmentRibbon(new Rect(r.x+3,r.y+3,r.width-6,r.height-6),false);}
  Type(r,caption,21,active?Color.white:navy);
  return GUI.enabled&&UiButton(r,GUIContent.none,GUIStyle.none);
 }
 void EquipmentRecipeSeal(Rect r){
  EquipmentSurface(r,paper,true);var center=r.center;float radius=Mathf.Min(r.width,r.height)*.44f;
  Color ink=new Color(.44f,.56f,.72f,.18f);
  Ring(center,radius,3,ink,0,360);Ring(center,radius*.91f,2,ink,0,360);Ring(center,radius*.70f,2,ink,0,360);Ring(center,radius*.63f,2,ink,0,360);
  for(int i=0;i<12;i++){
   float a=i*Mathf.PI/6;var dir=new Vector2(Mathf.Cos(a),Mathf.Sin(a));var p=center+dir*radius*.80f;
   var side=new Vector2(-dir.y,dir.x)*9;var tip=dir*11;
   Stroke(p-tip,p+side,2,ink);Stroke(p+side,p+tip,2,ink);Stroke(p+tip,p-side,2,ink);Stroke(p-side,p-tip,2,ink);
  }
  for(int i=0;i<36;i++){
   float a=i*Mathf.PI/18;var d=new Vector2(Mathf.Cos(a),Mathf.Sin(a));var t=new Vector2(-d.y,d.x);
   var p=center+d*radius*.80f;
   Stroke(p-d*8-t*4,p+d*7-t*4,1.5f,ink);Stroke(p+d*7-t*4,p+d*7+t*4,1.5f,ink);
   Stroke(p-t*4,p+t*4,1.5f,ink);
  }
  for(int i=0;i<6;i++){
   float a=i*Mathf.PI/3;var p=center+new Vector2(Mathf.Cos(a),Mathf.Sin(a))*radius*.51f;
   Ring(p,radius*.19f,2,ink,0,360);
  }
 }
 bool EquipmentArrow(Rect r,bool right){
  var center=r.center;float sign=right?1:-1;Color shade=new Color(.54f,.57f,.67f);
  var a=center+new Vector2(-sign*10,-19);var b=center+new Vector2(sign*9,0);var c=center+new Vector2(-sign*10,19);
  Stroke(a+Vector2.one,b+Vector2.one,11,shade);Stroke(b+Vector2.one,c+Vector2.one,11,shade);
  Stroke(a,b,7,Color.white);Stroke(b,c,7,Color.white);
  return GUI.enabled&&UiButton(r,GUIContent.none,GUIStyle.none);
 }
}
