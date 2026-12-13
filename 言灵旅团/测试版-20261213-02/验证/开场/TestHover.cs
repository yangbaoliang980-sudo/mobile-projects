using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
class TestHover {
    static int Main(string[] args){
        var body=ModuleDefinition.ReadModule(args[0]).Types.Single(t=>t.Name=="Brigade").Methods.Single(x=>x.Name=="PortraitButton").Body;
        var calls=body.Instructions.Where(i=>i.OpCode==OpCodes.Call && ((MethodReference)i.Operand).Name=="BurstHint").ToArray();
        bool connected=calls.Length==1 && calls[0].Previous.Operand==body.Variables[13] && calls[0].Previous.Previous.Operand==body.Variables[20] && calls[0].Next.OpCode==OpCodes.Stelem_Ref;
        Console.WriteLine("PortraitButton hover reads gauge and caption "+connected);
        return connected?0:1;
    }
}
