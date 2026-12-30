using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using Microsoft.Win32;

namespace JarvisSetup
{
    /// <summary>A reason why the setup can't go on, in words for the person in front of it.</summary>
    sealed class Problem : Exception
    {
        public Problem(string text) : base(text) { }

        /// <summary>Trying again wouldn't help.</summary>
        public bool IsFinal;
    }

    /// <summary>The user has pressed Stop.</summary>
    sealed class Stopped : Exception { }

    /// <summary>What the command line asks for. Everything after --trial is for the tests: then nothing happens outside the folder that is named there.</summary>
    sealed class Wishes
    {
        public bool Quiet, Remove, WithData, TakeOver, NoIcon, OneByOne;
        public string Trial, Mirror, Pretend;
        public int StopAt, Percent;

        public static Wishes Read(string[] arguments)
        {
            Wishes wishes = new Wishes();
            for (int n = 0; n < arguments.Length; n++)
            {
                string name = arguments[n], value = n + 1 < arguments.Length ? arguments[n + 1] : "";
                switch (name)
                {
                    case "--quiet": wishes.Quiet = true; continue;
                    case "--no-icon": wishes.NoIcon = true; continue;
                    case "--take-over": wishes.TakeOver = true; continue;
                    case "--remove": wishes.Remove = true; continue;
                    case "--with-data": wishes.WithData = true; continue;
                    case "--one-by-one": wishes.OneByOne = true; continue;
                    case "--trial": wishes.Trial = Path.GetFullPath(value); break;
                    case "--mirror": wishes.Mirror = value; break;
                    case "--pretend": wishes.Pretend = value; break;
                    case "--stop-at": wishes.StopAt = int.Parse(value); break;
                    case "--percent": wishes.Percent = int.Parse(value); break;
                    default: throw new Problem(Texts.UnknownSwitch(name));
                }
                n++;
            }
            bool forTrials = wishes.Mirror != null || wishes.Pretend != null || wishes.StopAt != 0 || wishes.Percent != 0 || wishes.OneByOne;
            if (wishes.Trial == null && forTrials || wishes.Mirror != null && !wishes.Mirror.StartsWith("http://127.0.0.1:"))
                throw new Problem(Texts.UnknownSwitch("--trial"));
            return wishes;
        }
    }

    /// <summary>Where everything belongs: the user's own folders, or those of a trial.</summary>
    sealed class Places
    {
        public const string Entry = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Jarvis";
        public const string Switches = @"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder";
        public const string Link = "Jarvis.lnk";

        public readonly string Program, Desktop, Menu, Startup, Temp, SystemDrive;
        public readonly RegistryKey User;

        public Places(string trial)
        {
            if (trial == null)
            {
                Program = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Jarvis");
                Desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                Menu = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
                Startup = Environment.GetFolderPath(Environment.SpecialFolder.Startup);
                Temp = Path.GetTempPath().TrimEnd('\\');
                SystemDrive = Path.GetPathRoot(Environment.SystemDirectory);
                User = Registry.CurrentUser;
                return;
            }
            Program = Path.Combine(trial, @"AppData\Local\Programs\Jarvis");
            Desktop = Path.Combine(trial, "Desktop");
            Menu = Path.Combine(trial, @"AppData\Roaming\Microsoft\Windows\Start Menu\Programs");
            Startup = Path.Combine(Menu, "Startup");
            Temp = Path.Combine(trial, @"AppData\Local\Temp");
            SystemDrive = Path.Combine(trial, "drive");
            foreach (string folder in new[] { Desktop, Startup, Temp, SystemDrive })
                Directory.CreateDirectory(folder);
            User = Native.RegistryIn(Path.Combine(trial, "registry"));
        }

        /// <summary>The setup's own folder for what it loads.</summary>
        public string Work
        {
            get { return Path.Combine(Temp, "Jarvis-setup"); }
        }

        /// <summary>The folder of a Jarvis that wasn't installed by this setup: where a shortcut on the desktop or in Startup leads, or directly on the drive. Null when there is none.
        /// It counts only when everything that could be taken over belongs to the person who runs the setup. On a PC with several people it could be somebody else's,
        /// and anybody may make a folder on the drive that looks like a Jarvis and brings skills, which are programs.</summary>
        public string FindOther(Func<string, bool> isOurs, Log log)
        {
            List<string> folders = new List<string>();
            foreach (string place in new[] { Desktop, Startup })
                foreach (string link in Look(() => Directory.GetFiles(place, "*.lnk")))
                {
                    KeyValuePair<string, string>? leads = Native.ReadShortcut(link);
                    if (leads != null)
                        folders.AddRange(new[] { leads.Value.Value, Folder(leads.Value.Key) });
                }
            folders.AddRange(Look(() => Directory.GetDirectories(SystemDrive)));
            foreach (string folder in folders.Where(f => f != "" && !IsOrIsInside(f, Program)).Distinct(StringComparer.OrdinalIgnoreCase).Where(IsJarvis))
            {
                List<string> own = JarvisSetup.Work.Own.Select(name => folder.TrimEnd('\\') + "\\" + name).Where(Files.Exists).ToList();
                if (own.Count > 0 && own.All(isOurs))
                    return folder;
                log.Write(own.Count == 0 ? "another Jarvis that knows nothing yet" : "another Jarvis, which belongs to somebody else or was put there by an administrator");
            }
            return null;
        }

