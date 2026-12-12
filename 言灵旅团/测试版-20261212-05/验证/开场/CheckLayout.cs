using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
class CheckLayout {
 static int errors;
 static void Assert(bool ok,string s) { if(!ok)errors++; Console.WriteLine((ok?"PASS ":"FAIL ")+s); }
 static void Main(string[] args) {
   var m=ModuleDefinition.ReadModule(args[0]);var b=m.Types.Single(a=>a.Name=="Brigade");
   var turn=b.Methods.Single(a=>a.Name=="DrawDuelTurnControls");
   foreach(var y in turn.Body.Instructions.Where(i=>i.Operand is MethodReference && ((MethodReference)i.Operand).Name=="get_yMax")){
     var range=turn.Body.Instructions.SkipWhile(i=>i!=y).Take(19).ToArray();
     var f=range.Where(i=>i.OpCode==OpCodes.Ldc_R4).Select(i=>(float)i.Operand).ToArray();
     var k=range.Where(i=>i.OpCode==OpCodes.Ldc_I4_S).Select(i=>(sbyte)i.Operand).ToArray();
     if(f.Length!=2||k.Length<2)throw new Exception("unexpected turn layout");
     float h=f[1],offset=k[1];
     Assert(h>=28 && offset-h>=6 && 82-offset>=40,"secondary row: height "+h+", y="+(82-offset)+" bottom margin="+(offset-h));
   }
   foreach(string s in new[]{"PaginateDuelStudy","DrawTemplateStudy","DrawSidebarContent","DrawStudyFace","DrawRewardReceipt"}){
     var body=b.Methods.Single(t=>t.Name==s).Body;
     var calls=body.Instructions.Count(i=>i.OpCode==OpCodes.Call&&((MethodReference)i.Operand).DeclaringType.Name=="JourneyUI");
     int required=s=="DrawSidebarContent"||s=="DrawRewardReceipt"?1:2;
     Assert(calls>=required,s+" display hooks "+calls);
   }
   Environment.ExitCode=errors>0?1:0;
 }
}
