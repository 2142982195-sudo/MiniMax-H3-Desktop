using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading;
using System.Windows.Forms;

namespace MiniMaxH3Setup
{
    public class SetupForm : Form
    {
        private Label lblGpu;
        private RadioButton rb50;
        private RadioButton rb3040;
        private TextBox txtDir;
        private Button btnBrowse;
        private CheckBox chkMirror;
        private CheckBox chkShortcut;
        private ProgressBar progBar;
        private Label lblStep;
        private TextBox txtLog;
        private Button btnInstall;
        private bool isInstalling = false;

        public SetupForm()
        {
            this.Text = "MiniMax H3 本地视频生成器 — 一键安装向导";
            this.Size = new Size(680, 580);
            this.StartPosition = FormStartPosition.CenterScreen;
            this.FormBorderStyle = FormBorderStyle.FixedDialog;
            this.MaximizeBox = false;
            this.BackColor = Color.FromArgb(15, 22, 36);
            this.ForeColor = Color.FromArgb(232, 238, 252);
            this.Font = new Font("Microsoft YaHei", 9.5f);

            BuildUI();
            DetectGpuAsync();
        }

        private void BuildUI()
        {
            Panel header = new Panel { Dock = DockStyle.Top, Height = 76, BackColor = Color.FromArgb(22, 32, 54) };
            Label title = new Label
            {
                Text = "MiniMax H3 Desktop 一键安装程序",
                Font = new Font("Microsoft YaHei", 15f, FontStyle.Bold),
                ForeColor = Color.White,
                Location = new Point(22, 14),
                AutoSize = true
            };
            Label sub = new Label
            {
                Text = "自动部署独立 Python 3.13 + ComfyUI + SageAttention 加速 + 极简桌面软件",
                Font = new Font("Microsoft YaHei", 9f),
                ForeColor = Color.FromArgb(148, 175, 218),
                Location = new Point(24, 46),
                AutoSize = true
            };
            header.Controls.Add(title);
            header.Controls.Add(sub);
            this.Controls.Add(header);

            lblGpu = new Label
            {
                Text = "正在检测本机显卡...",
                Location = new Point(24, 92),
                Size = new Size(620, 24),
                ForeColor = Color.FromArgb(110, 231, 183)
            };
            this.Controls.Add(lblGpu);

            GroupBox grpGpu = new GroupBox
            {
                Text = " 1. 选择显卡架构（不支持 10 / 20 系与 A 卡） ",
                Location = new Point(24, 122),
                Size = new Size(616, 82),
                ForeColor = Color.FromArgb(180, 200, 235)
            };
            rb50 = new RadioButton
            {
                Text = "RTX 50 系 (Blackwell · CUDA 13.0 + SageAttention FP8++)",
                Location = new Point(16, 24),
                AutoSize = true,
                ForeColor = Color.White,
                Checked = true
            };
            rb3040 = new RadioButton
            {
                Text = "RTX 30 / 40 系 (CUDA 12.8 + SageAttention Auto)",
                Location = new Point(16, 52),
                AutoSize = true,
                ForeColor = Color.White
            };
            grpGpu.Controls.Add(rb50);
            grpGpu.Controls.Add(rb3040);
            this.Controls.Add(grpGpu);

            Label lblDir = new Label
            {
                Text = "2. 安装路径（请保持纯英文短路径，勿放桌面）：",
                Location = new Point(24, 216),
                AutoSize = true,
                ForeColor = Color.FromArgb(180, 200, 235)
            };
            this.Controls.Add(lblDir);

            string defaultDrive = Directory.Exists(@"D:\") ? @"D:\" : @"C:\";
            txtDir = new TextBox
            {
                Text = Path.Combine(defaultDrive, "MiniMax-H3-Desktop"),
                Location = new Point(24, 240),
                Size = new Size(516, 26),
                BackColor = Color.FromArgb(26, 36, 58),
                ForeColor = Color.White,
                BorderStyle = BorderStyle.FixedSingle
            };
            btnBrowse = new Button
            {
                Text = "浏览...",
                Location = new Point(550, 239),
                Size = new Size(90, 27),
                BackColor = Color.FromArgb(40, 56, 88),
                ForeColor = Color.White,
                FlatStyle = FlatStyle.Flat
            };
            btnBrowse.Click += (s, e) =>
            {
                using (FolderBrowserDialog fbd = new FolderBrowserDialog())
                {
                    fbd.SelectedPath = txtDir.Text;
                    if (fbd.ShowDialog() == DialogResult.OK)
                        txtDir.Text = fbd.SelectedPath;
                }
            };
            this.Controls.Add(txtDir);
            this.Controls.Add(btnBrowse);

            chkMirror = new CheckBox
            {
                Text = "启用国内高速镜像（清华 PyPI + 南大 PyTorch + GitHub 镜像自动回退）",
                Location = new Point(24, 276),
                AutoSize = true,
                Checked = true,
                ForeColor = Color.FromArgb(200, 220, 255)
            };
            chkShortcut = new CheckBox
            {
                Text = "在桌面创建“MiniMax H3 视频生成器”快捷方式",
                Location = new Point(24, 302),
                AutoSize = true,
                Checked = true,
                ForeColor = Color.FromArgb(200, 220, 255)
            };
            this.Controls.Add(chkMirror);
            this.Controls.Add(chkShortcut);

            lblStep = new Label
            {
                Text = "就绪，点击下方按钮开始一键安装（约需 5~10 分钟，取决于网速）",
                Location = new Point(24, 338),
                Size = new Size(616, 22),
                ForeColor = Color.FromArgb(147, 197, 253)
            };
            progBar = new ProgressBar
            {
                Location = new Point(24, 364),
                Size = new Size(616, 18),
                Minimum = 0,
                Maximum = 100
            };
            txtLog = new TextBox
            {
                Location = new Point(24, 392),
                Size = new Size(616, 92),
                Multiline = true,
                ReadOnly = true,
                ScrollBars = ScrollBars.Vertical,
                BackColor = Color.FromArgb(9, 13, 22),
                ForeColor = Color.FromArgb(160, 180, 210),
                Font = new Font("Consolas", 8.5f),
                BorderStyle = BorderStyle.FixedSingle
            };
            this.Controls.Add(lblStep);
            this.Controls.Add(progBar);
            this.Controls.Add(txtLog);

            btnInstall = new Button
            {
                Text = "开始一键安装",
                Location = new Point(24, 494),
                Size = new Size(616, 38),
                BackColor = Color.FromArgb(79, 124, 255),
                ForeColor = Color.White,
                Font = new Font("Microsoft YaHei", 11f, FontStyle.Bold),
                FlatStyle = FlatStyle.Flat
            };
            btnInstall.FlatAppearance.BorderSize = 0;
            btnInstall.Click += BtnInstall_Click;
            this.Controls.Add(btnInstall);
        }

        private void DetectGpuAsync()
        {
            ThreadPool.QueueUserWorkItem(_ =>
            {
                try
                {
                    string outStr = RunCapture("nvidia-smi", "--query-gpu=name,memory.total,driver_version --format=csv,noheader");
                    if (!string.IsNullOrWhiteSpace(outStr))
                    {
                        string line = outStr.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries)[0].Trim();
                        this.BeginInvoke(new Action(() =>
                        {
                            lblGpu.Text = "检测到显卡：" + line;
                            if (line.IndexOf("50", StringComparison.OrdinalIgnoreCase) >= 0 && line.IndexOf("RTX", StringComparison.OrdinalIgnoreCase) >= 0)
                                rb50.Checked = true;
                            else
                                rb3040.Checked = true;
                        }));
                        return;
                    }
                }
                catch { }
                this.BeginInvoke(new Action(() =>
                {
                    lblGpu.Text = "未检测到 NVIDIA 显卡（或未安装驱动），请手动选择对应架构。";
                    lblGpu.ForeColor = Color.FromArgb(251, 191, 36);
                }));
            });
        }

