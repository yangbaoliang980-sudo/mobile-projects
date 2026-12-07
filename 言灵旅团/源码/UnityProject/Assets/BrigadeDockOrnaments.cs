using UnityEngine;

public partial class Brigade {
 void DockDiamond(Vector2 p){
  var a=p+new Vector2(0,-12);var b=p+new Vector2(10,0);var c=p+new Vector2(0,12);var d=p-new Vector2(10,0);
  Stroke(a,b,4,Color.white);Stroke(b,c,4,Color.white);Stroke(c,d,4,Color.white);Stroke(d,a,4,Color.white);
  for(int y=-9;y<=9;y++)Fill(new Rect(p.x-(9-Mathf.Abs(y))*.8f,p.y+y,(9-Mathf.Abs(y))*1.6f,1),new Color(.94f,.38f,.59f));
 }
 void DrawDockCrystal(Rect r){
  // Faceted menu emblem in the established blue/gold palette; no character placeholder.
  Vector2 top=new Vector2(r.center.x,r.y),left=new Vector2(r.x,r.y+r.height*.44f),right=new Vector2(r.xMax,r.y+r.height*.44f),bottom=new Vector2(r.center.x,r.yMax);
  for(int y=0;y<r.height;y++){
   float t=y/r.height,half=r.width*.5f*(t<.44f?t/.44f:(1-t)/.56f);
   Fill(new Rect(r.center.x-half,r.y+y,half,1.2f),Color.Lerp(new Color(.22f,.71f,.95f),new Color(.08f,.30f,.67f),t));
   Fill(new Rect(r.center.x,r.y+y,half,1.2f),Color.Lerp(new Color(.12f,.35f,.76f),new Color(.12f,.62f,.90f),t));
  }
  Vector2[] p={top,right,bottom,left,top};
  for(int i=0;i<4;i++){Stroke(p[i],p[i+1],5,Color.white);Stroke(p[i],p[i+1],2,new Color(.22f,.29f,.57f));}
  Stroke(top,bottom,1.5f,new Color(.68f,.90f,1));Stroke(left,right,1.5f,new Color(.68f,.90f,1));
  Stroke(left,bottom-new Vector2(0,18),1,new Color(.68f,.90f,1));Stroke(right,bottom-new Vector2(0,18),1,new Color(.68f,.90f,1));
 }
}