        static string Folder(string file)
        {
            int end = file.LastIndexOf('\\');
            return end < 0 ? "" : file.Substring(0, end);
        }

        public static bool IsOrIsInside(string path, string folder)
        {
            return Files.IsInside(path.TrimEnd('\\') + "\\", folder);
        }

        static bool IsJarvis(string folder)
        {
            return File.Exists(folder.TrimEnd('\\') + @"\jarvis\__main__.py") && File.Exists(folder.TrimEnd('\\') + @"\jarvis\paths.py");
        }

        static string[] Look(Func<string[]> list)
        {
            try
            {
                return list();
            }
            catch (IOException)
            {
                return new string[0];
            }
            catch (UnauthorizedAccessException)
            {
                return new string[0];
            }
        }
    }

    /// <summary>What the setup has done, with the time. For a report when something went wrong; it never holds a key or anything else that Jarvis knows.</summary>
    sealed class Log
    {
        public readonly string File;
        readonly bool _aloud;

        public Log(string file, bool aloud)
        {
            File = file;
            _aloud = aloud;
        }

        public void Write(string line)
        {
            lock (this)
            {
                try
                {
                    System.IO.File.AppendAllText(File, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.f ", CultureInfo.InvariantCulture) + line + "\r\n");
                }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
                if (_aloud)
                    Console.Out.WriteLine(line);
            }
        }
    }

    /// <summary>What an earlier setup has put into the folder: the version, and which files came out of which piece.</summary>
    sealed class Installed
    {
        const string File = @"setup\installed.txt";
        public string Version = "";
        /// <summary>The names directly in Jarvis' folder that belong to the setup. Everything else there is the user's.</summary>
        public List<string> Parts = new List<string>();
        public readonly Dictionary<string, List<KeyValuePair<string, long>>> Pieces = new Dictionary<string, List<KeyValuePair<string, long>>>();

        /// <summary>Null when no setup has put anything here.</summary>
        public static Installed Read(string program)
        {
            string file = Path.Combine(program, File);
            if (!System.IO.File.Exists(file))
                return null;
            Installed found = new Installed();
            List<KeyValuePair<string, long>> files = null;
            foreach (string line in System.IO.File.ReadAllLines(file, Encoding.UTF8))
            {
                string[] parts = line.Split('\t');
                long size;
                if (parts[0] == "version" && parts.Length == 2)
                    found.Version = parts[1];
                else if (parts[0] == "part" && parts.Length == 2)
                    found.Parts.Add(parts[1]);
                else if (parts[0] == "piece" && parts.Length >= 2)
                    found.Pieces[parts[1]] = files = new List<KeyValuePair<string, long>>();
                else if (files != null && parts.Length == 2 && long.TryParse(parts[0], out size))
                    files.Add(new KeyValuePair<string, long>(parts[1], size));
            }
            System.Version version;
            return System.Version.TryParse(found.Version, out version) ? found : null;
        }

        /// <summary>Are all files of this piece still there, with the size they had?</summary>
        public bool IsWhole(string program, string sha256)
        {
            List<KeyValuePair<string, long>> files;
            return Pieces.TryGetValue(sha256, out files) && files.Count > 0 && files.All(delegate(KeyValuePair<string, long> f)
            {
                FileInfo info = new FileInfo(Path.Combine(program, f.Key));
                return info.Exists && info.Length == f.Value;
            });
        }

        public void Write(string program, IEnumerable<Piece> pieces)
        {
            StringBuilder text = new StringBuilder("version\t" + Version + "\n");
            foreach (string part in Parts)
                text.Append("part\t" + part + "\n");
            foreach (Piece piece in pieces)
            {
                text.Append("piece\t" + piece.Sha256 + "\t" + piece.Title + "\n");
                foreach (KeyValuePair<string, long> file in Pieces[piece.Sha256])
                    text.Append(file.Value + "\t" + file.Key + "\n");
            }
            string place = Path.Combine(program, File);
            Directory.CreateDirectory(Path.GetDirectoryName(place));
            System.IO.File.WriteAllText(place, text.ToString(), new UTF8Encoding(false));
        }
    }
}
