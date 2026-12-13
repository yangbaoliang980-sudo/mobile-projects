using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
class Verify {
    static void Main(string[] args){
        var m=ModuleDefinition.ReadModule(args[0]);
        var b=m.Types.Single(t=>t.Name=="Brigade");
        string[] names={"DrawArena","DrawQuest","AdventureRegionsTemplateData","DrawHomeGreeting","NextQuestStage","HomeTemplateData","DrawHomeLinks","DrawBattleActors","DrawStartup","DrawRouteStory","DrawRewardReceipt","RegionName","LoadEntryStudyHint","DrawDuelOpening","DrawDuelBattle","DrawDuelWord","DrawDuelGuide","DrawDuelEvolutionChip","Op","RigApproach","DrawDuelTurnControls","DrawStudyFace","DrawSidebarContent","PaginateDuelStudy","DrawTemplateStudy","PortraitButton","DrawRoleEffects","BattleTemplateAction","BattleMenuTemplateData","DrawSkillDetail","StudyRouteBudget","DrawUbCardLayer","DrawEquipmentPage","DrawDuelHomeEntry","BattleHudTemplateData","DrawDuelCollection","DrawMigratedTemplateNative"};
        foreach(var name in names){
            var il=b.Methods.Single(a=>a.Name==name).Body.Instructions;
            int count=0;
            foreach(var i in il){
                if (i.Operand is Instruction) {
                    if(!il.Contains((Instruction)i.Operand)) throw new Exception(name+": invalid jump");
                    count++;
                }
                if (i.OpCode.OperandType==OperandType.ShortInlineBrTarget && i.Operand==null) throw new Exception("overflow: "+name);
            }
            if(name=="DrawQuest" && il.Any(i=>i.OpCode==OpCodes.Ldc_I4_S && (sbyte)i.Operand==25))throw new Exception("limit");
            Console.WriteLine(name+" "+count+" branch targets checked");
        }
    }
}
