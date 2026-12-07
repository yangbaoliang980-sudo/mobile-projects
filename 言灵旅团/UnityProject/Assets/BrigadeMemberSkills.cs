using System.Linq;
using UnityEngine;
public partial class Brigade {
 int memberGuide=-1;
 static readonly string[] guideTopics={"等级强化","队伍阵位","词卡评分","Union Burst"};
 static readonly string[] guideDescriptions={
  "在等级强化页核对累计经验、下一等级所需经验和训练代币。达到条件后，确认窗口会列出本次花费。",
  "队友依编队位置行动，跳过倒地角色。在队伍阵位页选中成员前移，可在我的队伍中登记常用顺序。",
  "每次普通行动使用四张词卡。上滑良好，下滑忘记，均展示背面。第四张背面展示后按「卡片与战斗节奏」设置保留撤回时间，倒计时结束自动攻击。倒计时内可按 配置的撤回快捷键 撤回。",
  "每位队员单独累计答对数。满十张后点头像进入 UB 独立四卡。末张背面展示后按「卡片与战斗节奏」设置保留撤回时间，随后自动释放，再恢复原有普通卡。"
 };
 void DrawMemberGuide(){
  if(memberGuide<0)return;
  Fill(new Rect(0,0,1200,800),new Color(.03f,.04f,.10f,.68f));
  Sheet(new Rect(90,93,1020,605),paper);Fill(new Rect(98,101,1004,51),sky);
  Type(new Rect(105,105,990,43),"玩法",26,Color.white);
  if(memberGuide==0){
   Type(new Rect(128,184,944,50),"选择要查看的主题",22,navy);
   for(int i=0;i<guideTopics.Length;i++)
    if(Tile(new Rect(151+(i%2)*467,260+(i/2)*98,426,67),guideTopics[i]))memberGuide=i+1;
  }else if(memberGuide==5){
   var member=Roster().First(m=>HeroIndex(m)==featured);var up=view["nav"]["upgrades"][(string)member["character_id"]];
   int xp=Mathf.Max(0,((int?)up["requires_xp_total"]??0)-((int?)up["xp_total"]??0));
   int coins=Mathf.Max(0,((int?)up["amount"]??0)-(int)view["economy"]["balance"]);
   Type(new Rect(170,205,860,63),heroNames[featured]+"强化所需资源",27,navy);
   Type(new Rect(200,276,800,140),"距下一级还差    经验 "+xp+"    训练代币 "+coins+"\n完成词卡远征后结算，请在冒险关卡核对首通状态。",21,navy);
   if(Tile(new Rect(466,464,268,62),"前往冒险",true)){memberGuide=-1;Visit("冒险");}
  }else{
   FaceBox(new Rect(182,254,110,114),1);
   Type(new Rect(335,221,640,58),guideTopics[memberGuide-1],26,sky,TextAnchor.MiddleLeft);
   Type(new Rect(335,290,624,192),guideDescriptions[memberGuide-1],22,navy,TextAnchor.MiddleLeft);
  }
  if(Tile(new Rect(466,591,268,62),memberGuide==0||memberGuide==5?"关闭":"返回主题"))memberGuide=memberGuide==0||memberGuide==5?-1:0;
 }
 int skillDetail=-1;
 string MemberAttackName(){int kind=WeaponKind(featured);return kind==0?"长剑斩击":kind==1?"长枪突刺":kind==3?"拳套连击":"法杖弹道";}
 void DrawMemberSkills(){
  Type(new Rect(619,168,530,45),"角色技能",26,navy,TextAnchor.MiddleLeft);
  for(int i=0;i<2;i++){
   float y=242+165*i;Sheet(new Rect(618,y,540,130),paper);
   FaceBox(new Rect(634,y+18,83,84),featured);
   Type(new Rect(730,y+12,258,34),i==0?"Union Burst":"普通攻击",16,sky,TextAnchor.MiddleLeft);
   Type(new Rect(730,y+50,258,45),i==0?heroNames[featured]+" · UB":MemberAttackName(),21,navy,TextAnchor.MiddleLeft);
   if(Tile(new Rect(992,y+47,145,51),"详情"))skillDetail=i;
  }
 }
 void DrawSkillDetail(){
  if(skillDetail<0)return;
  Fill(new Rect(0,0,1200,800),new Color(.03f,.04f,.10f,.67f));Sheet(new Rect(278,107,644,568),paper);
  Fill(new Rect(285,115,630,49),sky);Type(new Rect(290,117,620,42),"技能详情",26,Color.white);
  FaceBox(new Rect(322,191,85,88),featured);
  Type(new Rect(430,198,432,68),skillDetail==0?heroNames[featured]+" · UB":MemberAttackName(),26,navy,TextAnchor.MiddleLeft);
  string info=skillDetail==0?"答对累计满 10 张，点击头像进入独立四卡。末张背面展示及撤回倒计时结束后，以普攻 200% 为基础自动攻击，并按角色附加治疗或护盾，再恢复原普通卡。":"依编队顺序行动。第四张背面展示及撤回倒计时结束后自动攻击一次，目标为首位存活敌人。新关卡中自动轮换角色技能：治疗、护盾或追加攻击，仍需完成四张词卡。倒计时内可按 配置的撤回快捷键 撤回。";
  Type(new Rect(321,300,558,128),info,20,navy,TextAnchor.MiddleLeft);
  Type(new Rect(321,434,558,28),"四卡评分 · 伤害倍率",17,sky,TextAnchor.MiddleLeft);
  for(int i=0;i<5;i++){
   float x=321+i*113;
   Fill(new Rect(x,471,106,76),new Color(.89f,.93f,.96f,1f));
   Fill(new Rect(x+12,507,82,1),new Color(.72f,.81f,.87f,.65f));
   Type(new Rect(x+4,477,98,26),"正确 "+i+" 张",16,sky);
   Type(new Rect(x+4,511,98,31),(i==0?70:100+i*10)+"%",23,navy);
  }
  if(Tile(new Rect(468,586,264,56),"关闭"))skillDetail=-1;
 }
}
