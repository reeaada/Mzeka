using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyTitle("Mzeka Setup")]
[assembly: AssemblyDescription("Install, repair or remove Mzeka Desktop")]
[assembly: AssemblyCompany("2R")]
[assembly: AssemblyProduct("Mzeka Desktop")]
[assembly: AssemblyVersion("0.0.23.0")]
[assembly: AssemblyFileVersion("0.0.23.0")]
[assembly: AssemblyInformationalVersion("0.0.23")]

internal static class Package
{
    const string Product = "{0C6A1A42-7C77-44D6-95D9-AAC39A002CAD}";
    const string Digest = "MSI_SHA256";
    const string Flags = " REBOOT=ReallySuppress MSIRESTARTMANAGERCONTROL=Disable";
    internal static readonly string Folder = Path.Combine(Environment.GetFolderPath(
        Environment.SpecialFolder.LocalApplicationData), "Programs", "Mzeka");
    internal static readonly string Player = Path.Combine(Folder, "Mzeka.exe");

    [DllImport("msi.dll", CharSet=CharSet.Unicode, ExactSpelling=true)]
    static extern int MsiQueryProductStateW(string product);
    [DllImport("msi.dll", CharSet=CharSet.Unicode, ExactSpelling=true)]
    static extern uint MsiInstallProductW(string path, string options);
    [DllImport("msi.dll", CharSet=CharSet.Unicode, ExactSpelling=true)]
    static extern uint MsiConfigureProductExW(string product, int level, int state, string options);
    [DllImport("msi.dll")]
    static extern uint MsiSetInternalUI(uint level, IntPtr window);

    internal static bool Installed
    {
        get { int state = MsiQueryProductStateW(Product); return state == 5 || state == 1; }
    }

    internal static void CopyVerified(string path)
    {
        using (var src = Assembly.GetExecutingAssembly().GetManifestResourceStream("Mzeka.msi"))
        using (var hash = SHA256.Create())
        using (var dst = new FileStream(path, FileMode.CreateNew, FileAccess.ReadWrite, FileShare.None))
        {
            src.CopyTo(dst);
            dst.Position = 0;
            if (BitConverter.ToString(hash.ComputeHash(dst)).Replace("-", "") != Digest)
                throw new InvalidDataException("This copy of the installer is damaged. Get a fresh copy and try again.");
        }
    }

