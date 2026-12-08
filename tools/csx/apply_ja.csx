// Mable & The Wood 日本語化: 書き換えた GML の取り込みと、中国語フォントの PixelMplus12 への差し替え
// 環境変数 MABLE_BUILD に build_patch.py が作った work/build のパスを入れて実行する。
//   code/*.gml          置き換えるコード
//   fonts/<名前>.png/.json  新しいフォント（build_font.py の出力）
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using UndertaleModLib.Util;

string buildDir = Environment.GetEnvironmentVariable("MABLE_BUILD");
if (string.IsNullOrEmpty(buildDir) || !Directory.Exists(buildDir))
    throw new ScriptException("MABLE_BUILD が正しくありません");

// ---- コード
var importGroup = new UndertaleModLib.Compiler.CodeImportGroup(Data);
foreach (string file in Directory.GetFiles(Path.Combine(buildDir, "code"), "*.gml"))
{
    importGroup.QueueReplace(Path.GetFileNameWithoutExtension(file), File.ReadAllText(file));
    Console.WriteLine("code: " + Path.GetFileNameWithoutExtension(file));
}
importGroup.Import();

// ---- 画像（スプライトの 1 コマを新しいテクスチャに差し替える）。ファイル名は <スプライト名>__<コマ>.png
string spriteDir = Path.Combine(buildDir, "sprites");
if (Directory.Exists(spriteDir))
{
    foreach (string pngPath in Directory.GetFiles(spriteDir, "*.png"))
    {
        string stem = Path.GetFileNameWithoutExtension(pngPath);
        int sep = stem.LastIndexOf("__");
        string sprName = stem.Substring(0, sep);
        int frame = int.Parse(stem.Substring(sep + 2));
        UndertaleSprite spr = Data.Sprites.ByName(sprName);
        if (spr == null || frame >= spr.Textures.Count)
            throw new ScriptException("スプライトのコマがありません: " + stem);
        (int pw, int ph) = TextureWorker.GetImageSizeFromFile(pngPath);
        var ptex = new UndertaleEmbeddedTexture();
        ptex.Name = new UndertaleString("Texture " + Data.EmbeddedTextures.Count);
        ptex.TextureData.Image = GMImage.FromPng(File.ReadAllBytes(pngPath));
        Data.EmbeddedTextures.Add(ptex);
        if (Data.TextureGroupInfo != null)
        {
            foreach (var group in Data.TextureGroupInfo)
            {
                if (group.Sprites.Any(s => s.Resource == spr))
                    group.TexturePages.Add(new UndertaleResourceById<UndertaleEmbeddedTexture, UndertaleChunkTXTR>() { Resource = ptex });
            }
        }
        // 書き出した PNG は余白込みの原寸なので、そのまま全体を 1 枚として使う
        var pitem = new UndertaleTexturePageItem()
        {
            Name = new UndertaleString("PageItem " + Data.TexturePageItems.Count),
            TexturePage = ptex,
            SourceX = 0, SourceY = 0, SourceWidth = (ushort)pw, SourceHeight = (ushort)ph,
            TargetX = 0, TargetY = 0, TargetWidth = (ushort)pw, TargetHeight = (ushort)ph,
            BoundingWidth = (ushort)pw, BoundingHeight = (ushort)ph,
        };
        Data.TexturePageItems.Add(pitem);
        spr.Textures[frame].Texture = pitem;
        Console.WriteLine($"sprite: {sprName} frame {frame} {pw}x{ph}");
    }
}

// ---- フォント
foreach (string jsonPath in Directory.GetFiles(Path.Combine(buildDir, "fonts"), "*.json"))
{
    JObject meta = JObject.Parse(File.ReadAllText(jsonPath));
    string name = (string)meta["name"];
    UndertaleFont font = Data.Fonts.ByName(name);
    if (font == null)
        throw new ScriptException("フォントがありません: " + name);
    byte[] png = File.ReadAllBytes(Path.ChangeExtension(jsonPath, ".png"));
    (int w, int h) = TextureWorker.GetImageSizeFromFile(Path.ChangeExtension(jsonPath, ".png"));

    var texture = new UndertaleEmbeddedTexture();
    texture.Name = new UndertaleString("Texture " + Data.EmbeddedTextures.Count);
    texture.TextureData.Image = GMImage.FromPng(png);
    Data.EmbeddedTextures.Add(texture);
    if (Data.TextureGroupInfo != null)
    {
        foreach (var group in Data.TextureGroupInfo)
        {
            if (group.Fonts.Any(f => f.Resource == font))
                group.TexturePages.Add(new UndertaleResourceById<UndertaleEmbeddedTexture, UndertaleChunkTXTR>() { Resource = texture });
        }
    }
    var item = new UndertaleTexturePageItem()
    {
        Name = new UndertaleString("PageItem " + Data.TexturePageItems.Count),
        TexturePage = texture,
        SourceX = 0, SourceY = 0, SourceWidth = (ushort)w, SourceHeight = (ushort)h,
        TargetX = 0, TargetY = 0, TargetWidth = (ushort)w, TargetHeight = (ushort)h,
        BoundingWidth = (ushort)w, BoundingHeight = (ushort)h,
    };
    Data.TexturePageItems.Add(item);
    font.Texture = item;
    font.DisplayName = Data.Strings.MakeString((string)meta["font"]);

    font.Glyphs.Clear();
    foreach (JArray g in (JArray)meta["glyphs"])
    {
        font.Glyphs.Add(new UndertaleFont.Glyph()
        {
            Character = (ushort)(int)g[0],
            SourceX = (ushort)(int)g[1],
            SourceY = (ushort)(int)g[2],
            SourceWidth = (ushort)(int)g[3],
            SourceHeight = (ushort)(int)g[4],
            Shift = (short)(int)g[5],
            Offset = (short)(int)g[6],
        });
    }
    font.RangeStart = font.Glyphs.First().Character;
    font.RangeEnd = font.Glyphs.Last().Character;
    Console.WriteLine($"font: {name} {font.Glyphs.Count} glyphs {w}x{h}");
}
