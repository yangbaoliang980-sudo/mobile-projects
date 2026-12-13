using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
class CheckGearIL {
    static void Main(string[] args) {
        var m=ModuleDefinition.ReadModule(args[0]);
        if(m.AssemblyReferences.Any(a=>a.Name=="StarOpening"))throw new Exception("unlinked UI");
        var b=m.Types.Single(t=>t.Name=="Brigade");
        foreach(string name in new[]{"DrawMigratedTemplateNative","DrawEquipmentPage","DrawEquipmentPageDetail","DrawEquipmentPageOverlay","AskEquipmentPageEquip","DrawEquipmentConfirmBody","DrawEquipmentFillBill","DrawEquipmentRecipe","DrawEquipmentSlotPicker","RankTrainingData","BlossomTrainingData","GrowthConfirmTemplateData","ArmGrowthReceipt","CommitGrowthReceipt","DrawEquipmentSlots","DrawEquipmentInventory","<DrawEquipmentSlotPicker>b__2"}) {
            var body=b.NestedTypes.Concat(new[]{b}).SelectMany(t=>t.Methods).Single(a=>a.Name==name).Body;
            int jumps=0,links=0;
            foreach(var i in body.Instructions){
                var kind=i.OpCode.OperandType;
                if(kind==OperandType.ShortInlineBrTarget || kind==OperandType.InlineBrTarget) {
                    if(i.Operand==null||!body.Instructions.Contains((Instruction)i.Operand))throw new Exception("branch "+name);
                    jumps++;
                }
                var method=i.Operand as MethodReference;
                if(method!=null&&method.DeclaringType.Name=="GearUI") {
                    if(method.Resolve()==null)throw new Exception("broken gear UI "+name);
                    links++;
                }
            }
            if(links==0 && name!="DrawEquipmentSlots" && name!="DrawEquipmentInventory")throw new Exception("missing gear UI "+name);
            Console.WriteLine(name+"  branches="+jumps+"  UI="+links);
        }
    }
}
