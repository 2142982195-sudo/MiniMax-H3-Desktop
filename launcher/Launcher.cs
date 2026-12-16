using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

namespace MiniMaxH3Launcher
{
    static class Program
    {
        [STAThread]
        static void Main(string[] args)
        {
            string baseDir = AppDomain.CurrentDomain.BaseDirectory;
            string[] pyCandidates = new string[] {
                Path.Combine(baseDir, "python_embeded", "pythonw.exe"),
                Path.Combine(baseDir, "python_embeded", "Scripts", "pythonw.exe"),
                Path.Combine(baseDir, "python_embeded", "python.exe"),
                Path.Combine(baseDir, "python_embeded", "Scripts", "python.exe")
            };
            string exeToUse = null;
            foreach (string c in pyCandidates) { if (File.Exists(c)) { exeToUse = c; break; } }
            string serverPyc = Path.Combine(baseDir, "app", "launcher_server.pyc");
            string serverPy = Path.Combine(baseDir, "app", "launcher_server.py");
            string serverEntry = File.Exists(serverPyc) ? serverPyc : serverPy;

            if (exeToUse == null || !File.Exists(serverEntry))
            {
                MessageBox.Show(
                    "未找到运行环境或程序文件，请确认已完整解压压缩包后再运行。",
                    "MiniMax H3 视频生成器",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Warning
                );
                return;
            }

            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = exeToUse;
                psi.Arguments = "-s \"" + serverEntry + "\"";
                psi.WorkingDirectory = baseDir;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;

                psi.EnvironmentVariables.Remove("PYTHONHOME");
                psi.EnvironmentVariables.Remove("PYTHONPATH");
                psi.EnvironmentVariables.Remove("HTTP_PROXY");
                psi.EnvironmentVariables.Remove("HTTPS_PROXY");
                psi.EnvironmentVariables.Remove("ALL_PROXY");
                psi.EnvironmentVariables["NO_PROXY"] = "127.0.0.1,localhost";
                psi.EnvironmentVariables["PYTHONUTF8"] = "1";
                psi.EnvironmentVariables["HF_ENDPOINT"] = "https://hf-mirror.com";
                psi.EnvironmentVariables["TRITON_DEFAULT_FP_FUSION"] = "1";

                Process.Start(psi);
            }
            catch (Exception ex)
            {
                MessageBox.Show(
                    "启动失败：" + ex.Message,
                    "MiniMax H3 视频生成器",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
            }
        }
    }
}
