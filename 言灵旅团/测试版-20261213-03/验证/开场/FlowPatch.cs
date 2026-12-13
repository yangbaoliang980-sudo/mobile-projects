using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

public static class FlowPatch {
    static void Before(MethodDefinition a, Instruction at,params Instruction[] block) {
        var il=a.Body.GetILProcessor();
        foreach(var ins in block)il.InsertBefore(at,ins);
    }
    // Keep branch destinations in the pinned client, including the loop head.
    static void Replace(Instruction first,Instruction last,MethodDefinition method) {
        first.OpCode=OpCodes.Ldloc_1;first.Operand=null;
        for(var i=first.Next;i!=last;i=i.Next){i.OpCode=OpCodes.Nop;i.Operand=null;}
        last.OpCode=OpCodes.Call;last.Operand=method;
    }
    static string Revise(string s,string fn) {
        if(fn=="DrawDuelCollection" || fn=="DrawLibraryDialog" || fn=="DrawBattleFields")s=s.Replace("▾","v");
        if(fn=="ShowMazeMember")s=s.Replace(" + 装备 "," + 装备等 ").Replace("装备与本局","其他养成与本局");
        if(fn=="ShowMazeBuildDetails")s=s.Replace("装备属性之后","养成属性之后");
        if(fn=="DrawCardDuel" || fn=="DrawReportCard" || fn=="ReportList" || fn=="DrawSettingsHub" || fn==".cctor")
            s=s.Replace("卡牌对决","月庭对决");
        if(s.StartsWith("每次普通行动使用四张"))return "冒险和黎明界的新战斗中，每翻看并评完一张词卡，就轮到一名伙伴出手。上滑良好，下滑忘记。两种评分都能战斗，请按记忆如实选择。撤回时间可在节奏设置中调整。";
        if(s.StartsWith("每位队员单独累计答对数"))return "每次普通行动为出手者蓄力 4 点。满 10 点时点头像，消耗 10 点发动必杀，余量保留。必杀不发词卡。已翻面时先完成当前评分，演出结束后再接续普通行动。";
        if(s.StartsWith("答对累计满 10 张"))return "每位伙伴独立蓄力。满 10 点后，点亮起的头像发动必杀，余量保留。可连续预约多位伙伴。必杀不消耗词卡，放完回到原来的行动。";
        if(s.StartsWith("依编队顺序行动。第四张"))return "新战斗中，每评一张，当前伙伴就出手一次。忘记或良好都会蓄力，按实际记忆评分即可。根据伙伴和轮次触发攻击、治疗或护盾。";
        if(s.StartsWith("主线首组至多 4 张"))return "新战斗中一张词卡对应一次普通行动，必杀不再需要词卡。缺卡时可保存回营。";
        if(s.StartsWith("RPG 战斗的四个"))return "冒险与黎明界新局每次只发一张词卡，原多卡快捷键兼容旧局。月庭对决使用专用评分键。";
        if(fn.Contains("LoadEntryStudyHint") && s.StartsWith("约 "))return "随阵容变化";
        return s.Replace("四卡评分 · 伤害倍率","新战斗 · 行动与必杀")
          .Replace("保存后用于新战斗，每次从符合条件的不同笔记中随机发四张。","保存后用于新战斗，每次从符合条件的笔记中发一张词卡。")
          .Replace(" · 完成四张词卡后释放 UB"," · 必杀发动").Replace("完成四张词卡后行动","评分后行动")
          .Replace("四张已完成 · 正在出手","评分完成 · 正在出手").Replace("四张后释放","消耗 10 点")
          .Replace("/4 · 正确 "," · 良好 ").Replace("评分已入账 · 本组完成","评分已记录 · 伙伴出手")
          .Replace("四卡评分、技能顺序","评分、技能顺序").Replace("，完成四张词卡后执行","，无需额外词卡")
          .Replace("答对累计满十张后，进入独立四卡释放。","满 10 点按头像释放，保留普通词卡。")
          .Replace("战斗保留四张词卡一次行动、答对蓄力和独立 UB 四卡。","新战斗每评一张，伙伴行动并蓄力 4 点。满 10 点按头像释放必杀，必杀不需答卡。")
          .Replace("但仍按四卡行动推进","注意首领的行动时机").Replace("或跳过四卡","或代答")
          .Replace("四卡与 UB 学习条件不变。","新战斗一张一行动，必杀无需答卡。")
          .Replace("卡量不足时可保存回营后续战。","评分即出手 · 满 10 点按头像放必杀")
          .Replace("可先完成一组，缺卡时保存回营。","新战斗一张一行动，缺卡可保存回营。")
          .Replace("首组最多 ","首行动 ").Replace("末张提交前停留","出手前撤回时间")
          .Replace("建议给首组预留约 1 分钟","先和伙伴试试第一击").Replace("本组完成","行动就绪");
    }
    public static void Apply(ModuleDefinition m,TypeDefinition b) {
        Func<string,MethodDefinition> method=n=>b.Methods.Single(x=>x.Name==n);
        Func<string,FieldDefinition> field=n=>b.Fields.Single(x=>x.Name==n);
        var helper=m.Types.Single(t=>t.Name=="BattleFlow");
        Func<string,MethodDefinition> flow=n=>helper.Methods.Single(x=>x.Name==n);
        // Change only the display label, retaining the original navigation key.
        var home=method("DrawDuelHomeEntry").Body.Instructions.Where(i=>i.OpCode==OpCodes.Ldstr && (string)i.Operand=="卡牌对决").ToArray();
        if(home.Length!=2)throw new Exception("mode key");
        home[0].Operand="月庭对决";
        var detail=method("DrawSkillDetail").Body.Instructions;
        var key=detail.Single(i=>i.OpCode==OpCodes.Ldstr && (string)i.Operand=="正确 ");
        var val=detail.Single(i=>i.OpCode==OpCodes.Ldstr && (string)i.Operand=="%");
        if(key.Offset!=0x278||val.Offset!=0x2d8)throw new Exception("metrics");
        Replace(key,key.Next.Next.Next.Next,flow("Metric"));
        Replace(detail.Single(i=>i.Offset==0x2c2),val.Next,flow("Amount"));
        var budget=method("StudyRouteBudget").Body.Instructions;
        if(budget[0].OpCode!=OpCodes.Ldc_I4_4||budget[11].OpCode!=OpCodes.Ldc_I4_4)throw new Exception("budget");
        budget[0].OpCode=budget[11].OpCode=OpCodes.Ldc_I4_1;
        foreach(var t in m.GetTypes().Where(t=>t==b || t.DeclaringType==b))
            foreach(var fn in t.Methods.Where(fn=>fn.HasBody))
                foreach(var i in fn.Body.Instructions.Where(i=>i.OpCode==OpCodes.Ldstr))
                    i.Operand=Revise((string)i.Operand,fn.Name);
        var hud=method("BattleHudTemplateData");
        var join=hud.Body.Instructions.Single(i=>i.Offset==0x3bf);
        if(join.OpCode!=OpCodes.Call||!join.Operand.ToString().Contains("String::Join"))throw new Exception("trait notes");
        hud.Body.GetILProcessor().InsertAfter(join,Instruction.Create(OpCodes.Call,flow("Tactic")));
        var a=method("DrawTemplateStudy");
        var il=a.Body.GetILProcessor();
        var title=a.Body.Instructions.Single(i=>i.Offset==0x24c);
        if(title.OpCode!=OpCodes.Stloc_S)throw new Exception("card title");
        Before(a,title,il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("session")),il.Create(OpCodes.Call,flow("Header")));
        // No study panel or held card during a free UB. Keep Skip available,
        // and never hide controls if recovery halted on an error.
        var first=a.Body.Instructions.First();
        var done=il.Create(OpCodes.Ret);
        var rect=a.Body.Instructions.Select(i=>i.Operand).OfType<MethodReference>().First(x=>x.DeclaringType.FullName=="UnityEngine.Rect"&&x.Name==".ctor"&&x.Parameters.Count==4);
        Before(a,first,
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("busy")),il.Create(OpCodes.Brfalse,first),
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("session")),il.Create(OpCodes.Call,flow("Burst")),il.Create(OpCodes.Brfalse,first),
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("fxBefore")),il.Create(OpCodes.Brfalse,done),
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldc_R4,1026f),il.Create(OpCodes.Ldc_R4,742f),il.Create(OpCodes.Ldc_R4,148f),il.Create(OpCodes.Ldc_R4,44f),
            il.Create(OpCodes.Newobj,rect),il.Create(OpCodes.Ldstr,"跳过演出"),il.Create(OpCodes.Ldc_I4_1),il.Create(OpCodes.Ldc_I4,17),
            il.Create(OpCodes.Call,method("HudButton")),il.Create(OpCodes.Brfalse,done),
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Call,method("SkipSettlementNow")),done);
        var layer=method("DrawUbCardLayer");first=layer.Body.Instructions.First();
        Before(layer,first,il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("session")),il.Create(OpCodes.Call,flow("Burst")),il.Create(OpCodes.Brfalse,first),il.Create(OpCodes.Ret));
        // Five immediate UBs can take four advances each (activate,
        // commit, finish timeline, restore) before the enemy's own timeline.
        var advance=b.NestedTypes.Single(t=>t.Name.StartsWith("<AdvanceBattle>")).Methods.Single(x=>x.Name=="MoveNext").Body.Instructions;
        var limit=advance.Single(i=>i.OpCode==OpCodes.Ldc_I4_S && (sbyte)i.Operand==16 && i.Previous.Operand.ToString().Contains("<step>"));
        limit.Operand=(sbyte)40;
        // Keep ClearFace but skip the old 550 ms card break when no UB
        // cards were dealt. Preserve the original delay for legacy hands.
        var end=b.NestedTypes.Single(t=>t.Name.StartsWith("<ShatterUbLayer>")).Methods.Single(x=>x.Name=="MoveNext");
        var afterClear=end.Body.Instructions.Single(i=>i.Operand==method("ClearFace")).Next;
        if(afterClear.Offset!=0x27 || end.Body.Variables[1].VariableType!=b)throw new Exception("card break");
        Before(end,afterClear,il.Create(OpCodes.Ldloc_1),il.Create(OpCodes.Ldfld,field("session")),
            il.Create(OpCodes.Call,flow("Burst")),il.Create(OpCodes.Brfalse,afterClear),il.Create(OpCodes.Ldc_I4_0),il.Create(OpCodes.Ret));
        Console.WriteLine("Single action, passive UB overlay, skill metrics, study scope and Moon Court entry");
    }
}
