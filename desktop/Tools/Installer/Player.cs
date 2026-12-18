using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Mzeka")]
[assembly: AssemblyDescription("Mzeka Desktop music player")]
[assembly: AssemblyCompany("2R")]
[assembly: AssemblyProduct("Mzeka Desktop")]
[assembly: AssemblyVersion("0.0.23.0")]
[assembly: AssemblyFileVersion("0.0.23.0")]
[assembly: AssemblyInformationalVersion("0.0.23")]

internal static class Player
{
    [STAThread]
    private static int Main(string[] args)
    {
        bool check = args.Length == 1 && args[0] == "--self-test";
        try
        {
            string dir = AppDomain.CurrentDomain.BaseDirectory;
            var start = new ProcessStartInfo {
                FileName = Path.Combine(dir, @"runtime\pythonw.exe"),
                Arguments = check ? "-I -B check_player.py" : "-I -B main.py",
                WorkingDirectory = dir, UseShellExecute = false, CreateNoWindow = true
            };
            foreach (string key in new[] { "PYTHONHOME", "PYTHONPATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QML2_IMPORT_PATH" })
                start.EnvironmentVariables.Remove(key);
            using (var player = Process.Start(start))
            {
                if (check)
                {
                    if (!player.WaitForExit(60000)) { player.Kill(); return 9; }
                    return player.ExitCode;
                }
                if (player.WaitForExit(5000) && player.ExitCode != 0)
                    throw new ApplicationException("The music player stopped during startup.");
            }
            return 0;
        }
        catch (Exception error)
        {
            if (!check) MessageBox.Show(error.Message + "\n\nRun Mzeka Setup and choose Repair to restore the application files.",
                                    "Mzeka Desktop", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 2;
        }
    }
}
