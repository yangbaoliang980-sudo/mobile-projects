using UnityEngine;
public partial class Brigade {
 Texture2D cardDiamond,cardLeaf;
 void EnsureCardDetails(){
  if(cardDiamond)return;
  cardDiamond=new Texture2D(24,28,TextureFormat.RGBA32,false){filterMode=FilterMode.Bilinear};
  for(int y=0;y<28;y++)for(int x=0;x<24;x++){
   float d=Mathf.Abs(x-11.5f)/10+Mathf.Abs(y-13.5f)/12;
   cardDiamond.SetPixel(x,y,d>1?Color.clear:d>.85f?new Color(.62f,.43f,.53f):d>.68f?Color.white:Color.Lerp(new Color(.87f,.25f,.51f),new Color(1,.70f,.82f),y/27f));
  }
  cardDiamond.Apply();
  cardLeaf=new Texture2D(48,36,TextureFormat.RGBA32,false){filterMode=FilterMode.Bilinear};
  for(int y=0;y<36;y++)for(int x=0;x<48;x++){
   float ring=Mathf.Abs(Vector2.Distance(new Vector2(x,y),new Vector2(16,17))-10);
   float leaf=Mathf.Abs((x-30)*(x-30)/150f+(y-24)*(y-24)/25f-1);
   bool shape=(x<26&&y>7&&ring<2)||(x>20&&leaf<.4f)||(x>8&&x<45&&Mathf.Abs(y-(12+.16f*x))<1.5f);
   cardLeaf.SetPixel(x,y,shape?new Color(.93f,.81f,.48f):Color.clear);
  }
  cardLeaf.Apply();
 }
 void CardCornerDiamond(Vector2 p){EnsureCardDetails();UiTexture(new Rect(p.x-10,p.y-12,20,24),cardDiamond);}
 void CardFiligree(Rect r){
  EnsureCardDetails();
  UiTexture(new Rect(r.x-2,r.y-2,36,25),cardLeaf);
  UiTextureUV(new Rect(r.xMax-34,r.y-2,36,25),cardLeaf,new Rect(1,0,-1,1));
  UiTextureUV(new Rect(r.x-2,r.yMax-23,36,25),cardLeaf,new Rect(0,1,1,-1));
  UiTextureUV(new Rect(r.xMax-34,r.yMax-23,36,25),cardLeaf,new Rect(1,1,-1,-1));
 }
 void CardIdentityBadges(Rect r,int key){
  int role=Mathf.Clamp(RoleIndex(key),0,2);
  Color tint=role==0?new Color(.86f,.34f,.40f):role==1?new Color(.33f,.52f,.80f):new Color(.29f,.68f,.48f);
  Fill(new Rect(r.x,r.y,r.height,r.height),tint);Fill(new Rect(r.x+2,r.y+2,r.height-4,r.height-4),Color.white);
  if(roleIcons[role])UiTexture(new Rect(r.x+3,r.y+3,r.height-6,r.height-6),roleIcons[role],ScaleMode.ScaleToFit);
  Art2Badge(new Rect(r.x+r.height+2,r.y,r.height,r.height),key);
 }
 void CardRibbon(Rect r,bool marked,bool hot){
  Color c=marked?new Color(.82f,.29f,.39f):new Color(.44f,.47f,.54f);
  if(hot)c=Color.Lerp(c,Color.white,.18f);
  Fill(new Rect(r.x-2,r.y-1,r.width+4,r.height-5),new Color(.94f,.85f,.61f));
  Fill(new Rect(r.x,r.y,r.width,r.height-5),c);
  for(int y=0;y<9;y++){float gap=y*r.width/18;Fill(new Rect(r.x,r.yMax-5+y,r.width/2-gap,1),c);Fill(new Rect(r.center.x+gap,r.yMax-5+y,r.width/2-gap,1),c);}
  Type(new Rect(r.x,r.y,r.width,r.height-4),marked?"★":"☆",23,marked?new Color(1,.85f,.30f):Color.white);
 }
 void CardOutlineText(Rect r,string text,int size,Color color,TextAnchor anchor=TextAnchor.MiddleLeft){
  for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++)if(x!=0||y!=0)Type(new Rect(r.x+x,r.y+y,r.width,r.height),text,size,new Color(.17f,.20f,.28f),anchor);
  Type(r,text,size,color,anchor);
 }
}
