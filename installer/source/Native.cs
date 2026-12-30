using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

namespace JarvisSetup
{
    /// <summary>What .NET has no words for and Windows has to be asked itself.</summary>
    static class Native
    {
        const int InUse = 32, Denied = 5;

        // ---- files

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern bool CreateHardLinkW(string made, string from, IntPtr nothing);

        /// <summary>A second name for the same file, so that an unchanged one needs neither time nor space. Nobody writes into these files; a new content is always a new file.</summary>
        public static void Link(string from, string made)
        {
            if (!CreateHardLinkW(made, from, IntPtr.Zero))
                File.Copy(from, made);
        }

        [DllImport("ktmw32.dll", SetLastError = true)]
        static extern IntPtr CreateTransaction(IntPtr rights, IntPtr unit, int options, int level, int flags, int timeout, IntPtr description);
        [DllImport("ktmw32.dll", SetLastError = true)]
        static extern bool CommitTransaction(IntPtr transaction);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern bool MoveFileTransactedW(string from, string to, IntPtr progress, IntPtr data, int flags, IntPtr transaction);
        [DllImport("kernel32.dll")]
        static extern bool CloseHandle(IntPtr handle);

        /// <summary>Renames files and folders as one step: all of them or none, also when this process is ended or the power fails in the middle.
        /// False when this Windows or this disk can't do that; then nothing has been renamed. An IOException when one of them is in use.</summary>
        public static bool MoveTogether(IEnumerable<KeyValuePair<string, string>> moves, Action beforeTheEnd)
        {
            IntPtr transaction;
            try
            {
                transaction = CreateTransaction(IntPtr.Zero, IntPtr.Zero, 0, 0, 0, 0, IntPtr.Zero);
            }
            catch (DllNotFoundException)
            {
                return false;
            }
            catch (EntryPointNotFoundException)
            {
                return false;
            }
            if (transaction == IntPtr.Zero || transaction == new IntPtr(-1))
                return false;
            try
            {
                foreach (KeyValuePair<string, string> move in moves)
                {
                    if (MoveFileTransactedW(move.Key, move.Value, IntPtr.Zero, IntPtr.Zero, 0, transaction))
                        continue;
                    int error = Marshal.GetLastWin32Error();
                    if (error == InUse || error == Denied)
                        throw new IOException(move.Key, new Win32Exception(error));
                    return false;
                }
                beforeTheEnd();
                return CommitTransaction(transaction);
            }
            finally
            {
                CloseHandle(transaction);           // without a commit, Windows takes everything back
            }
        }

        // ---- signatures

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        sealed class TrustFile
        {
            public int Size = Marshal.SizeOf(typeof(TrustFile));
            [MarshalAs(UnmanagedType.LPWStr)] public string Path;
            public IntPtr Handle, Subject;
        }

        [StructLayout(LayoutKind.Sequential)]
        sealed class TrustData
        {
            public int Size = Marshal.SizeOf(typeof(TrustData));
            public IntPtr Policy, Sip;
            public int Window = 2, Revocation = 0, Choice = 1;          // no window, no question to the internet, a file
            public IntPtr File;
            public int State;
            public IntPtr StateData, Url;
            public int Flags = 0x1000, Context;                         // only certificates that are here already
            public IntPtr Settings;
        }

        [DllImport("wintrust.dll")]
        static extern int WinVerifyTrust(IntPtr window, [MarshalAs(UnmanagedType.LPStruct)] Guid action, TrustData data);

        /// <summary>True when the file carries Microsoft's signature and hasn't been changed since.</summary>
        public static bool IsFromMicrosoft(string path)
        {
            TrustFile file = new TrustFile { Path = path };
            IntPtr place = Marshal.AllocCoTaskMem(file.Size);
            try
            {
                Marshal.StructureToPtr(file, place, false);
                TrustData data = new TrustData { File = place };
                if (WinVerifyTrust(new IntPtr(-1), new Guid("00AAC56B-CD44-11D0-8CC2-00C04FC295EE"), data) != 0)
                    return false;
                return X509Certificate.CreateFromSignedFile(path).Subject.Contains("O=Microsoft Corporation");
            }
            finally
            {
                Marshal.DestroyStructure(place, typeof(TrustFile));
                Marshal.FreeCoTaskMem(place);
            }
        }

        // ---- a registry of its own, for the tests

        [DllImport("advapi32.dll", CharSet = CharSet.Unicode)]
        static extern int RegLoadAppKeyW(string file, out SafeRegistryHandle key, int access, int options, int reserved);

        /// <summary>A registry in a file. Nobody sees it but the processes that open this file, so a trial changes nothing in the user's.</summary>
        public static RegistryKey RegistryIn(string file)
        {
            SafeRegistryHandle key;
            int error = RegLoadAppKeyW(file, out key, 0xF003F, 0, 0);
            if (error != 0)
                throw new Win32Exception(error);
            return RegistryKey.FromHandle(key);
        }

        // ---- shortcuts

