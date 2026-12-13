using System;
using System.Linq;
using System.Collections.Generic;
using Mono.Cecil;
using Mono.Cecil.Cil;
// Compare resolved IL and locals, independent of metadata table token order.
// Does not assert equivalence outside these specific Unity UI methods.
class CompareGear {
    static string Operand(object op){
        if(op==null)return "";
        if(op is Instruction)return ((Instruction)op).Offset.ToString();
        if(op is Instruction[])return String.Join(",",((Instruction[])op).Select(i=>i.Offset.ToString()));
        return op.ToString();
    }
    static Dictionary<string,string> Methods(string path) {
        var m=ModuleDefinition.ReadModule(path);
        var b=m.Types.Single(t=>t.Name=="Brigade");
        var ui=m.Types.Single(t=>t.Name=="GearUI");
        var selected=new[]{"DrawMigratedTemplateNative","DrawEquipmentPage","DrawEquipmentPageDetail","DrawEquipmentPageOverlay","AskEquipmentPageEquip","DrawEquipmentConfirmBody","DrawEquipmentFillBill","DrawEquipmentRecipe","DrawEquipmentSlotPicker","RankTrainingData","BlossomTrainingData","GrowthConfirmTemplateData","ArmGrowthReceipt","CommitGrowthReceipt","DrawEquipmentSlots","DrawEquipmentInventory","<DrawEquipmentSlotPicker>b__2"};
        var methods=b.NestedTypes.Concat(new[]{b}).SelectMany(t=>t.Methods).Where(a=>selected.Contains(a.Name)).ToArray();
        if(methods.Length!=selected.Length)throw new Exception("missing UI");
        return methods.Concat(ui.Methods).ToDictionary(a=>a.FullName,
          a=>String.Join(",",a.Body.Variables.Select(v=>v.VariableType.FullName))+"\n"+
             String.Join("\n",a.Body.Instructions.Select(i=>i.Offset+" "+i.OpCode+" "+Operand(i.Operand)))+"\n"+
             String.Join("\n",a.Body.ExceptionHandlers.Select(h=>h.HandlerType+" "+Operand(h.TryStart)+" "+Operand(h.TryEnd)+" "+Operand(h.HandlerStart)+" "+Operand(h.HandlerEnd))));
    }
    static void Main(string[] args){
        var a=Methods(args[0]);
        var b=Methods(args[1]);
        if(a.Count!=b.Count)throw new Exception("method count");
        foreach(var x in a){
            if(b[x.Key]!=x.Value)throw new Exception("changed "+x.Key);
        }
        Console.WriteLine("MATCH "+a.Count+" methods: 17 Brigade equipment paths and all GearUI methods");
    }
}