        private void Log(string msg)
        {
            if (this.IsDisposed) return;
            this.BeginInvoke(new Action(() =>
            {
                txtLog.AppendText("[" + DateTime.Now.ToString("HH:mm:ss") + "] " + msg + Environment.NewLine);
            }));
        }

        private void SetProgress(int pct, string text)
        {
            if (this.IsDisposed) return;
            this.BeginInvoke(new Action(() =>
            {
                progBar.Value = Math.Max(0, Math.Min(100, pct));
                lblStep.Text = text;
            }));
        }

        private void BtnInstall_Click(object sender, EventArgs e)
        {
            if (isInstalling) return;
            string targetDir = txtDir.Text.Trim();
            if (string.IsNullOrEmpty(targetDir))
            {
                MessageBox.Show("请选择有效的安装目录。", "提示", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            foreach (char ch in targetDir)
            {
                if (ch > 127)
                {
                    MessageBox.Show("安装路径不能包含中文字符，请改为纯英文路径（例如 D:\\MiniMax-H3-Desktop）。", "路径提示", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
            }

            isInstalling = true;
            btnInstall.Enabled = false;
            btnBrowse.Enabled = false;
            rb50.Enabled = false;
            rb3040.Enabled = false;
            txtDir.Enabled = false;

            bool is50 = rb50.Checked;
            bool useMirror = chkMirror.Checked;
            bool makeShortcut = chkShortcut.Checked;

            Thread t = new Thread(() => DoInstall(targetDir, is50, useMirror, makeShortcut));
            t.IsBackground = true;
            t.Start();
        }

        private void DoInstall(string rootDir, bool is50, bool useMirror, bool makeShortcut)
        {
            try
            {
                Directory.CreateDirectory(rootDir);
                string tmpDir = Path.Combine(rootDir, "_setup_tmp");
                Directory.CreateDirectory(tmpDir);

                // [1/6] 下载 uv 并创建独立 Python 3.13 环境
                SetProgress(8, "[1/6] 正在下载绿色 uv 与独立 Python 3.13...");
                string uvZip = Path.Combine(tmpDir, "uv.zip");
                string uvDir = Path.Combine(tmpDir, "uv_bin");
                Directory.CreateDirectory(uvDir);
                DownloadGithub("https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip", uvZip, useMirror);
                RunCmd("tar.exe", "-xf \"" + uvZip + "\" -C \"" + uvDir + "\"", rootDir);
                string uvExe = FindFile(uvDir, "uv.exe");
                if (uvExe == null) throw new Exception("解压 uv.exe 失败");

                string pyDir = Path.Combine(rootDir, "python_embeded");
                Log("正在创建独立 Python 3.13 环境...");
                RunCmd(uvExe, "venv \"" + pyDir + "\" --python 3.13 --seed --relocatable", rootDir);
                string pyExe = Path.Combine(pyDir, "Scripts", "python.exe");
                if (!File.Exists(pyExe)) pyExe = Path.Combine(pyDir, "python.exe");
                if (!File.Exists(pyExe)) throw new Exception("未找到已创建的 Python 3.13 解释器");

                // [2/6] 下载 ComfyUI 本体
                SetProgress(22, "[2/6] 正在下载并解压 ComfyUI 本体...");
                string comfyZip = Path.Combine(tmpDir, "comfyui.zip");
                DownloadGithub("https://github.com/Comfy-Org/ComfyUI/archive/refs/heads/master.zip", comfyZip, useMirror);
                string comfyDst = Path.Combine(rootDir, "ComfyUI");
                ExtractGithubZipTo(comfyZip, comfyDst, tmpDir);

                // [3/6] 安装 PyTorch + Triton + SageAttention + ComfyUI 核心依赖
                SetProgress(40, "[3/6] 正在安装 PyTorch、Triton 与 SageAttention 2.2 加速库...");
                string torchUrl = is50
                    ? (useMirror ? "https://mirror.nju.edu.cn/pytorch/whl/cu130" : "https://download.pytorch.org/whl/cu130")
                    : (useMirror ? "https://mirror.nju.edu.cn/pytorch/whl/cu128" : "https://download.pytorch.org/whl/cu128");
                string pypiUrl = useMirror ? "https://pypi.tuna.tsinghua.edu.cn/simple" : "https://pypi.org/simple";
                string torchSpec = is50 ? "torch==2.12.1+cu130 torchvision torchaudio" : "torch==2.11.0+cu128 torchvision torchaudio";

                Log("正在安装 PyTorch (" + (is50 ? "cu130" : "cu128") + ")...");
                RunCmd(uvExe, "pip install --python \"" + pyExe + "\" --index-strategy unsafe-best-match --index-url " + torchUrl + " --extra-index-url " + pypiUrl + " " + torchSpec, rootDir);

                Log("正在安装 ComfyUI 核心依赖与 triton-windows...");
                string reqPath = Path.Combine(comfyDst, "requirements.txt");
                RunCmd(uvExe, "pip install --python \"" + pyExe + "\" -i " + pypiUrl + " -r \"" + reqPath + "\" triton-windows av gguf accelerate bitsandbytes", rootDir);

                string sageUrl = is50
                    ? "https://github.com/woct0rdho/SageAttention/releases/download/v2.2.0-windows.post6/sageattention-2.2.0+cu130torch2.10.0andhigher.post6-cp310-abi3-win_amd64.whl"
                    : "https://github.com/woct0rdho/SageAttention/releases/download/v2.2.0-windows.post6/sageattention-2.2.0+cu128torch2.10.0andhigher.post6-cp310-abi3-win_amd64.whl";
                string sageWhl = Path.Combine(tmpDir, Path.GetFileName(sageUrl));
                DownloadGithub(sageUrl, sageWhl, useMirror);
                RunCmd(uvExe, "pip install --python \"" + pyExe + "\" --no-deps \"" + sageWhl + "\"", rootDir);

                // [4/6] 下载并部署 7 个必备插件
                SetProgress(68, "[4/6] 正在安装 MiniMax H3 加速与长视频插件...");
                string cnRoot = Path.Combine(comfyDst, "custom_nodes");
                Directory.CreateDirectory(cnRoot);
                string[,] nodes = new string[,] {
                    { "comfyui-minimax-h3-turbo", "https://github.com/larryvrh/ComfyUI-MiniMax-H3-Turbo/archive/refs/heads/main.zip" },
                    { "comfyui-h3-motion-context", "https://github.com/NikoDemon80/ComfyUI-H3-Motion-Context/archive/refs/heads/main.zip" },
                    { "comfyui-kjnodes", "https://github.com/kijai/ComfyUI-KJNodes/archive/refs/heads/main.zip" },
                    { "comfyui-impact-pack", "https://github.com/ltdrdata/ComfyUI-Impact-Pack/archive/refs/heads/Main.zip" },
                    { "comfyui-easy-use", "https://github.com/yolain/ComfyUI-Easy-Use/archive/refs/heads/main.zip" },
                    { "comfyui-mixlab-nodes", "https://github.com/MixLabPro/comfyui-mixlab-nodes/archive/refs/heads/main.zip" },
                    { "ComfyUI-GGUF", "https://github.com/city96/ComfyUI-GGUF/archive/refs/heads/main.zip" }
                };
                for (int i = 0; i < nodes.GetLength(0); i++)
                {
                    string nName = nodes[i, 0];
                    string nUrl = nodes[i, 1];
                    Log("安装插件: " + nName);
                    string nz = Path.Combine(tmpDir, nName + ".zip");
                    DownloadGithub(nUrl, nz, useMirror);
                    string nDst = Path.Combine(cnRoot, nName);
                    ExtractGithubZipTo(nz, nDst, tmpDir);
                    string nReq = Path.Combine(nDst, "requirements.txt");
                    if (File.Exists(nReq))
                    {
                        try { RunCmd(uvExe, "pip install --python \"" + pyExe + "\" -i " + pypiUrl + " -r \"" + nReq + "\"", rootDir); }
                        catch (Exception ex) { Log("插件依赖警告(" + nName + "): " + ex.Message); }
                    }
                }

                // [5/6] 拉取 MiniMax-H3-Desktop 桌面软件并编译启动器 EXE
                SetProgress(88, "[5/6] 正在配置桌面端界面与启动程序...");
                string appZip = Path.Combine(tmpDir, "h3desktop.zip");
                string appExtract = Path.Combine(tmpDir, "h3desktop_src");
                DownloadGithub("https://github.com/2142982195-sudo/MiniMax-H3-Desktop/archive/refs/heads/main.zip", appZip, useMirror);
                ExtractGithubZipTo(appZip, appExtract, tmpDir);

                CopyDir(Path.Combine(appExtract, "app"), Path.Combine(rootDir, "app"));
                string wfDst = Path.Combine(comfyDst, "user", "default", "workflows");
                Directory.CreateDirectory(wfDst);
                CopyDir(Path.Combine(appExtract, "workflows"), wfDst);

                string profileJson = is50
                    ? "{\"tier\":\"rtx50\",\"sage_mode\":\"sageattn_qk_int8_pv_fp8_cuda++\",\"label\":\"RTX 50 系专属版 (CUDA 13.0)\"}"
                    : "{\"tier\":\"rtx3040\",\"sage_mode\":\"auto\",\"label\":\"RTX 30/40 系专属版 (CUDA 12.8)\"}";
                File.WriteAllText(Path.Combine(rootDir, "app", "profile.json"), profileJson, new UTF8Encoding(false));

                // 编译原生无黑框 EXE
                string csc = @"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe";
                string exeOut = Path.Combine(rootDir, "MiniMax_H3_视频生成器.exe");
                string csPath = Path.Combine(appExtract, "launcher", "Launcher.cs");
                string icoPath = Path.Combine(appExtract, "launcher", "app.ico");
                RunCmd(csc, "/nologo /target:winexe /optimize+ /win32icon:\"" + icoPath + "\" /reference:System.Windows.Forms.dll /out:\"" + exeOut + "\" \"" + csPath + "\"", rootDir);

                // [6/6] 创建桌面快捷方式与清理临时文件
                SetProgress(96, "[6/6] 正在创建快捷方式并清理临时文件...");
                if (makeShortcut) CreateDesktopShortcut(exeOut, rootDir);
                try { Directory.Delete(tmpDir, true); } catch { }

                SetProgress(100, "安装完成！现在可以启动 MiniMax H3 视频生成器。");
                Log("全部安装完成：" + rootDir);

                this.BeginInvoke(new Action(() =>
                {
                    DialogResult dr = MessageBox.Show(
                        "MiniMax H3 Desktop 已安装完成！\n\n安装目录：" + rootDir + "\n\n是否立即打开软件？（首次使用可在软件内【模型下载】一键高速拉取模型）",
                        "安装成功",
                        MessageBoxButtons.YesNo,
                        MessageBoxIcon.Information
                    );
                    if (dr == DialogResult.Yes && File.Exists(exeOut))
                        Process.Start(new ProcessStartInfo { FileName = exeOut, WorkingDirectory = rootDir, UseShellExecute = true });
                    this.Close();
                }));
            }
            catch (Exception ex)
            {
                Log("安装失败: " + ex.Message);
                SetProgress(0, "安装出错，请查看下方日志。");
                this.BeginInvoke(new Action(() =>
                {
                    MessageBox.Show("安装过程中遇到错误：\n" + ex.Message, "安装失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    isInstalling = false;
                    btnInstall.Enabled = true;
                    btnBrowse.Enabled = true;
                    rb50.Enabled = true;
                    rb3040.Enabled = true;
                    txtDir.Enabled = true;
                }));
            }
        }

        private void DownloadGithub(string rawUrl, string dstPath, bool useMirror)
        {
            string[] candidates = useMirror
                ? new string[] { "https://gh-proxy.com/" + rawUrl, "https://ghfast.top/" + rawUrl, rawUrl }
                : new string[] { rawUrl };
            foreach (string u in candidates)
            {
                Log("下载: " + u);
                int rc = RunCmdNoThrow("curl.exe", "-fL --retry 2 --connect-timeout 15 -o \"" + dstPath + "\" \"" + u + "\"", Path.GetDirectoryName(dstPath));
                if (rc == 0 && File.Exists(dstPath) && new FileInfo(dstPath).Length > 1024)
                    return;
            }
            throw new Exception("下载失败: " + rawUrl);
        }

        private void ExtractGithubZipTo(string zipPath, string dstDir, string tmpDir)
        {
            string stage = Path.Combine(tmpDir, "ext_" + Guid.NewGuid().ToString("N").Substring(0, 8));
            Directory.CreateDirectory(stage);
            RunCmd("tar.exe", "-xf \"" + zipPath + "\" -C \"" + stage + "\"", tmpDir);
            string[] subs = Directory.GetDirectories(stage);
            string srcRoot = subs.Length == 1 ? subs[0] : stage;
            if (Directory.Exists(dstDir)) Directory.Delete(dstDir, true);
            CopyDir(srcRoot, dstDir);
            try { Directory.Delete(stage, true); } catch { }
        }

        private static void CopyDir(string src, string dst)
        {
            Directory.CreateDirectory(dst);
            foreach (string f in Directory.GetFiles(src))
                File.Copy(f, Path.Combine(dst, Path.GetFileName(f)), true);
            foreach (string d in Directory.GetDirectories(src))
                CopyDir(d, Path.Combine(dst, Path.GetFileName(d)));
        }

        private static string FindFile(string dir, string name)
        {
            foreach (string f in Directory.GetFiles(dir, name, SearchOption.AllDirectories))
                return f;
            return null;
        }

        private void CreateDesktopShortcut(string targetExe, string workDir)
        {
            string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            string lnk = Path.Combine(desktop, "MiniMax H3 视频生成器.lnk");
            string ps = "$s=(New-Object -COM WScript.Shell).CreateShortcut('" + lnk.Replace("'", "''") + "');"
                      + "$s.TargetPath='" + targetExe.Replace("'", "''") + "';"
                      + "$s.WorkingDirectory='" + workDir.Replace("'", "''") + "';"
                      + "$s.IconLocation='" + targetExe.Replace("'", "''") + ",0';"
                      + "$s.Save()";
            RunCmdNoThrow("powershell", "-NoProfile -ExecutionPolicy Bypass -Command \"" + ps + "\"", workDir);
        }

        private string RunCapture(string file, string args)
        {
            ProcessStartInfo psi = new ProcessStartInfo
            {
                FileName = file, Arguments = args, UseShellExecute = false,
                RedirectStandardOutput = true, CreateNoWindow = true
            };
            using (Process p = Process.Start(psi))
            {
                string o = p.StandardOutput.ReadToEnd();
                p.WaitForExit(5000);
                return o;
            }
        }

        private int RunCmdNoThrow(string file, string args, string workDir)
        {
            ProcessStartInfo psi = new ProcessStartInfo
            {
                FileName = file, Arguments = args, WorkingDirectory = workDir,
                UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true,
                CreateNoWindow = true
            };
            using (Process p = Process.Start(psi))
            {
                p.OutputDataReceived += (s, e) => { if (!string.IsNullOrEmpty(e.Data)) Log(e.Data); };
                p.ErrorDataReceived += (s, e) => { if (!string.IsNullOrEmpty(e.Data) && e.Data.IndexOf("error", StringComparison.OrdinalIgnoreCase) >= 0) Log(e.Data); };
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                p.WaitForExit();
                return p.ExitCode;
            }
        }

        private void RunCmd(string file, string args, string workDir)
        {
            int rc = RunCmdNoThrow(file, args, workDir);
            if (rc != 0) throw new Exception("命令执行失败 (" + rc + "): " + file);
        }

        [STAThread]
        public static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupForm());
        }
    }
}
