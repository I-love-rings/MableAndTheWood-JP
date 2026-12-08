// Mable & The Wood 日本語化パッチ インストーラ
// .NET Framework 4 の csc.exe でビルド（外部ライブラリ不要）。
//
// patch_data\mable_ja.delta（tools/make_delta.py が作る差分）を元の data.win に当てて日本語版の data.win を作る。
// 元の data.win は data.win.orig として残すので、アンインストールで元に戻せる。
// 差分の形式は tools/make_delta.py を参照。
using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Text;

static class Program
{
    const string TITLE = "Mable & The Wood 日本語化パッチ";
    const string EXE = "Mable.exe";
    const string DATA = "data.win";
    const string BACKUP = "data.win.orig";
    static readonly byte[] MAGIC = Encoding.ASCII.GetBytes("MABLEJA1");

    static int Main(string[] args)
    {
        Console.OutputEncoding = Encoding.UTF8;
        Console.WriteLine(TITLE);
        Console.WriteLine(new string('-', 60));
        bool uninstall = args.Any(a => a == "/u" || a == "-u" || a == "--uninstall");
        bool quiet = args.Any(a => a == "/q" || a == "-q");
        string gameArg = args.FirstOrDefault(a => !a.StartsWith("/") && !a.StartsWith("-"));
        try
        {
            string game = FindGame(gameArg, quiet);
            if (game == null) { Pause(quiet); return 1; }
            Console.WriteLine("ゲームフォルダ: " + game);
            if (!uninstall && !quiet)
            {
                Console.WriteLine();
                Console.WriteLine("  1) 日本語化する（再インストールも同じ）");
                Console.WriteLine("  2) 元に戻す（アンインストール）");
                Console.Write("番号を入力して Enter: ");
                string s = (Console.ReadLine() ?? "").Trim();
                if (s == "2") uninstall = true;
                else if (s != "1") { Console.WriteLine("中止しました。"); Pause(quiet); return 1; }
            }
            if (System.Diagnostics.Process.GetProcessesByName("Mable").Length > 0)
                throw new Exception("ゲームが起動中です。終了してから実行してください。");
            if (uninstall)
                Console.WriteLine(Uninstall(game) ? "元に戻しました。" : "日本語化は適用されていません。");
            else
            {
                Install(game);
                Console.WriteLine();
                Console.WriteLine("日本語化が完了しました。");
                Console.WriteLine("ゲームの Options → Language options で「日本語」を選んでください。");
                Console.WriteLine("（中国語の枠を日本語に置き換えています）");
            }
            Pause(quiet);
            return 0;
        }
        catch (Exception ex)
        {
            Console.WriteLine();
            Console.WriteLine("エラー: " + ex.Message);
            Pause(quiet);
            return 2;
        }
    }

    static void Pause(bool quiet)
    {
        if (quiet) return;
        Console.WriteLine("Enter キーで終了します。");
        Console.ReadLine();
    }

    static string HereDir()
    {
        return AppDomain.CurrentDomain.BaseDirectory;
    }

    static bool IsGame(string dir)
    {
        return !string.IsNullOrEmpty(dir) && File.Exists(Path.Combine(dir, EXE))
            && (File.Exists(Path.Combine(dir, DATA)) || File.Exists(Path.Combine(dir, BACKUP)));
    }

    static string FindGame(string arg, bool quiet)
    {
        var cands = new[] {
            arg, HereDir(), Path.GetDirectoryName(HereDir().TrimEnd('\\')),
            @"C:\Amazon Games\Library\Mable and the Wood", @"D:\Amazon Games\Library\Mable and the Wood",
            @"E:\Amazon Games\Library\Mable and the Wood",
        };
        foreach (var c in cands)
            if (IsGame(c)) return Path.GetFullPath(c);
        if (quiet) { Console.WriteLine("ゲームフォルダが見つかりません。"); return null; }
        Console.WriteLine("ゲームフォルダ（Mable.exe と data.win があるフォルダ）が見つかりませんでした。");
        Console.Write("フォルダのパスを入力して Enter: ");
        string p = (Console.ReadLine() ?? "").Trim().Trim('"');
        if (IsGame(p)) return Path.GetFullPath(p);
        Console.WriteLine("Mable.exe / data.win が見つかりません: " + p);
        return null;
    }

