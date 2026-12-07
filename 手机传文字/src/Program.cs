using System;
using System.IO;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("手机传文字")]
[assembly: AssemblyDescription("通过局域网把手机上的文字发送到电脑")]
[assembly: AssemblyProduct("手机传文字")]
[assembly: AssemblyVersion("2.0.0.0")]
[assembly: AssemblyFileVersion("2.0.0.0")]

namespace PhoneText
{
    internal static class Program
    {
        [STAThread]
        private static void Main()
        {
            AppDomain.CurrentDomain.AssemblyResolve += LoadEmbeddedQrLibrary;
            Run();
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static void Run()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            bool firstInstance;
            using (var instance = new Mutex(true, "Local\\PhoneTextReceiver", out firstInstance))
            {
                if (!firstInstance)
                {
                    MessageBox.Show("电脑接收端已打开。", "手机传文字", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    return;
                }

                try
                {
                    using (var window = new MainWindow())
                        Application.Run(window);
                }
                finally { instance.ReleaseMutex(); }
            }
        }

        private static Assembly LoadEmbeddedQrLibrary(object sender, ResolveEventArgs args)
        {
            if (new AssemblyName(args.Name).Name != "QRCoder")
                return null;

            using (Stream stream = typeof(Program).Assembly.GetManifestResourceStream("PhoneText.QRCoder.dll"))
            using (var bytes = new MemoryStream())
            {
                stream.CopyTo(bytes);
                return Assembly.Load(bytes.ToArray());
            }
        }
    }
}
