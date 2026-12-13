using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
class TestHooks {
  static void Main(string[] args){
    var b=ModuleDefinition.ReadModule(args[0]).Types.Single(t=>t.Name=="Brigade");
    var actions=b.Methods.Single(t=>t.Name=="BattleTemplateAction").Body.Instructions;
    Func<string,Instruction> target=s=>(Instruction)actions.Single(i=>i.OpCode==OpCodes.Ldstr && (string)i.Operand==s).Next.Next.Operand;
    bool speed=target("battle-hud.speed")==target("battle-menu.speed");
    var boot=b.NestedTypes.Single(t=>t.Name.StartsWith("<ConnectResidence>") && t.Methods.Any(u=>u.Name=="MoveNext"));
    bool greet=false;
    foreach(var fn in boot.Methods.Where(x=>x.HasBody))foreach(var i in fn.Body.Instructions){
      if(i.OpCode==OpCodes.Stfld && ((FieldReference)i.Operand).Name=="startupConnecting")Console.WriteLine(fn.Name+" "+i);
      if(i.OpCode==OpCodes.Call && ((MethodReference)i.Operand).Name=="GreetHome"){
        Console.WriteLine(fn.Name+" "+i);if(fn.Name.Contains("Finally"))greet=true;
      }
    }
    Console.WriteLine("Menu follows HUD guard "+speed+" | Greeting on completion "+greet);
    if(!speed || !greet)Environment.ExitCode=1;
  }
}
