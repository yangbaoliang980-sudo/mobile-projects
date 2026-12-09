using System;
using System.Collections;
using System.Linq;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 // 蓝图 §3：学习类入口收进「学习」聚合页；「强化」成为全员可强化项中枢。
 // 用浮层实现，避免改动 SetTab / LoadDesk 的既有 tab 路由与存档恢复逻辑。
 bool studyHubOpen,growthHubOpen;
 JObject growthHubState;bool growthHubLoading;string growthHubError;Vector2 growthHubScroll;
 void OpenGrowthHub(bool growth){if(growth){OpenCharacterSelection();return;}studyHubOpen=!growth;growthHubOpen=growth;growthHubScroll=Vector2.zero;if(growth)StartCoroutine(LoadGrowthHub());}
 IEnumerator LoadGrowthHub(){
  if(growthHubLoading)yield break;
  growthHubLoading=true;growthHubState=null;growthHubError=null;notice="";
  yield return Fetch("partyView",new JObject(),j=>growthHubState=j);
  if(growthHubState==null)growthHubError=notice!=""?notice:"无法读取角色成长，请重试。";
  growthHubLoading=false;
 }

 void DrawGrowthHub(){
  if(!studyHubOpen&&!growthHubOpen)return;
  if(Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)){studyHubOpen=growthHubOpen=false;Event.current.Use();return;}
  bool outer=GUI.enabled;GUI.enabled=true;
  Fill(new Rect(0,0,1200,800),new Color(.03f,.05f,.11f,.66f));
  var panel=new Rect(258,120,684,548);
  Sheet(panel,paper);
  Fill(new Rect(panel.x+3,panel.y+3,panel.width-6,50),sky);
  Type(new Rect(panel.x+3,panel.y+3,panel.width-6,50),studyHubOpen?"学习 · 记录与回顾":"强化 · 全员可强化项",26,Color.white);
  if(Tile(new Rect(panel.xMax-112,panel.y+9,100,36),"关闭")){studyHubOpen=growthHubOpen=false;GUI.enabled=outer;return;}
  if(studyHubOpen){
   string[] names={"旅团手记","学习报告","今日研习任务","词卡设置"};
   string[] notes={"按时间回顾远征与学习事件","查看每日学习统计与趋势","查看今日目标与完成进度","牌组、筛选与搜索设置"};
   for(int i=0;i<names.Length;i++){
    float y=panel.y+72+i*104;
    Sheet(new Rect(panel.x+24,y,panel.width-48,90),ivory);
    Type(new Rect(panel.x+40,y+8,420,34),names[i],21,navy,TextAnchor.MiddleLeft);
    Type(new Rect(panel.x+40,y+44,420,32),notes[i],15,sky,TextAnchor.MiddleLeft);
    if(Tile(new Rect(panel.xMax-190,y+22,152,48),"前往 ›",true)){
     studyHubOpen=false;
     if(i==0)Visit("手记");else if(i==1)Visit("学习报告");else if(i==2){OpenHomePanel(HomePanel.Missions);}else Visit("词卡");
    }
   }
   Type(new Rect(panel.x+24,panel.yMax-46,panel.width-48,30),"查看学习记录，安排下一次研习。",15,new Color(.42f,.50f,.60f));
  }else{
   if(growthHubLoading||growthHubState==null){
    Type(new Rect(panel.x+32,panel.y+150,panel.width-64,130),growthHubLoading?"正在读取角色成长…":growthHubError,19,navy);
    if(!growthHubLoading&&Tile(new Rect(panel.x+220,panel.y+310,244,50),"重试读取",true))StartCoroutine(LoadGrowthHub());
    GUI.enabled=outer;return;
   }
   var members=(growthHubState["roster"] as JArray)?.ToArray()??new JToken[0];
   Type(new Rect(panel.x+24,panel.y+64,panel.width-48,28),"角色    ·    等级    ·    状态    ·    点击前往等级强化",15,sky,TextAnchor.MiddleLeft);
   growthHubScroll=GUI.BeginScrollView(new Rect(panel.x+24,panel.y+100,panel.width-48,370),growthHubScroll,new Rect(0,0,panel.width-70,Mathf.Max(370,members.Length*74)));
   bool priorRecordList=inRecordList;inRecordList=true;
   int shown=0;
   foreach(var m in members){
    int k=HeroIndex(m);float y=shown*74;shown++;
    string id=(string)m["character_id"];var up=growthHubState["nav"]?["upgrades"]?[id];var next=growthHubState["learning_view"]?["previews"]?[id]?["after"];
    bool can=next!=null&&next.Type!=JTokenType.Null&&(bool?)up?["eligible"]==true&&((int?)growthHubState["economy"]?["balance"]??0)>=((int?)up?["amount"]??int.MaxValue);
    Sheet(new Rect(0,y,614,64),can?new Color(1,.96f,.84f,.94f):ivory);
    if(can)Fill(new Rect(0,y,5,64),gold);
    Type(new Rect(16,y+6,240,30),heroNames[k],20,navy,TextAnchor.MiddleLeft);
    Type(new Rect(16,y+34,240,24),"Lv."+m["level"],14,sky,TextAnchor.MiddleLeft);
    Type(new Rect(266,y+8,180,48),can?"可强化":"当前不可强化",16,can?new Color(.70f,.42f,.06f):new Color(.50f,.56f,.63f),TextAnchor.MiddleLeft);
    if(Tile(new Rect(458,y+10,150,44),"前往强化")){
     growthHubOpen=false;featured=k;lastRoster=k;rosterOpen=false;culturePage=1;desk=true;camp=true;SetTab("队伍");
    }
   }
   inRecordList=priorRecordList;GUI.EndScrollView();
   Type(new Rect(panel.x+24,panel.yMax-62,panel.width-48,42),"共 "+members.Length+" 名角色 · 滚动查看全部角色与等级强化条件",14,new Color(.42f,.50f,.60f));
  }
  GUI.enabled=outer;
 }
 // 实机截图验证通道：仅当 YL_P1_UI_QA=1 时触发，与项目既有 YL_*_QA 惯例一致。
 // 输出主页 / 角色一览 / 属性面板 / 学习聚合页四张图到 YL_PRESENTATION_CAPTURE。
 IEnumerator RunP1UiQA(){
  string dir=System.Environment.GetEnvironmentVariable("YL_PRESENTATION_CAPTURE");
  if(string.IsNullOrEmpty(dir)){Debug.Log("P1_UI_QA: 需要 YL_PRESENTATION_CAPTURE 目录");yield break;}
  System.IO.Directory.CreateDirectory(dir);
  yield return new WaitForSecondsRealtime(1.5f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p1-home.png"));yield return new WaitForSecondsRealtime(.5f);
  // 官方对应 #2：体力「+」真实恢复信息浮层（只展开只读浮层，不消耗/补充任何资源）
  staminaInfo=true;yield return new WaitForSecondsRealtime(.5f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-stamina.png"));yield return new WaitForSecondsRealtime(.4f);
  staminaInfo=false;
  // 官方对应 #5：活动轮播容器（切换真实关卡名，不产生任何资源变化）
  homeBannerPage=1;yield return new WaitForSecondsRealtime(.5f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-banner.png"));yield return new WaitForSecondsRealtime(.4f);
  homeBannerPage=0;
  Visit("角色");while(busy)yield return null;yield return new WaitForSecondsRealtime(.8f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p1-roster.png"));yield return new WaitForSecondsRealtime(.5f);
  // 官方对应 #11/#29：属性筛选（真实 character_affinity，选中「火」）
  rosterAffinity=1;yield return new WaitForSecondsRealtime(.6f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-affinity.png"));yield return new WaitForSecondsRealtime(.4f);
  rosterAffinity=0;
  rosterOpen=false;OpenMember(0);culturePage=0;yield return new WaitForSecondsRealtime(.9f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p1-stats.png"));yield return new WaitForSecondsRealtime(.5f);
  OpenGrowthHub(false);yield return new WaitForSecondsRealtime(.5f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p1-studyhub.png"));yield return new WaitForSecondsRealtime(.5f);
  studyHubOpen=growthHubOpen=false;
  // P0 补齐验证：装备仓库页（稀有度角标 / 清单式 Rank 条件 / 缺料红字）
  OpenEquipmentInventory(0);while(busy)yield return null;yield return new WaitForSecondsRealtime(.8f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-equipment.png"));yield return new WaitForSecondsRealtime(.5f);
  // A2：装备强化确认页（只读渲染自检：仅设置渲染字段，不执行任何养成命令、不写存档）
  if(equipmentItems!=null&&equipmentItems.Length>0){
   equipmentConfirmOp="equipmentUpgrade";
   equipmentConfirmItem=equipmentItems[0].item_id;
   equipmentConfirm="强化 Lv.1 → Lv.2 · 远征强化晶石 5\n属性差值来自后端真实预览\n（QA 渲染自检，未执行任何操作）";
   yield return new WaitForSecondsRealtime(.6f);
   ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-equipment-upgrade.png"));yield return new WaitForSecondsRealtime(.4f);
   equipmentConfirm=null;equipmentConfirmOp=null;equipmentConfirmItem=null;
  }
  // 材料账本页（真实 equipment_ledger）
  equipmentLedgerPage=true;equipmentGrowthPage=false;equipmentBlossomPage=false;equipmentActivityPage=false;
  yield return new WaitForSecondsRealtime(.6f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-ledger.png"));yield return new WaitForSecondsRealtime(.4f);
  equipmentLedgerPage=false;
  // 才能开花 / 专属装备页（只切页签，不执行任何养成操作，不写存档）
  equipmentBlossomPage=true;equipmentGrowthPage=false;equipmentLedgerPage=false;
  yield return new WaitForSecondsRealtime(.6f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-blossom.png"));yield return new WaitForSecondsRealtime(.5f);
  // 官方对应 #26 定制确认页：仅设置渲染字段，不执行养成命令、不写存档。
  equipmentConfirmOp="blossom";
  equipmentConfirm="★1 → ★2 · 记忆碎片 0 / 20\n生命 +20 / 攻击 +3 / 防御 +2 永久生效\n（QA 渲染自检，未执行任何操作）";
  yield return new WaitForSecondsRealtime(.6f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-blossom-confirm.png"));yield return new WaitForSecondsRealtime(.4f);
  equipmentConfirm=null;equipmentConfirmOp=null;
  equipmentBlossomPage=false;
  // 四类技能（UB / 技能1 / 技能2 / EX）紧凑四行验证
  equipmentGrowthPage=true;yield return new WaitForSecondsRealtime(.6f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-skills.png"));yield return new WaitForSecondsRealtime(.5f);
  equipmentGrowthPage=false;
  // 旅团活动页（每日任务 + 词卡招募），只切页签不执行任何领取或招募操作
  equipmentActivityPage=true;yield return new WaitForSecondsRealtime(.6f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-activities.png"));yield return new WaitForSecondsRealtime(.5f);
  equipmentActivityPage=false;
  // 战力飘字渲染自检：只设置渲染字段，不写存档、不产生任何养成变化或统计。
  powerFloatNote="渲染自检";powerFloatDelta=128;powerFloatUntil=Now+2.4f;
  yield return new WaitForSecondsRealtime(.35f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-powerfloat.png"));yield return new WaitForSecondsRealtime(.4f);
  powerFloatUntil=0;
  // 关卡详情队伍总战力
  equipmentOpen=false;OpenStageDetails(0);yield return new WaitForSecondsRealtime(.8f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p0-stage.png"));yield return new WaitForSecondsRealtime(.4f);
  stageDetails=false;
  // P2 队伍编成：自动编队 / 战力排序 / 前中后标签 / 队长标识
  Visit("角色");while(busy)yield return null;
  OpenMember(0);culturePage=2;yield return new WaitForSecondsRealtime(.9f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p2-formation.png"));yield return new WaitForSecondsRealtime(.4f);
  // 官方对应 #28/#29：8 列候选网格 + 属性循环筛选
  formationAffinity=1;yield return new WaitForSecondsRealtime(.5f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p2-formation-affinity.png"));yield return new WaitForSecondsRealtime(.4f);
  formationAffinity=0;
  // A3：主页圆钮红点专项（真实计数驱动；计数为 0 的圆钮不显示红点）
  equipmentOpen=false;stageDetails=false;Visit("主页");while(busy)yield return null;
  yield return new WaitForSecondsRealtime(.8f);
  ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(dir,"p3-reddot.png"));yield return new WaitForSecondsRealtime(.4f);
  // A3：把截图里的红点对应的真实计数一并落盘，便于逐个核对「哪个圆钮、因为什么亮」。
  System.IO.File.WriteAllText(System.IO.Path.Combine(dir,"p3-reddot.json"),JsonConvert.SerializeObject(new{
   missions_claimable=(int?)playerProfile?["missions_claimable"]??0,
   missions_pending=(int?)playerProfile?["missions_pending"]??0,
   growth_ready=(int?)playerProfile?["growth_ready"]??0,
   recruit_ready=(int?)playerProfile?["recruit_ready"]??0}));
  Debug.Log("P1_UI_QA_COMPLETE: screenshots written to "+dir);
 }
}
