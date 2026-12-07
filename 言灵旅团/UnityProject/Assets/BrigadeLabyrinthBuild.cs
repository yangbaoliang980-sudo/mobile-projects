using System;
using System.Linq;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 int mazeMemberFilter,mazeMemberSort,mazeRelicFilter;
 bool mazeOwnedOnly;
 Vector2 mazeHistoryScroll;
 void ShowMazeRelicAdvice(){
  var run=MazeRun;if(run==null)return;
  var members=run["members"].Values<string>().ToArray();
  bool healer=members.Any(id=>MazeRoleKey(id)=="heal"||MazeRoleKey(id)=="self_heal");
  bool front=members.Any(id=>MazeRoleMatches(id,1));
  var lines=new List<string>{"遗物选择建议 · 当前名册与系列缺口", "建议不是伤害模拟；角色需编入队伍才能发挥技能。"};
  foreach(string key in run["choices"].Values<string>()){
   var relic=maze["relic_catalog"][key];string series=(string)relic["series"];
   int points=(int)run["series"][series],after=points+(int)relic["points"];
   var crossed=new[]{4,9,15}.Where(t=>points<t&&after>=t).ToArray();
   var reasons=new List<string>();
   if(crossed.Length>0)reasons.Add("优先考虑：立即激活 "+maze["series_names"][series]+" "+string.Join("、",crossed.Select(t=>t.ToString()))+" 点效果");
   else {int next=new[]{4,9,15}.FirstOrDefault(t=>t>after);reasons.Add(next>0?"选后距离 "+maze["series_names"][series]+" "+next+" 点还差 "+(next-after):"此系列各档均已激活，主要比较遗物自身效果");}
   if((int?)relic["healing"]>0)reasons.Add(healer?"名册已有治疗能力，可增强对应恢复效果":"名册尚无治疗角色，治疗加成目前收益受限");
   if(!front&&((int?)relic["hp"]>0||(int?)relic["shield"]>0))reasons.Add("当前名册缺少前卫，可补充生命或护盾保障");
   if((int?)relic["lifesteal"]>0)reasons.Add("普通行动带来恢复，适合补充持续作战能力");
   if((int?)relic["attack"]>0||(int?)relic["normal"]>0)reasons.Add("直接提高已接入的攻击或普通行动伤害");
   lines.Add("\n"+relic["name"]+"\n"+string.Join("\n",reasons));
  }
  lines.Add("阅读说明后自行选择；不会代选或消耗学习卡。");
  mazeInfo=string.Join("\n",lines);
 }
 string MazeDecisionText(JToken source){
  var rows=source?["decisions"] as JArray;
  if(rows==null||rows.Count==0)return "暂无选择记录。旧版本已完成的选择无法追溯，新选择会从此开始保存。";
  return string.Join("\n\n",rows.Select((row,i)=>{
   string choice=(string)row["choice_name"];
   if(string.IsNullOrEmpty(choice))choice="旧记录选项 "+row["choice"];
   string result=(i+1)+". 区域 "+row["area"]+" · "+row["label"]+" · "+choice+"\n金币 "+row["money_before"]+" → "+row["money_after"];
   var members=row["members"].Values<string>().ToArray();if(members.Length>0)result+="\n加入："+string.Join("、",members.Select(MazeName));
   var relics=row["relic_names"].Values<string>().ToArray();if(relics.Length>0)result+="\n遗物："+string.Join("、",relics);
   if((int?)row["promised_money"]>0)result+="\n约定挑战报酬 "+row["promised_money"]+"（此处为选择时约定，不代表已经领取）";
   return result;
  }));
 }
 void ShowMazeHistory(JToken record){
  var lines=new List<string>{"远征记录 · 难度 "+record["difficulty"]+" · "+((bool?)record["practice"]==true?"练习":(bool?)record["returned"]==true?"提前归还":"远征结束"),
   "永久积分 "+record["score"]+" · 宝箱 "+record["chests"],"结束时间："+((string)record["completed_at"]??"旧记录未保存时间")};
  lines.Add("成员："+string.Join("、",record["members"].Values<string>().Select(MazeName)));
  // 009: the identifiers are kept on the record so a past run can be explained.
  lines.Add("公会："+(record["guild_name"]?.ToString()??record["guild"]?.ToString()??"旧记录未保存"));
  lines.Add("局号 "+(record["id"]?.ToString()??"旧记录未保存")+" · 路线种子 "+(record["seed"]?.ToString()??"旧记录未保存"));
  lines.Add("规则 "+(record["rules_version"]?.ToString()??"旧记录未保存")+" · 战斗 "+(record["combat_version"]?.ToString()??"旧记录未保存")+" · 存档 v"+(record["save_version"]?.ToString()??"?"));
  var names=record["relic_names"]?.Values<string>()??record["relics"].Values<string>().Select(id=>(string)maze["relic_catalog"]?[id]?["name"]??id);
  lines.Add("遗物："+string.Join("、",names));
  if(record["score_detail"] is JObject score){
   lines.Add("参考积分 "+score["total"]+" · 倍率 ×"+score["multiplier"]);
   string[] keys={"traversal","recruits","relics","normal","extreme","hell","boss"},labels={"踏破","招募","遗物","普通战","强敌战","HELL","首领"};
   for(int i=0;i<keys.Length;i++)lines.Add(labels[i]+"："+(score["parts"]?[keys[i]]?.ToString()??"0"));
  }
  lines.Add("物品："+string.Join("、",record["loot"].GroupBy(x=>(string)x["name"]).Select(g=>g.Key+" ×"+g.Sum(x=>(int)x["amount"]))));
  if(record["route"] is JArray route)lines.Add("路线：\n"+string.Join(" → ",route.Select(n=>"A"+((int)n["area"]+1)+" "+MazeKind((string)n["kind"])+((string)n["status"]=="pass"?"（跳过）":""))));
  else lines.Add("旧记录未保存详细路线；已有积分和奖励保持原样。");
  lines.Add("选择与交易记录：\n"+MazeDecisionText(record));
  mazeInfo=string.Join("\n",lines);
 }
 string MazeRoutePreview(JToken node){
  var nodes=MazeRun["areas"][(int)MazeRun["area"]].ToArray();
  var next=node["next"].Values<string>().Select(id=>nodes.First(n=>(string)n["id"]==id)).ToArray();
  string route=next.Length==0?"此区域终点":"后续可达："+string.Join(" / ",next.Select(n=>MazeKind((string)n["kind"])));
  string advice=MazeTeamAdvice(MazeRun["members"].Values<string>());
  string teamLine=advice==""?"":"\n队伍提示："+advice;
  string risk=(string)node["kind"]=="hell"?"HELL：敌方生命高于强敌，胜利给三个宝箱与遗物三选一。"+teamLine:(string)node["kind"]=="extreme"?"强敌生命与奖励更高；可先招募或凑系列。"+teamLine:(string)node["kind"]=="boss"?"首领不可跳过，最多三队接力。"+teamLine:(string)node["kind"]=="shop"?"当前金币 "+MazeRun["money"]+"；刷新货架需300。":"";
  return route+(risk==""?"":"\n"+risk);
 }
 string[] MazeRoleFilters=>new[]{"全部定位","前卫","治疗/护盾","输出"};
 string MazeRoleKey(string id)=>(string)maze?["character_profiles"]?[id]?["role_key"]??"";
 bool MazeRoleMatches(string id,int filter){
  string role=MazeRoleKey(id);
  return filter==0||filter==1&&(role=="self_heal"||role=="self_shield")||filter==2&&(role=="heal"||role=="party_shield")||filter==3&&(role=="blast"||role=="strike");
 }
 string MazeTeamAdvice(IEnumerable<string> ids){
  var list=ids.ToArray();var missing=new List<string>();
  if(!list.Any(id=>MazeRoleMatches(id,1)))missing.Add("前卫");
  if(!list.Any(id=>MazeRoleMatches(id,2)))missing.Add("治疗或护盾");
  if(!list.Any(id=>MazeRoleMatches(id,3)))missing.Add("输出");
  return list.Length==0?"队伍为空，请选择至少一名伙伴":missing.Count>0?"可补充："+string.Join("、",missing):"前卫、支援、输出职责已覆盖";
 }
 void RecommendMazeTeam(){
  var reserved=new HashSet<string>(mazeTeams.Where((t,i)=>i!=mazeTeam).SelectMany(t=>t));
  var pool=MazeRun["members"].Values<string>().Where(id=>!reserved.Contains(id)).ToList();
  var choice=new List<string>();
  foreach(int role in new[]{1,2,3}){
   string found=pool.Where(id=>!choice.Contains(id)&&MazeRoleMatches(id,role)).OrderByDescending(id=>(int?)MazeMember(id)?["stats"]?["attack"]??0).FirstOrDefault();
   if(found!=null)choice.Add(found);
  }
  foreach(string id in pool.OrderByDescending(id=>(int?)MazeMember(id)?["stats"]?["attack"]??0))if(choice.Count<5&&!choice.Contains(id))choice.Add(id);
  // Front to back: front-line protection, support, then damage. No cross-team theft.
  mazeTeams[mazeTeam]=choice.OrderBy(id=>MazeRoleMatches(id,1)?0:MazeRoleMatches(id,2)?1:2).ToList();
  mazeStartRequest=null;SaveMazeFormation();
 }
 void DrawDawnBuild(){
  Fill(new Rect(0,0,1200,800),new Color(0,0,0,.68f));DawnWindow(new Rect(230,80,740,640),"本局系列加成");
  var rows=((JObject)MazeRun["series"]).Properties().ToArray();
  for(int i=0;i<rows.Length;i++){
   var row=rows[i];int pts=(int)row.Value;float y=153+i*85;
   DawnSoftPanel(new Rect(258,y,684,73),new Color(.88f,.91f,.97f),12);
   Type(new Rect(276,y+8,170,55),maze["series_names"][row.Name]+"　"+pts,26,navy,TextAnchor.MiddleLeft);
   for(int n=0;n<3;n++){int threshold=new[]{4,9,15}[n];Type(new Rect(465+n*97,y+14,90,45),threshold+(pts>=threshold?" ✓":""),22,pts>=threshold?sky:new Color(.48f,.5f,.57f));}
   if(Tile(new Rect(790,y+13,130,47),"效果详情"))OpenMazeSeries(row.Name);
  }
  if(Tile(new Rect(280,636,290,57),"属性与触发汇总")){mazeSeries=null;ShowMazeBuildDetails();}
  if(Tile(new Rect(630,636,290,57),"关闭"))mazeSeries=null;
 }
 void ShowMazeBuild(){mazeSeries="all";}
 void ShowMazeBuildDetails(){
  var run=MazeRun;if(run==null)return;var b=run["build_bonuses"];
  string[] keys={"hp","attack","normal","damage_boost","additional_damage","all_damage_boost","healing","shield","lifesteal","guard_reduction"};
  string[] names={"最大生命","攻击","普通行动伤害","会心主伤害","会心追加伤害","所有主伤害","治疗","行动护盾（攻击比例）","吸血","受伤减免"};
  var lines=new List<string>{"本局构筑 · 装备属性之后应用生命/攻击加成"};
  for(int i=0;i<keys.Length;i++){int n=(int?)b?[keys[i]]??0;if(n!=0)lines.Add(names[i]+" +"+n+"%");}
  int money=(int?)b?["money_normal_bp"]??0;if(money>0)lines.Add("金币提供普通行动增伤 +"+(money/100f).ToString("0.##")+"%");
  if((bool?)b?["guard_spirit"]==true)lines.Add("守备斗志已启用：受击/友方护盾积累，战内上限50");
  if((bool?)b?["guard_recovery"]==true)lines.Add("每名角色每场可免于一次致命伤并回复生命");
  if((bool?)b?["poison"]==true)lines.Add("全体中毒：每"+b["dot_interval"]+"次学习行动结算");
  if((bool?)b?["curse"]==true)lines.Add("全体诅咒：每"+b["dot_interval"]+"次学习行动结算");
  lines.Add("系列进度：");
  foreach(var p in ((JObject)run["series"]).Properties()){
   int n=(int)p.Value,next=new[]{4,9,15}.FirstOrDefault(v=>v>n);
   lines.Add(maze["series_names"][p.Name]+" "+n+" 点 · "+(next==0?"全部阈值已达成":"下档 "+next+"，还差 "+(next-n)));
  }
  lines.Add("以上均来自本局规则；不同乘区分别计算，并非百分比全部相加。四卡与 UB 学习条件不变。");
  mazeInfo=string.Join("\n",lines);
 }
 void ShowMazeMember(string id){
  var m=MazeMember(id);var p=maze["character_profiles"]?[id];
  mazeInfo=MazeName(id)+" · "+p?["role"]+"\n基础生命 "+m?["stats"]?["max_hp"]+" · 攻击 "+m?["stats"]?["attack"]+" · 防御 "+m?["stats"]?["defense"]+"\n（此处为角色基础成长，装备与本局加成另计）\n\n"+p?["effect"]+"\n行动循环："+p?["cycle"]+"\n\n"+p?["detail"];
  var preview=maze["member_previews"]?[id];
  if(preview!=null){
   var lines=new List<string>{MazeName(id)+" · "+p?["role"],"Rank "+preview["rank"]+" · 已穿戴 "+preview["equipped"]+" / 6"};
   string[] keys={"max_hp","attack","defense"},names={"生命","攻击","防御"};
   for(int i=0;i<keys.Length;i++){
    var s=preview["stats"][keys[i]];
    lines.Add(names[i]+" "+s["total"]+" =（基础 "+s["base"]+" + Rank保留 "+s["rank"]+" + 装备 "+s["equipment"]+"）× "+s["percent"]+"%（向下取整）");
   }
   lines.Add("此为下一场入场属性预览；当前战斗继续使用入场快照。伤害、治疗等战内乘区请查看本局构筑。");
   lines.Add("技能等级：技能1 "+preview["skills"]["skill1"]+" · 技能2 "+preview["skills"]["skill2"]+" · UB "+preview["skills"]["ub"]);
   lines.Add(p?["effect"]+"\n行动循环："+p?["cycle"]+"\n\n"+p?["detail"]);
   mazeInfo=string.Join("\n",lines);
  }
 }
}
