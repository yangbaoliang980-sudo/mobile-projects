using System;
using System.Linq;
using Mono.Cecil;
class DuelChecks {
    static void Main(string[] args) {
        var b=ModuleDefinition.ReadModule(args[0]).Types.Single(t=>t.Name=="Brigade");
        int real=0, old=0;
        foreach(var a in b.Methods.Where(a=>a.Name.Contains("Duel") && a.HasBody)){
            foreach(var i in a.Body.Instructions) {
                var r=i.Operand as MethodReference;
                if(r==null||r.DeclaringType.FullName!="UnityEngine.Time")continue;
                if(r.Name=="get_unscaledTime") old++;
                if(r.Name=="get_realtimeSinceStartup") real++;
            }
        }
        Console.WriteLine("Duel frame clock: "+old+", realtime: "+real);
        bool usesReal=old==0 && real==20;
        // Issue a 0.64s hand-off under a stalled frame clock.
        float begin=12f, elapsed=0;
        for(int frame=1;frame<=120;frame++){
            float now=usesReal?begin+frame/60f:begin;
            if(now>=begin+.64f){elapsed=frame/60f;break;}
        }
        Console.WriteLine("Simulated hand-off s: "+elapsed);
        if(elapsed<.64f || elapsed>.67f)Environment.Exit(1);
        foreach(var name in new[]{"DrawDuelBattle","UpdateDuelClock"}){
            var fn=b.Methods.Single(f=>f.Name==name);
            if(!fn.Body.Instructions.Any(i=> i.Operand is MethodReference && ((MethodReference)i.Operand).Name=="get_isFocused"))Environment.Exit(1);
        }
        Console.WriteLine("Both focus checks retained.");
    }
}
