using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using Microsoft.Win32;

namespace JarvisSetup
{
    /// <summary>What has to be known about this PC before anything is loaded. A trial can pretend that it is another one.</summary>
    sealed class Facts
    {
        readonly string[] _pretended;
        readonly string _drive;

        public Facts(string pretended, string program)
        {
            _pretended = (pretended ?? "").Split(',');
            _drive = Path.GetPathRoot(program);
        }

        string Pretended(string what)
        {
            string found = _pretended.FirstOrDefault(p => p.StartsWith(what + "="));
            return found == null ? null : found.Substring(what.Length + 1);
        }

        /// <summary>The step of the work at which somebody presses Stop, in a trial. Otherwise 0.</summary>
        public int PressesStopAt
        {
            get { return int.Parse(Pretended("stop") ?? "0"); }
        }

        /// <summary>Does this file or folder belong to the person who runs the setup?</summary>
        public bool IsOurs(string path)
        {
            string stranger = Pretended("stranger");
            return (stranger == null || (path + "\\").IndexOf("\\" + stranger + "\\", StringComparison.OrdinalIgnoreCase) < 0) && Files.IsOurs(path);
        }

        /// <summary>The name of a Windows that is too old, or null.</summary>
        public string OldSystem
        {
            get
            {
                Version version = Environment.OSVersion.Version;
                int build = int.Parse(Pretended("build") ?? version.Build.ToString());
                return build >= 19041 ? null : build >= 10240 ? "an old version of Windows 10" : "an older Windows";
            }
        }

        [DllImport("kernel32.dll")]
        static extern bool IsWow64Process2(IntPtr process, out ushort emulated, out ushort real);

        /// <summary>A processor of Intel's or AMD's kind. False on a PC with an ARM processor, where this program is only emulated.</summary>
        public bool IsX64
        {
            get
            {
                ushort emulated, real;
                return Pretended("arm") == null && IsWow64Process2(Process.GetCurrentProcess().Handle, out emulated, out real) && real == 0x8664;
            }
        }

        /// <summary>Jarvis' window is drawn by a part of Windows that every Windows 11 brings, and nearly every Windows 10. The places are those where jarvis/ui/window.py looks.</summary>
        public bool HasWebView
        {
            get
            {
                const string client = @"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}";
                return Pretended("webview") == null && (Has(Registry.LocalMachine, @"SOFTWARE\WOW6432Node\" + client) || Has(Registry.CurrentUser, @"Software\" + client));
            }
        }

        static bool Has(RegistryKey hive, string path)
        {
            using (RegistryKey key = hive.OpenSubKey(path))
                return key != null && key.GetValue("pv") != null;
        }

        /// <summary>1: Windows stops every program without a paid signature, also the parts of Jarvis that come from others.</summary>
        public bool HasSmartAppControl
        {
            get
            {
                if (Pretended("smart") != null)
                    return true;
                using (RegistryKey key = Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Control\CI\Policy"))
                    return key != null && Equals(key.GetValue("VerifiedAndReputablePolicyState"), 1);
            }
        }

        public string Drive
        {
            get { return _drive.TrimEnd('\\'); }
        }

        public long Free
        {
            get
            {
                string pretended = Pretended("free");
                return pretended != null ? long.Parse(pretended) << 20 : new DriveInfo(_drive).AvailableFreeSpace;
            }
        }

        [DllImport("kernel32.dll")]
        static extern bool GetPhysicallyInstalledSystemMemory(out long kilobytes);

        /// <summary>In gigabytes.</summary>
        public double Memory
        {
            get
            {
                long kilobytes;
                string pretended = Pretended("memory");
                return pretended != null ? int.Parse(pretended) : GetPhysicallyInstalledSystemMemory(out kilobytes) ? kilobytes / 1048576.0 : 8;
            }
        }
    }
}
