using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

// Interpret only the early, pure display gate in DrawArena from the delivered DLL.
class CheckFinish {
 static int Main(string[] args) {
  var m=ModuleDefinition.ReadModule(args[0]);
  var code=m.Types.Single(t=>t.Name=="Brigade").Methods.Single(t=>t.Name=="DrawArena").Body.Instructions;
  var test=code.First(i=>i.OpCode==OpCodes.Ldstr && (string)i.Operand=="ONGOING");
  var entry=test.Previous.Previous;
  var exit=(Instruction)test.Next.Next.Operand;
  int bad=0, n=0;
  foreach(var outcome in new[]{"ONGOING","WIN","LOSS","DRAW"}) for(int mask=0;mask<16;mask++){
   bool fx=(mask&1)!=0, shatter=(mask&2)!=0, studio=(mask&4)!=0, summary=(mask&8)!=0;
   bool expected=outcome!="ONGOING" && !fx && (!shatter || outcome=="WIN") && !studio && !summary;
   bool seen=false;
   var st=new System.Collections.Generic.Stack<object>();
   for(var i=entry;i!=exit;i=i.Next){
    if(i.OpCode==OpCodes.Ldloc_0 || i.OpCode==OpCodes.Ldarg_0) st.Push(null);
    else if(i.OpCode==OpCodes.Ldloc_2)st.Push(summary);
    else if(i.OpCode==OpCodes.Ldstr)st.Push(i.Operand);
    else if(i.OpCode==OpCodes.Ldfld){
     st.Pop();
     switch(((FieldReference)i.Operand).Name){
      case "outcome": st.Push(outcome);break;
      case "fxBefore": st.Push(fx);break;
      case "shattering": st.Push(shatter);break;
      case "studioPlaying": st.Push(studio);break;
      default:throw new Exception(i.ToString());
     }
    }else if(i.OpCode==OpCodes.Call && ((MethodReference)i.Operand).Name=="DrawFinalParty"){
     seen=true;break;
    }else if(i.OpCode==OpCodes.Call && ((MethodReference)i.Operand).Name=="op_Inequality"){
     st.Push((string)st.Pop()!=(string)st.Pop());
    }else if(i.OpCode==OpCodes.And)st.Push((bool)st.Pop() & (bool)st.Pop());
    else if(i.OpCode==OpCodes.Brfalse_S || i.OpCode==OpCodes.Brtrue_S){
     if(i.Operand!=exit)throw new Exception(i.ToString());
     if((bool)st.Pop()==(i.OpCode==OpCodes.Brtrue_S))break;
    }else throw new Exception(i.ToString());
   }
   n++;
   if(seen!=expected){bad++;Console.WriteLine("FAIL "+outcome+" shatter="+shatter+" fx="+fx+" studio="+studio+" summary="+summary+" final="+seen);}
  }
  Console.WriteLine("DrawArena early result gate: "+(n-bad)+"/"+n);
  return bad>0?1:0;
 }
}