    static void CheckPlayerClosed()
    {
        foreach (var proc in Process.GetProcessesByName("pythonw"))
        {
            using (proc)
            {
                string executable;
                try { executable = proc.MainModule.FileName; }
                catch (Win32Exception) { continue; }
                catch (InvalidOperationException) { continue; }
                if (String.Equals(executable, Path.Combine(Folder, @"runtime\pythonw.exe"), StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("Close Mzeka Desktop, then try again.");
            }
        }
    }

    internal static int Run(string action, bool desktop)
    {
        if (action == "Install" && !Installed && MsiQueryProductStateW("{2C2F70B9-C61B-49C4-928B-387E6A70D04D}") != 5 && MsiQueryProductStateW("{5136D763-FA65-43CB-8A00-D55E8B937F63}") != 5 && MsiQueryProductStateW("{87D8D83B-E057-4C4F-A69F-F69C12BD4B55}") != 5 && Directory.Exists(Folder) && Directory.GetFileSystemEntries(Folder).Length > 0)
            throw new IOException("The destination folder already contains files. Move them to a safe location before installing.");
        CheckPlayerClosed();
        string temp = Path.Combine(Path.GetTempPath(), "MzekaSetup-" + Guid.NewGuid().ToString("N"));
        string path = Path.Combine(temp, "Mzeka.msi");
        uint oldLevel = MsiSetInternalUI(2, IntPtr.Zero);
        try
        {
            uint result;
            if (action == "Uninstall")
                result = MsiConfigureProductExW(Product, 0, 2, "REMOVE=ALL" + Flags);
            else
            {
                Directory.CreateDirectory(temp);
                CopyVerified(path);
                string options = action == "Repair" ? "REINSTALL=ALL REINSTALLMODE=vamus" :
                    (desktop ? "ADDLOCAL=Player,Desktop" : "ADDLOCAL=Player");
                result = MsiInstallProductW(path, options + Flags);
            }
            if (result == 1602) throw new OperationCanceledException("Setup was cancelled.");
            if (result == 1618) throw new InvalidOperationException("Windows is installing another app. Wait for it to finish, then try again.");
            if (result == 1638) throw new InvalidOperationException("Another version of Mzeka is already installed. Check Installed apps in Windows Settings.");
            if (result != 0 && result != 3010)
                throw new InvalidOperationException("Windows Installer returned error " + result + ". " + new Win32Exception((int)result).Message);
            if (result == 0 && (action == "Uninstall" ? Installed : (!Installed || !File.Exists(Player))))
                throw new IOException("Windows could not confirm the change. Check Mzeka Desktop in Installed apps.");
            return (int)result;
        }
        finally
        {
            MsiSetInternalUI(oldLevel, IntPtr.Zero);
            try
            {
                if (File.Exists(path)) File.Delete(path);
                if (Directory.Exists(temp)) Directory.Delete(temp, false);
            }
            catch (IOException) {}
            catch (UnauthorizedAccessException) {}
        }
    }
}

internal sealed class SetupWindow : Form
{
    readonly Label title = new Label(), message = new Label(), location = new Label();
    readonly CheckBox desktop = new CheckBox();
    readonly Button primary = new Button(), cancel = new Button(), remove = new Button();
    readonly ProgressBar progress = new ProgressBar();
    readonly ToolTip tip = new ToolTip();
    bool busy, finished;
    static readonly Color canvas = Color.FromArgb(19,19,19), dim = Color.FromArgb(194,194,197);
    static readonly Color red = Color.FromArgb(229,0,10);

    static Image Resource(string name)
    {
        using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
        using (var img = Image.FromStream(s)) return new Bitmap(img);
    }

    static Bitmap Header()
    {
        var art = new Bitmap(1160,308);
        using (var g = Graphics.FromImage(art))
        using (var vinyl = Resource("vinyl.jpg"))
        using (var logo = Resource("logo.png"))
        using (var shade = new LinearGradientBrush(new Rectangle(0,0,1160,308),Color.FromArgb(128,0,0,0),Color.Transparent,0f))
        {
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.DrawImage(vinyl, 0,-39,1160,387);
            g.FillRectangle(shade, 0,0,1160,308);
            g.DrawImage(logo, 64,111,378,85);
        }
        return art;
    }

    void AddText(Label item, int x, int y, int w, int h, float size, Color color, string text, bool strong=false)
    {
        item.Bounds = new Rectangle(x,y,w,h);
        item.ForeColor = color;
        item.Font = new Font("Segoe UI",size,strong ? FontStyle.Bold : FontStyle.Regular);
        item.UseMnemonic = false;
        item.Text = text;
        Controls.Add(item);
    }

    void AddButton(Button item, int x, int w, string label, Color background)
    {
        item.Text = label;
        item.Bounds = new Rectangle(x,399,w,40);
        item.FlatStyle = FlatStyle.Flat;
        item.FlatAppearance.BorderSize = 0;
        item.BackColor = background;
        item.ForeColor = Color.White;
        item.UseVisualStyleBackColor = false;
        item.Cursor = Cursors.Hand;
        item.Font = new Font("Segoe UI",10,FontStyle.Bold);
        Controls.Add(item);
    }

    internal SetupWindow()
    {
        SuspendLayout();
        Text = "Mzeka Desktop Setup";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Font = new Font("Segoe UI",10);
        AutoScaleDimensions = new SizeF(96,96);
        AutoScaleMode = AutoScaleMode.Dpi;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(580,465);
        BackColor = canvas;
        ForeColor = Color.White;
        var header = new PictureBox { Image=Header(), Bounds=new Rectangle(0,0,580,154), SizeMode=PictureBoxSizeMode.StretchImage };
        Controls.Add(header);
        AddText(title,28,174,522,43,19,Color.White,"",true);
        AddText(message,30,223,520,51,10.5f,dim,"");
        AddText(location,30,280,520,26,9.5f,dim,Package.Folder);
        location.AutoEllipsis = true;
        tip.SetToolTip(location,Package.Folder);
        desktop.SetBounds(33,320,495,29);
        desktop.Text = "Create a desktop shortcut";
        desktop.Checked = true;
        desktop.Cursor = Cursors.Hand;
        Controls.Add(desktop);
        progress.SetBounds(33,305,515,9);
        progress.Style = ProgressBarStyle.Marquee;
        progress.Visible = false;
        Controls.Add(progress);
        Controls.Add(new Panel { BackColor=Color.FromArgb(47,47,47), Bounds=new Rectangle(32,374,516,1) });
        AddText(new Label(),30,409,122,26,9,dim,"v0.0.23   /   x64");
        AddButton(primary,410,138,"Install",red);
        AddButton(cancel,302,96,"Cancel",Color.FromArgb(47,47,47));
        AddButton(remove,180,110,"Uninstall",Color.FromArgb(47,47,47));
        AcceptButton = primary;
        CancelButton = cancel;
        cancel.Click += delegate { if (!busy) Close(); };
        primary.Click += async delegate {
            if (!finished) await Change(primary.Text);
            else
            {
                if (primary.Text == "Open Mzeka")
                    try { Process.Start(new ProcessStartInfo(Package.Player) { WorkingDirectory=Package.Folder, UseShellExecute=false }); }
                    catch (Exception e) { MessageBox.Show(this,e.Message,Text); return; }
                Close();
            }
        };
        remove.Click += async delegate {
            if (MessageBox.Show(this,"Remove Mzeka Desktop and its shortcuts from this PC?\n\nYour music, playlists and settings will stay on this PC.",
                "Uninstall Mzeka Desktop",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes)
                await Change("Uninstall");
        };
        FormClosing += (s,e) => { if (busy) e.Cancel = true; };
        Ready(Package.Installed);
        ResumeLayout();
    }

    void Ready(bool installed)
    {
        title.Text = installed ? "Manage Mzeka Desktop" : "Install Mzeka Desktop";
        message.Text = installed ? "Repair the player or remove it from this PC. Your music, playlists and settings will stay where they are." :
            "Mzeka will be installed for your Windows account and added to the Start menu. You’ll need about 310 MB of disk space.";
        location.Visible = true;
        desktop.Visible = !installed;
        remove.Visible = installed;
        primary.Text = installed ? "Repair" : "Install";
    }

    async Task Change(string action)
    {
        if (busy) return;
        busy = true;
        bool shortcut = desktop.Checked;
        bool uninstall = action == "Uninstall";
        title.Text = uninstall ? "Removing Mzeka…" : (action == "Repair" ? "Repairing Mzeka…" : "Installing Mzeka…");
        message.Text = uninstall ? "Removing the player and its shortcuts. Your music will stay on this PC." :
            "Windows is setting up the player and its audio and video tools.";
        desktop.Visible = location.Visible = remove.Visible = false;
        cancel.Enabled = primary.Enabled = false;
        progress.Visible = true;
        try
        {
            int result = await Task.Run(() => Package.Run(action, shortcut));
            finished = true;
            bool restart = result == 3010;
            title.Text = restart ? "Restart required" : (uninstall ? "Mzeka has been removed" : "Mzeka is ready");
            message.Text = restart ? "Restart Windows to finish making changes." : (uninstall ?
                "Your downloads, playlists and settings are still on this PC." :
                "Open Mzeka now or find it in the Start menu. You can uninstall it anytime from Apps in Windows Settings.");
            primary.Text = uninstall || restart ? "Done" : "Open Mzeka";
            cancel.Visible = !uninstall && !restart;
            cancel.Text = "Close";
        }
        catch (Exception e)
        {
            Ready(Package.Installed);
            MessageBox.Show(this,e.Message,"Mzeka Setup",MessageBoxButtons.OK,MessageBoxIcon.Warning);
        }
        finally
        {
            busy = false;
            progress.Visible = false;
            cancel.Enabled = primary.Enabled = true;
            primary.Focus();
        }
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) tip.Dispose();
        base.Dispose(disposing);
    }
}

internal static class Setup
{
    [STAThread]
    static int Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool created;
        using (var guard = new Mutex(true, @"Local\Mzeka.Desktop.Setup",out created))
        {
            if (!created)
            {
                MessageBox.Show("Mzeka Setup is already open.","Mzeka Setup");
                return 1618;
            }
            try
            {
                using (var setup = new SetupWindow()) Application.Run(setup);
                return 0;
            }
            catch (Exception error)
            {
                MessageBox.Show(error.Message,"Mzeka Setup",MessageBoxButtons.OK,MessageBoxIcon.Error);
                return 1;
            }
        }
    }
}
