using System;
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;
class CompareHover {
 static SortedDictionary<string,string> Instructions(string name){
   var m=ModuleDefinition.ReadModule(name);
   var tab=new SortedDictionary<string,string>();
   foreach(var t in m.GetTypes())foreach(var f in t.Methods.Where(f=>f.HasBody))
      tab.Add(f.FullName,string.Join("\n",f.Body.Instructions.Select(i=>i.ToString()).ToArray()));
   return tab;
 }
 static int Main(string[] args) {
   var left=Instructions(args[0]);var right=Instructions(args[1]);
   var added=right.Keys.Except(left.Keys).ToArray();
   if(added.Length!=1 || !added[0].Contains("AdventureGuide::BurstHint") || left.Keys.Except(right.Keys).Any())return 1;
   Console.WriteLine("Added "+added[0]);
   var changed=left.Keys.Where(k=>left[k]!=right[k]).ToArray();
   Console.WriteLine("Compared "+left.Count+" method bodies. Changed instruction lists: "+changed.Length);
   foreach(var name in changed)Console.WriteLine(name);
   return changed.Length==1 && changed[0].Contains("Brigade::PortraitButton(")?0:1;
 }
}
