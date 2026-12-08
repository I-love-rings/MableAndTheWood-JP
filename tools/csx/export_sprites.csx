// 日本語化で描き直すスプライトのコマを PNG で書き出す（余白込みの原寸）
// 環境変数 MABLE_OUT に出力先、MABLE_SPRITES に「スプライト名」をカンマ区切りで入れて実行する。
using System.IO;
using UndertaleModLib.Util;

string outDir = Environment.GetEnvironmentVariable("MABLE_OUT");
Directory.CreateDirectory(outDir);
var worker = new TextureWorker();
foreach (string name in Environment.GetEnvironmentVariable("MABLE_SPRITES").Split(','))
{
    var s = Data.Sprites.ByName(name);
    if (s == null) throw new ScriptException("スプライトがありません: " + name);
    for (int k = 0; k < s.Textures.Count; k++)
        worker.ExportAsPNG(s.Textures[k].Texture, Path.Combine(outDir, $"{name}__{k}.png"), null, true);
}
worker.Dispose();
