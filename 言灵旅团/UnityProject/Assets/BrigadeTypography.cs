using System.Collections.Generic;
using UnityEngine;
public partial class Brigade {
 Font roundedUiFont,fallbackUiFont;
 readonly Dictionary<string,Font> uiFontChoices=new Dictionary<string,Font>();
 Font UiFontFor(string text){
  if(!roundedUiFont)return fallbackUiFont;
  if(string.IsNullOrEmpty(text))return roundedUiFont;
  if(uiFontChoices.TryGetValue(text,out var cached))return cached;
  Font chosen=roundedUiFont;
  foreach(char c in text){
   if(char.IsWhiteSpace(c)||char.IsControl(c)||c=='\u200b')continue;
   if(!roundedUiFont.HasCharacter(c)){chosen=fallbackUiFont;break;}
  }
  if(uiFontChoices.Count>=512)uiFontChoices.Clear();
  uiFontChoices[text]=chosen;return chosen;
 }
}
