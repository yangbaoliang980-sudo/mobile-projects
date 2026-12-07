using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 bool mazeReuseDeparture;
 void DawnActor(int hero,Vector2 foot,float height){
  var art=ManagedMemberArt(hero,"idle");
  if(art)UiTexture(new Rect(foot.x-height*.6f,foot.y-height,height*1.2f,height),art,ScaleMode.ScaleToFit);
  else if(Skins[hero].rig!=null&&animatedRigs.TryGetValue(Skins[hero].rig,out var rig))DrawRigFrame(rig,"idle",(Now*18)%rig.lookup["idle"].count,foot,height,true);
 }
 void DrawDawnGuildActor(int hero,Rect bounds){
  if(Skins[hero].rig==null||!animatedRigs.TryGetValue(Skins[hero].rig,out var rig))return;
  var clip=rig.lookup["idle"];
  float aspect=Screen.height/800f/(Screen.width/1200f);
  float scale=Mathf.Min(bounds.width/(clip.width*aspect),bounds.height/clip.height);
  float pivot=rig.right?clip.pivotX:clip.width-clip.pivotX;
  var foot=new Vector2(bounds.center.x+(pivot-clip.width*.5f)*scale*aspect,bounds.yMax-(clip.height-clip.pivotY)*scale);
  DrawRigFrame(rig,"idle",0,foot,scale*rig.pixelsHigh,true);
 }
 bool DawnCard(Rect r,string title,string icon){
  using(var studioGroup=UiGroup(r,title)){
   if(studioGroup!=null&&!studioGroup.visible)return false;
  Sheet(r,new Color(.95f,.97f,1,.92f));
  float art=Mathf.Min(98,r.height-20);
  Stamp(new Rect(r.x+12,r.center.y-art/2,art,art),icon);
  Type(new Rect(r.x+art+25,r.y,r.width-art-35,r.height),title,24,navy);
  return HubHit(r,title);
  }
 }
 int managedDawnRoute=-1;
 void DrawDawnLanding(){DrawAuthoredTemplate("dawn.landing",DawnLandingTemplateData());}
 void DrawDawnGuilds(){
  int unlocked=(int?)maze["difficulty_unlocked"]??1;mazeDifficulty=Mathf.Clamp(mazeDifficulty,1,unlocked);
  Type(new Rect(215,104,770,50),"请选择同行的公会",29,Color.white);
  var guilds=(JArray)maze["guilds"];
  int[][] portraits={new[]{2,0,1},new[]{6,1,4},new[]{5,3,0}};
  for(int i=0;i<guilds.Count;i++){
   var g=guilds[i];float x=65+i*365;var r=new Rect(x,177,340,463);Sheet(r,paper);
   Fill(new Rect(x+8,185,324,223),new Color(.78f,.86f,.94f));
   GUI.BeginGroup(new Rect(x+8,185,324,223));
   DrawDawnGuildActor(portraits[i%3][0],new Rect(8,26,128,184));
   DrawDawnGuildActor(portraits[i%3][2],new Rect(188,26,128,184));
   DrawDawnGuildActor(portraits[i%3][1],new Rect(82,8,160,209));
   GUI.EndGroup();
   Type(new Rect(x+15,410,310,42),(string)g["name"],26,navy);
   var rec=maze["guild_records"]?[(string)g["id"]];
   Type(new Rect(x+15,451,310,52),(string)g["description"],16,navy);
   string relics=string.Join("、",g["relics"].Values<string>().Select(key=>(string)maze["relic_catalog"][key]["name"]));
   Type(new Rect(x+15,504,310,30),"开局遗物 · "+relics,15,sky);
   Type(new Rect(x+15,536,221,38),rec==null?"尚无通关记录":"最高难度 "+rec["best_difficulty"]+" · "+rec["clears"]+" 次通关",16,sky);
   if(Tile(new Rect(x+246,537,65,36),"详情"))mazeInfo=g["name"]+"\n\n"+g["description"]+"\n\n出发候选："+g["initial_note"];
   if(Tile(new Rect(x+51,576,238,51),"选择",true)){mazeReuseDeparture=false;mazeGuild=(string)g["id"];mazeModal="出发确认";mazeConfirmAction="depart_preview";}
  }
  if(Tile(new Rect(65,670,440,52),mazePractice?"无奖励练习 · 不消耗护照":"奖励远征 · 消耗 1 护照"))mazePractice=!mazePractice;
  if(Tile(new Rect(800,670,330,52),"难度 "+mazeDifficulty+" / 已解锁 "+unlocked))mazeDifficulty=mazeDifficulty%unlocked+1;
 }
 void DrawDawnDepartureConfirm(){DrawAuthoredTemplate("dawn.departure",DawnDepartureTemplateData());}
 void DrawDawnRewards(){
  Type(new Rect(90,103,1020,50),"累计积分奖励 · 当前 "+maze["score"],30,Color.white);
  var entries=maze["objectives"].Where(x=>(string)x["kind"]=="score").ToArray();
  Sheet(new Rect(55,172,1090,498),paper);
  inRecordList=true;mazeScroll=GUI.BeginScrollView(new Rect(70,184,1060,471),mazeScroll,new Rect(0,0,1034,Mathf.Max(460,Mathf.CeilToInt(entries.Length/4f)*223)));
  for(int i=0;i<entries.Length;i++){
   var e=entries[i];int row=i/4,col=row%2==0?i%4:3-i%4;float x=12+col*254,y=12+row*223;
   if(i+1<entries.Length&&i%4<3)Fill(new Rect(x+(row%2==0?224:-30),y+94,42,8),sky);
   Sheet(new Rect(x,y,226,200),(bool)e["claimed"]?new Color(.80f,.86f,.93f):new Color(.93f,.97f,1));
   Type(new Rect(x+10,y+9,206,35),"积分 "+e["target"],23,navy);
   Type(new Rect(x+12,y+52,202,76),"金币 +"+e["coins"]+"\n强化碎片 +"+e["shards"],20,sky);
   bool ready=(bool)e["ready"];
   if(Tile(new Rect(x+15,y+142,196,43),(bool)e["claimed"]?"已领取":ready?"领取":"未达到",ready,ready))MazeRequest("claim_objective",(string)e["id"]);
  }
  GUI.EndScrollView();inRecordList=false;
  Type(new Rect(90,701,1020,50),"积分来自奖励远征结算；每档奖励只能领取一次。",20,mazeLight);
 }
}
