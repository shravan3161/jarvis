using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Jarvis setup")]
[assembly: AssemblyProduct("Jarvis")]
[assembly: AssemblyDescription("Sets Jarvis up, updates and removes it")]
[assembly: ComVisible(false)]
[assembly: TargetFramework(".NETFramework,Version=v4.8", FrameworkDisplayName = ".NET Framework 4.8")]

namespace JarvisSetup
{
    static class Program
    {
        /// <summary>0: done. 1: it couldn't be done, for a reason that has been said. 2: something unexpected.</summary>
        [STAThread]
        static int Main(string[] arguments)
        {
            bool quiet = arguments.Contains("--quiet");
            if (quiet)
                Console.SetOut(new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush = true });
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Work work = null;
            try
            {
                Wishes wishes = Wishes.Read(arguments);
                work = new Work(wishes);
                if (Files.IsInside(Assembly.GetExecutingAssembly().Location, work.Places.Program))
                {
                    GoOnOutside(work, arguments);
                    return 0;
                }
                return Alone(work, wishes);
            }
            catch (Exception error)
            {
                string text = error is Problem ? error.Message : Texts.Unexpected(error.Message, work == null ? "" : work.OldVersion);
                if (work != null && !(error is Problem))
                    work.Log.Write(error.ToString());
                if (quiet)
                    Console.Out.WriteLine("PROBLEM: " + text);
                else
                    MessageBox.Show(text, Texts.Window, MessageBoxButtons.OK, MessageBoxIcon.Information);
                return error is Problem ? 1 : 2;
            }
        }

        /// <summary>Two setups at the same time would get into each other's way.</summary>
        static int Alone(Work work, Wishes wishes)
        {
            string name = @"Local\Jarvis-setup-" + BitConverter.ToString(SHA256.Create().ComputeHash(Encoding.UTF8.GetBytes(work.Places.Program.ToLowerInvariant())), 0, 8);
            using (EventWaitHandle wanted = new EventWaitHandle(false, EventResetMode.AutoReset, name + "-show"))
            using (Mutex only = new Mutex(false, name))
            {
                if (!IsFree(only))
                {
                    Native.GiveWay();
                    wanted.Set();
                    if (wishes.Quiet)
                        throw new Problem(Texts.RunsAlready);
                    return 1;
                }
                if (wishes.Quiet)
                    Quietly(work, wishes);
                else
                    Application.Run(new SetupWindow(work, wishes, wanted));
                return 0;
            }
        }

        static bool IsFree(Mutex only)
        {
            try
            {
                return only.WaitOne(1000);
            }
            catch (AbandonedMutexException)         // the last one was ended in the middle
            {
                return true;
            }
        }

        static void Quietly(Work work, Wishes wishes)
        {
            work.Look();
            if (wishes.Remove)
                work.Remove(wishes.WithData);
            else if (work.Situation == Situation.Newer)
                throw new Problem(Texts.Newer(work));
            else
                work.SetUp(wishes.TakeOver, !wishes.NoIcon);
        }

        /// <summary>The setup that lies in Jarvis' folder is started from "Installed apps". It couldn't replace or remove its own folder, so a copy in the folder for temporary files does the work.</summary>
        static void GoOnOutside(Work work, string[] arguments)
        {
            string copy = Path.Combine(work.Places.Work, "Jarvis setup.exe");
            Files.CopyWhole(Assembly.GetExecutingAssembly().Location, copy);
            Process.Start(new ProcessStartInfo(copy, string.Join(" ", arguments.Select(a => a.Contains(" ") ? "\"" + a + "\"" : a))) { UseShellExecute = false, WorkingDirectory = work.Places.Work });
        }
    }
}
