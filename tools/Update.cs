// Runs from a short-lived sibling of the installation, never in the data folder.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

internal static class Update {
    static string Digest(string file) {
        using (var hash = SHA256.Create())
        using (var input = File.OpenRead(file))
            return BitConverter.ToString(hash.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
    }

    static void Require(bool ok) {
        if (!ok) throw new InvalidDataException();
    }

    static void CheckDirectory(string root, string folder, Dictionary<string,string> expected) {
        Require((File.GetAttributes(folder) & FileAttributes.ReparsePoint) == 0);
        foreach (string path in Directory.GetFileSystemEntries(folder)) {
            var attrs = File.GetAttributes(path);
            Require((attrs & FileAttributes.ReparsePoint) == 0);
            if ((attrs & FileAttributes.Directory) != 0) {
                CheckDirectory(root, path, expected);
            } else {
                string name = path.Substring(root.Length + 1).Replace('\\','/');
                Require(expected.ContainsKey(name) && Digest(path) == expected[name]);
                expected.Remove(name);
            }
        }
    }

    static void Verify(string root, string fingerprint) {
        string manifest = Path.Combine(root, "distribution.json");
        Require(Digest(manifest) == fingerprint);
        var files = new JavaScriptSerializer().Deserialize<Dictionary<string,string>>(File.ReadAllText(manifest));
        Require(files.ContainsKey("Dev Panorama.exe") && files.ContainsKey("runtime/python.exe"));
        files.Add("distribution.json", fingerprint);
        CheckDirectory(root, root, files);
        Require(files.Count == 0);
    }

    static void CheckStartup(string app) {
        var info = new ProcessStartInfo(Path.Combine(app, "Dev Panorama.exe"), "--check") {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
            WorkingDirectory = app
        };
        using (var proc = Process.Start(info)) {
            Require(proc.WaitForExit(35000) && proc.ExitCode == 0);
            string result = proc.StandardOutput.ReadToEnd().Trim();
            Require(result.StartsWith("OK ") && result.EndsWith(" offline"));
        }
    }

    internal static int Apply(string[] args) {
        bool test = args[0] == "--test-swap";
        bool zh = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "zh";
        string work = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string next = Path.Combine(work, "next");
        string app = null, backup = null;
        bool stopped = false, moved = false, replaced = false;
        try {
            Require(Path.GetFileName(work).StartsWith(".thoth-update-"));
            string name = Encoding.UTF8.GetString(Convert.FromBase64String(args[2]));
            Require(name.Length > 0 && name == Path.GetFileName(name) && name.TrimEnd(' ','.') == name);
            app = Path.Combine(Directory.GetParent(work).FullName, name);
            Require(!String.Equals(app, work, StringComparison.OrdinalIgnoreCase));
            backup = Path.Combine(work, "previous");
            try {
                using (var owner = Process.GetProcessById(Int32.Parse(args[1])))
                    Require(owner.WaitForExit(45000));
            } catch (ArgumentException) { /* tray already closed */ }
            stopped = true;
            Verify(app, args[3]);
            Verify(next, args[4]);
            // Preserve the original absolute path used by project.cmd, MCP and desktop shortcuts.
            Directory.Move(app, backup);
            moved = true;
            Directory.Move(next, app);
            replaced = true;
            Verify(app, args[4]);
            CheckStartup(app);
            if (!test)
                Process.Start(new ProcessStartInfo(Path.Combine(app, "Dev Panorama.exe")) {
                    UseShellExecute = false, WorkingDirectory = app
                });
            return 0;
        } catch {
            bool restored = !moved;
            try {
                if (replaced) Directory.Move(app, next);
                if (moved) Directory.Move(backup, app);
                restored = true;
                if (!test && stopped) {
                    Verify(app, args[3]);
                    Process.Start(new ProcessStartInfo(Path.Combine(app, "Dev Panorama.exe")) {
                        UseShellExecute = false, WorkingDirectory = app
                    });
                }
            } catch { /* keep both trees for manual recovery */ }
            if (!test) MessageBox.Show(
                restored ? (zh ? "未能更新，已保留原版本。请关闭使用此程序的终端和 AI 客户端后重试。" :
                                  "Update failed. The original version was kept. Close terminals and AI clients and retry.")
                         : (zh ? "无法自动恢复。旧程序保留在以下目录，请勿删除。" :
                                  "Automatic recovery failed. Keep the previous application folder.") + "\n" + backup,
                "Thoth Console", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
    }
}
