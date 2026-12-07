using UnityEngine;
public partial class Brigade {
 sealed class Skin {public string member,battle,name,resource,rig,managedPosition,managedAffinity;public Skin(string m,string b,string n,string r,string animation){member=m;battle=b;name=n;resource=r;rig=animation;}}
 static Skin[] Skins={
  new Skin("MOCK_P04_CHAR_001","MOCK_P03_CHAR_A","佩可莉姆","Priconne/character2","pecorine"),
  new Skin("MOCK_P04_CHAR_002","MOCK_P03_CHAR_B","可可萝","Priconne/character3","kokkoro"),
  new Skin("MOCK_P04_CHAR_003","MOCK_P03_CHAR_C","凯露","Priconne/character1","kyaru"),
  new Skin("MOCK_P04_CHAR_004","MOCK_P03_CHAR_E","日和","Culture/100131","hiyori"),
  new Skin("MOCK_P04_CHAR_005","MOCK_P03_CHAR_F","优衣","Culture/100231","yui"),
  new Skin("MOCK_P04_CHAR_006","MOCK_P03_CHAR_G","怜","Culture/100331","rei"),
  new Skin("MOCK_P04_CHAR_007","MOCK_P03_CHAR_H","真步","Culture/101031","maho"),
  new Skin(null,null,"未配置角色",null,null)};
 static int IdentityIndex(string id){for(int i=0;i<Skins.Length-1;i++)if(id==Skins[i].member||id==Skins[i].battle)return i;return Skins.Length-1;}
 static int WeaponKind(int index){if(index>=7&&index<Skins.Length-1)return Skins[index].managedAffinity=="magic"?2:0;return index==5?0:index==4||index==6?2:index;}
 static int RoleIndex(int index){if(index>=7)return index>=Skins.Length-1||Skins[index].managedPosition=="middle"?1:Skins[index].managedPosition=="back"?2:0;return index==2||index==3||index==5?0:index==4||index==6?2:index;}
 static bool IsCaster(string id){return WeaponKind(IdentityIndex(id))==2;}
 void DrawIdentityPortrait(Unit unit,Vector2 foot,float height){
  var tex=ActorTexture(unit);var rect=new Rect(foot.x-height*.6f,foot.y-height,height*1.2f,height);
  if(tex)UiTexture(rect,tex,ScaleMode.ScaleToFit);else Type(rect,"未配置角色",16,Color.white);
 }
 void DrawWeaponContact(Unit actor,Vector2 center,float age,bool ub){
  if(actor.side=="ENEMY"){DrawAnimatedContact(center,age,false);return;}
  float duration=ub?.52f:.32f;if(age<0||age>=duration)return;
  float t=age/duration,scale=ub?1.4f:1;
  var kind=WeaponKind(IdentityIndex(actor.definition_id));
  Color tone=kind==0||kind==3?gold:kind==1?mint:new Color(.78f,.48f,1);
  tone.a=1-t;
  if(kind==0){
   // A curved sword trail with a bright leading edge.
   Vector2 prev=center+new Vector2(-47,30)*scale;
   for(int i=1;i<=9;i++){
    float f=i/9f;Vector2 next=center+new Vector2(-47+100*f,30-95*f+30*f*f+t*10)*scale;
    if(f>=t*.65f)Stroke(prev,next,(1+5*Mathf.Sin(f*Mathf.PI))*scale,tone);prev=next;
   }
  }else if(kind==1){
   var axis=new Vector2(56,-9)*scale;Stroke(center-axis*(1-t),center+axis*(.32f+t),4*scale,tone);
   Stroke(center-axis*.6f+new Vector2(0,5),center+axis*.22f,2*scale,tone);
  }else if(kind==2){
   for(int i=0;i<6;i++){
    float a=i*Mathf.PI/3+t*.65f;var dir=new Vector2(Mathf.Cos(a),Mathf.Sin(a));
    Stroke(center+dir*(6+24*t)*scale,center+dir*(21+38*t)*scale,3*scale,tone);
   }
  }else if(kind==3){
   for(int i=0;i<4;i++){float a=i*Mathf.PI/2+.4f;var d=new Vector2(Mathf.Cos(a),Mathf.Sin(a));Stroke(center+d*(7+10*t),center+d*(33+21*t),5*(1-t),gold);}
  }else return;
  Flare(center,scale*(67-40*t),new Color(tone.r,tone.g,tone.b,(1-t)*(1-t)),kind==2?"spark":"glint");
  var flash=new Color(1,.96f,.8f,(1-t)*(1-t));
  Stroke(center-new Vector2(0,11)*scale,center+new Vector2(0,11)*scale,2,flash);
  Stroke(center-new Vector2(12,0)*scale,center+new Vector2(12,0)*scale,2,flash);
 }
}
