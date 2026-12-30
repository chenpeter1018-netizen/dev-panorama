// Build with tools/pack_windows.py on Windows x64.
using System;
using System.IO;
using System.Drawing;
using System.Diagnostics;
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("Thoth Console")]
[assembly: System.Reflection.AssemblyVersion("0.28.0.0")]
[assembly: System.Reflection.AssemblyProduct("Thoth Console")]

internal static class Desktop {
    static readonly string Root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    static readonly string Home = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? "", "Dev Panorama", "local");
    static readonly bool Chinese = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "zh";
    static string T(string zh, string en) { return Chinese ? zh : en; }
    static readonly string Title = T("托特控制台  ·  ", "Thoth Console  ·  ") + BuildLabel();
    static string BuildLabel() {
        try { return File.ReadAllText(Path.Combine(Root, "desktop-build.txt")).Trim(); }
        catch { return "Windows"; }
    }
    const string Url = "http://127.0.0.1:19453/";

    static int Pick(string type) {
        string selection = null;
        if (type == "open") {
            using (var dialog = new OpenFileDialog()) {
                dialog.Title = T("选择全景台备份","Choose a Thoth Console backup");
                dialog.Filter = "Thoth Console (*.dpbackup)|*.dpbackup";
                dialog.RestoreDirectory = true;
                if (dialog.ShowDialog() == DialogResult.OK) selection = dialog.FileName;
            }
        } else {
            using (var dialog = new FolderBrowserDialog()) {
                dialog.Description = type == "save" ? T("选择备份保存位置","Save backup to folder") :
                    type == "older" ? T("选择旧版应用或数据目录","Select an older application or data folder") :
                    T("选择可信项目根目录","Select a trusted project root");
                dialog.ShowNewFolderButton = type != "older";
                if (dialog.ShowDialog() == DialogResult.OK) selection = dialog.SelectedPath;
            }
        }
        if (selection != null) Console.WriteLine(Convert.ToBase64String(Encoding.UTF8.GetBytes(selection)));
        return 0;
    }
    static void Open(string path) {
        try { Process.Start(new ProcessStartInfo(path) { UseShellExecute = true }); }
        catch { MessageBox.Show(T("请手动打开以下地址","Open this location manually") + "\n" + path, Title); }
    }
    static string Explain(string code) {
        if (code.Contains("PORT_UNAVAILABLE")) return T("端口 19453 已被其他服务占用。请检查旧版托盘程序，再重试。",
            "Port 19453 is in use. Check for an older desktop instance, then retry.");
        if (code.Contains("CATALOG") || code.Contains("PROJECT_MISSING")) return T(
            "本机数据库缺失或损坏。已停止启动。请保留原文件并检查备份。可在独立源码版中打开备份，恢复到新副本。",
            "Missing or damaged database. Startup stopped. Keep the original files. Use a separate source edition to restore a backup.");
        if (code.Contains("DATA_PATH")) return T("无法访问数据目录。请检查可用空间、权限和路径。","Check your data folder, permissions and free space.");
        return T("无法启动。请将整个 ZIP 重新解压到独立目录，保留原数据。","Cannot start. Extract the entire ZIP to a separate folder and keep your data.");
    }
    static Process Child(string action) {
        var info = new ProcessStartInfo(Path.Combine(Root, "runtime", "python.exe"),
                    "-I -B -X utf8 panorama\\desktop.py " + action) {
            WorkingDirectory = Root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardInput = true,
            StandardOutputEncoding = Encoding.UTF8
        };
        return Process.Start(info);
    }
    static string Receive(Process child) {
        var task = Task.Factory.StartNew(() => child.StandardOutput.ReadLine());
        if (!task.Wait(25000)) return "ERROR TIMEOUT";
        return task.Result ?? "ERROR PACKAGE";
    }
    static void Diagnostics() {
        string result;
        try { using (var proc = Child("check")) result = Receive(proc); }
        catch { result = "ERROR PACKAGE"; }
        string[] status = result.Split(' ');
        bool ok = result.StartsWith("OK ") && status.Length == 6;
        string details = ok ? T("运行环境与数据目录检查通过", "Runtime and data checks passed") + "\n\n" +
            "Python  " + status[3] + "     SQLite  " + status[4] + "\n" +
            (status[1] == "new" ? T("首次启动，尚无本机数据库。","No desktop database yet.") : T("已识别现有数据库。","Existing catalog detected.")) + "\n" +
            (status[2] == "git" ? T("已检测到 Git。","Git detected.") : T("未检测到 Git。普通文件夹可正常建档，代码交接需要 Git。","No Git. Plain folders work. Code handoff requires Git.")) + "\n\n" +
            (status[5] == "online" ? T("本机服务已连接，建档模块已就绪。","Local service connected. Project setup is ready.") :
             status[5] == "offline" ? T("本机服务未启动。请双击 Dev Panorama.exe。","Local service offline. Open Dev Panorama.exe.") :
             T("未连接到当前版本，请检查端口 19453 和旧版托盘程序。","Cannot reach this build. Check port 19453 and older tray instances."))
            : Explain(result) + "\n" + result;
        MessageBox.Show(details + "\n\n" + T("程序目录", "Application") + "\n" + Root + "\n\n" +
             T("数据目录","Data") + "\n" + Home, Title, MessageBoxButtons.OK,
             ok ? MessageBoxIcon.Information : MessageBoxIcon.Warning);
    }
    static void RunTray(Process child) {
        using (var icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath))
        using (var menu = new ContextMenuStrip())
        using (var tray = new NotifyIcon())
        using (var monitor = new Timer()) {
            tray.Icon = icon;
            tray.Text = Title;
            menu.Items.Add(T("打开全景台","Open dashboard"),null,(s,e) => Open(Url));
            menu.Items.Add(T("检查更新与备份","Updates and backups"),null,(s,e) => Open(Url + "#/data"));
            menu.Items.Add(T("打开数据目录","Open data folder"),null,(s,e) => Open(Home));
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(T("创建桌面快捷方式","Create desktop shortcut"),null,(s,e) => {
                using (var proc = Child("shortcut")) {
                    string response = Receive(proc);
                    MessageBox.Show(response == "created" ? T("快捷方式已创建。","Shortcut created.") :
                        response == "present" ? T("快捷方式已存在。","Shortcut already exists.") :
                        T("无法创建，已保留原有文件。","Could not create shortcut. Existing files were kept."),Title);
                }
            });
            menu.Items.Add(T("启动诊断","Run diagnostics"),null,(s,e) => Diagnostics());
            menu.Items.Add(T("退出托特控制台","Quit Thoth Console"),null,(s,e) => Application.ExitThread());
            tray.ContextMenuStrip = menu;
            tray.DoubleClick += (s,e) => Open(Url);
            tray.Visible = true;
            var signal = child.StandardOutput.ReadLineAsync();
            monitor.Interval = 1500;
            monitor.Tick += (s,e) => {
                if (signal.Status == TaskStatus.RanToCompletion && signal.Result == "UPDATE") {
                    monitor.Stop();
                    Application.ExitThread();
                    return;
                }
                if (child.HasExited) {
                    monitor.Stop();
                    MessageBox.Show(T("本机服务已退出。请运行启动诊断后重试。","Local server stopped. Run diagnostics and retry."),Title);
                    Application.ExitThread();
                }
            };
            monitor.Start();
            Application.Run();
            tray.Visible = false;
        }
    }

    [STAThread]
    static int Main(string[] args) {
        if (args.Length == 5 && (args[0] == "--apply" || args[0] == "--test-swap"))
            return Update.Apply(args);
        bool check = args.Length == 1 && args[0] == "--check";
        bool control = args.Length == 1 && args[0] == "--control";
        bool background = args.Length == 1 && args[0] == "--background";
        Application.EnableVisualStyles();
        try {
            if (args.Length == 2 && args[0] == "--pick") return Pick(args[1]);
            if (args.Length == 1 && args[0] == "--diagnostics") { Diagnostics(); return 0; }
            string fragment = "";
            if (args.Length == 2 && args[0] == "--project" && Regex.IsMatch(args[1], "^[a-z0-9][a-z0-9_-]{0,47}$"))
                fragment = "#" + args[1] + "/home";
            else if (args.Length != 0 && !check && !control && !background) return 2;
            using (var child = Child(check ? "check" : "start")) {
                try {
                    string status = Receive(child);
                    if (check || control) Console.WriteLine(status);
                    if (check) return status.StartsWith("OK ") ? 0 : 1;
                    bool existing = status.StartsWith("EXISTING 19453 ");
                    if (!existing && !status.StartsWith("READY 19453 ")) {
                        if (!control) MessageBox.Show(Explain(status) + "\n\n" + status + "\n" + Home,Title);
                        return 1;
                    }
                    if (!control && !background) Open(Url + fragment);
                    if (!existing) {
                        if (control) Console.ReadLine();
                        else RunTray(child);
                    }
                } finally {
                    if (!child.HasExited) {
                        child.StandardInput.Close();
                        child.WaitForExit(6000);
                    }
                }
            }
            return 0;
        } catch {
            if (check || control) Console.WriteLine("ERROR PACKAGE");
            else MessageBox.Show(Explain("PACKAGE") + "\n" + Root,Title);
            return 1;
        }
    }
}