        [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
        class ShellLink { }

        [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("000214F9-0000-0000-C000-000000000046")]
        interface IShellLinkW
        {
            void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int length, IntPtr found, int flags);
            void GetIDList(out IntPtr list);
            void SetIDList(IntPtr list);
            void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder text, int length);
            void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string text);
            void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int length);
            void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string path);
            void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder text, int length);
            void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string text);
            void GetHotkey(out short key);
            void SetHotkey(short key);
            void GetShowCmd(out int how);
            void SetShowCmd(int how);
            void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int length, out int number);
            void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string path, int number);
            void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string path, int reserved);
            void Resolve(IntPtr window, int flags);
            void SetPath([MarshalAs(UnmanagedType.LPWStr)] string path);
        }

        [StructLayout(LayoutKind.Sequential, Pack = 4)]
        struct PropertyKey
        {
            public Guid Group;
            public int Number;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct PropertyValue
        {
            public short Kind, A, B, C;
            public IntPtr Text, Rest;
        }

        [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")]
        interface IPropertyStore
        {
            void GetCount(out int count);
            void GetAt(int index, out PropertyKey key);
            void GetValue(ref PropertyKey key, out PropertyValue value);
            void SetValue(ref PropertyKey key, ref PropertyValue value);
            void Commit();
        }

        const short TextKind = 31;

        /// <summary>identity: the name under which the program's window appears in the taskbar, so that Windows knows that both belong together.</summary>
        public static void WriteShortcut(string file, string program, string arguments, string folder, string icon, string identity)
        {
            object link = new ShellLink();
            IntPtr text = Marshal.StringToCoTaskMemUni(identity);
            try
            {
                IShellLinkW shortcut = (IShellLinkW)link;
                shortcut.SetPath(program);
                shortcut.SetArguments(arguments);
                shortcut.SetWorkingDirectory(folder);
                shortcut.SetIconLocation(icon, 0);
                IPropertyStore store = (IPropertyStore)link;
                PropertyKey key = new PropertyKey { Group = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), Number = 5 };
                PropertyValue value = new PropertyValue { Kind = TextKind, Text = text };
                store.SetValue(ref key, ref value);
                store.Commit();
                Directory.CreateDirectory(Path.GetDirectoryName(file));
                ((IPersistFile)link).Save(file, true);
            }
            finally
            {
                Marshal.FreeCoTaskMem(text);
                Marshal.FinalReleaseComObject(link);
            }
        }

        /// <summary>The program and the folder it starts in. Null when the file isn't a shortcut that can be read.</summary>
        public static KeyValuePair<string, string>? ReadShortcut(string file)
        {
            object link = new ShellLink();
            try
            {
                ((IPersistFile)link).Load(file, 0);
                StringBuilder program = new StringBuilder(1024), folder = new StringBuilder(1024);
                ((IShellLinkW)link).GetPath(program, program.Capacity, IntPtr.Zero, 4);        // as it was written, without looking for a moved one
                ((IShellLinkW)link).GetWorkingDirectory(folder, folder.Capacity);
                return new KeyValuePair<string, string>(program.ToString(), folder.ToString());
            }
            catch (Exception)
            {
                return null;
            }
            finally
            {
                Marshal.FinalReleaseComObject(link);
            }
        }

        // ---- processes

        [DllImport("kernel32.dll", SetLastError = true)]
        static extern IntPtr OpenProcess(int rights, bool inherit, int id);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern bool QueryFullProcessImageNameW(IntPtr process, int flags, StringBuilder path, ref int length);

        /// <summary>Does a program run whose file is in this folder?</summary>
        public static bool IsRunningIn(string folder)
        {
            bool found = false;
            foreach (Process process in Process.GetProcesses())
                using (process)
                {
                    IntPtr handle = OpenProcess(0x1000, false, process.Id);
                    if (handle == IntPtr.Zero)
                        continue;
                    StringBuilder path = new StringBuilder(1024);
                    int length = path.Capacity;
                    found |= QueryFullProcessImageNameW(handle, 0, path, ref length) && Files.IsInside(path.ToString(), folder);
                    CloseHandle(handle);
                }
            return found;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct JobLimits
        {
            public long PerProcess, PerJob;
            public int Flags;
            public IntPtr Least, Most;
            public int Processes;
            public IntPtr Affinity;
            public int Priority, Scheduling;
            public long R1, R2, R3, R4, R5, R6;
            public IntPtr ProcessMemory, JobMemory, PeakProcess, PeakJob;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr CreateJobObjectW(IntPtr rights, string name);
        [DllImport("kernel32.dll")]
        static extern bool SetInformationJobObject(IntPtr job, int kind, ref JobLimits limits, int length);
        [DllImport("kernel32.dll")]
        static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);

        static IntPtr _job;

        /// <summary>A process that ends together with this one, however this one ends.</summary>
        public static void KeepWithUs(Process process)
        {
            if (_job == IntPtr.Zero)
            {
                _job = CreateJobObjectW(IntPtr.Zero, null);
                JobLimits limits = new JobLimits { Flags = 0x2000 };
                SetInformationJobObject(_job, 9, ref limits, Marshal.SizeOf(typeof(JobLimits)));
            }
            AssignProcessToJobObject(_job, process.Handle);
        }

        // ---- the window

        [DllImport("user32.dll")]
        static extern bool AllowSetForegroundWindow(int process);

        /// <summary>Lets the setup that runs already bring its window to the front.</summary>
        public static void GiveWay()
        {
            AllowSetForegroundWindow(-1);
        }

        [DllImport("dwmapi.dll")]
        static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int length);
        [DllImport("uxtheme.dll", CharSet = CharSet.Unicode)]
        static extern int SetWindowTheme(IntPtr window, string theme, string parts);

        public static void DarkTitle(IntPtr window, int colour)
        {
            int yes = 1;
            DwmSetWindowAttribute(window, 20, ref yes, 4);
            DwmSetWindowAttribute(window, 35, ref colour, 4);
        }

        public static void DarkScrollbar(IntPtr window)
        {
            SetWindowTheme(window, "DarkMode_Explorer", null);
        }
    }
}
