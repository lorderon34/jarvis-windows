using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Windows.Forms;

internal static class Launcher
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr FindWindow(string name, string title);
    [DllImport("user32.dll")]
    private static extern bool ShowWindowAsync(IntPtr hwnd, int command);
    [DllImport("user32.dll")]
    private static extern bool SetForegroundWindow(IntPtr hwnd);

    [STAThread]
    private static int Main()
    {
        try
        {
            var window = FindWindow(null, "J.A.R.V.I.S. — Central pessoal");
            if (window != IntPtr.Zero)
            {
                ShowWindowAsync(window, 9);
                SetForegroundWindow(window);
                return 0;
            }
            string root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "JARVIS");
            var versions = new JavaScriptSerializer().Deserialize<Dictionary<string,string>>(
                File.ReadAllText(Path.Combine(root,"versions.json")));
            string current = versions["current"];
            if (!Regex.IsMatch(current, @"\A[0-9]{8}-[0-9]{6}-[0-9a-f]{8}\z"))
                throw new InvalidDataException("Versão instalada inválida.");
            string release = Path.Combine(root,"releases",current);
            var start = new ProcessStartInfo(Path.Combine(release,".venv","Scripts","pythonw.exe"), "main.py");
            start.WorkingDirectory = release;
            start.UseShellExecute = false;
            Process.Start(start);
            return 0;
        }
        catch (Exception exc)
        {
            MessageBox.Show("Execute Instalar.cmd para instalar ou reparar o aplicativo.\n\n" + exc.Message,
                "J.A.R.V.I.S.", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
    }
}
