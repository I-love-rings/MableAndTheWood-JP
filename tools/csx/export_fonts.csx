// 中国語フォント（chinese*）のグリフ一覧とテクスチャ画像を work/fonts_orig に書き出す
using System.IO;
using System.Text;
using UndertaleModLib.Util;

string outDir = Environment.GetEnvironmentVariable("MABLE_OUT");
Directory.CreateDirectory(outDir);
TextureWorker worker = new TextureWorker();
foreach (var f in Data.Fonts)
{
    string name = f.Name.Content;
    worker.ExportAsPNG(f.Texture, Path.Combine(outDir, name + ".png"));
    var sb = new StringBuilder();
    sb.Append("{\"name\":\"" + name + "\",\"size\":" + f.EmSize + ",\"glyphs\":[");
    bool first = true;
    foreach (var g in f.Glyphs)
    {
        if (!first) sb.Append(",");
        first = false;
        sb.Append($"[{g.Character},{g.SourceX},{g.SourceY},{g.SourceWidth},{g.SourceHeight},{g.Shift},{g.Offset}]");
    }
    sb.Append("]}");
    File.WriteAllText(Path.Combine(outDir, name + ".json"), sb.ToString());
}
worker.Dispose();