    static byte[] Sha256(string path)
    {
        using (var sha = SHA256.Create())
        using (var f = File.OpenRead(path))
            return sha.ComputeHash(f);
    }

    class Delta
    {
        public long OrigSize, NewSize;
        public byte[] OrigHash, NewHash, Body;
        public int BodyPos;
    }

    static Delta LoadDelta()
    {
        string path = Path.Combine(HereDir(), "patch_data", "mable_ja.delta");
        if (!File.Exists(path))
            throw new Exception("patch_data\\mable_ja.delta が見つかりません。zip を全て展開してください。");
        byte[] d;
        using (var fs = File.OpenRead(path))
        using (var ds = new DeflateStream(fs, CompressionMode.Decompress))
        using (var ms = new MemoryStream())
        {
            ds.CopyTo(ms);
            d = ms.ToArray();
        }
        if (!d.Take(8).SequenceEqual(MAGIC)) throw new Exception("差分ファイルの形式が違います。");
        var r = new Delta();
        r.OrigSize = BitConverter.ToInt64(d, 8);
        r.OrigHash = d.Skip(16).Take(32).ToArray();
        r.NewSize = BitConverter.ToInt64(d, 48);
        r.NewHash = d.Skip(56).Take(32).ToArray();
        r.Body = d;
        r.BodyPos = 88;
        return r;
    }

    static void Install(string game)
    {
        var delta = LoadDelta();
        string data = Path.Combine(game, DATA);
        string backup = Path.Combine(game, BACKUP);

        // 元の data.win を決める（すでに日本語化済みなら data.win.orig を使う）
        string orig;
        if (File.Exists(backup))
        {
            Console.WriteLine("data.win.orig（元のファイル）を確認しています…");
            if (!Sha256(backup).SequenceEqual(delta.OrigHash))
                throw new Exception("data.win.orig が対応している版（Amazon 版）と一致しません。");
            orig = backup;
        }
        else
        {
            Console.WriteLine("data.win を確認しています…");
            byte[] h = Sha256(data);
            if (h.SequenceEqual(delta.NewHash)) { Console.WriteLine("すでに日本語化されています。"); return; }
            if (!h.SequenceEqual(delta.OrigHash))
                throw new Exception("data.win が対応している版（Amazon 版）と一致しません。\n"
                    + "ゲームの更新や別のパッチで変わっている可能性があります。");
            File.Move(data, backup);
            orig = backup;
            Console.WriteLine("元の data.win を data.win.orig として残しました。");
        }

        string tmp = data + ".tmp";
        Console.WriteLine("日本語版の data.win を作っています…");
        using (var src = File.OpenRead(orig))
        using (var dst = new FileStream(tmp, FileMode.Create, FileAccess.Write))
        {
            byte[] d = delta.Body;
            int p = delta.BodyPos;
            byte[] buf = new byte[1 << 20];
            while (true)
            {
                byte t = d[p++];
                if (t == 0) break;
                if (t == 1)
                {
                    long off = BitConverter.ToInt64(d, p);
                    long n = BitConverter.ToUInt32(d, p + 8);
                    p += 12;
                    src.Position = off;
                    while (n > 0)
                    {
                        int k = src.Read(buf, 0, (int)Math.Min(buf.Length, n));
                        if (k <= 0) throw new Exception("元のファイルが途中で終わっています。");
                        dst.Write(buf, 0, k);
                        n -= k;
                    }
                }
                else if (t == 2)
                {
                    int n = (int)BitConverter.ToUInt32(d, p);
                    p += 4;
                    dst.Write(d, p, n);
                    p += n;
                }
                else throw new Exception("差分ファイルが壊れています。");
            }
        }
        if (!Sha256(tmp).SequenceEqual(delta.NewHash))
        {
            File.Delete(tmp);
            throw new Exception("作成した data.win の検証に失敗しました。");
        }
        if (File.Exists(data)) File.Delete(data);
        File.Move(tmp, data);
    }

    static bool Uninstall(string game)
    {
        string data = Path.Combine(game, DATA);
        string backup = Path.Combine(game, BACKUP);
        if (!File.Exists(backup)) return false;
        if (File.Exists(data)) File.Delete(data);
        File.Move(backup, data);
        return true;
    }
}
