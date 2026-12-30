using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using Microsoft.Win32;

namespace JarvisSetup
{
    /// <summary>What is in Jarvis' folder, compared with this file.</summary>
    enum Situation { Nothing, Older, Same, Newer }

    /// <summary>What is being done, how much of the whole is done (from 0 to 1), and how much has been loaded, while something is.</summary>
    sealed class Report
    {
        public string Step = "", Amount = "";
        public double Share;
    }

    /// <summary>Sets Jarvis up, updates and removes it. It knows nothing of the window.
    ///
    /// A new version is put together beside the old one, in the folder .new, and tried there. Only then do both change places, in one step. So whatever goes wrong before, the old version
    /// still works; and what belongs to the person (Own) is never in one of the two folders that change places.</summary>
    sealed class Work
    {
        public static readonly string[] Own = { "data", ".env", "skills" };
        static readonly string[] MustWork = { "Voice", "Speech recognition", "Wake word", "Window" };
        const string Identity = "Jarvis.Desktop";           // APP_ID in jarvis/ui/window.py
        const string SetupFile = @"setup\Jarvis setup.exe", ReadMe = "Read me.txt";
        const string Packages = ".venv/Lib/site-packages/";

        public readonly Places Places;
        public readonly Facts Facts;
        public readonly Log Log;
        public readonly string Version;
        public readonly List<Piece> Pieces;
        readonly Wishes _wishes;
        readonly Loader _loader;
        Installed _old;
        int _step;
        volatile bool _stop;
        volatile bool _isDone;

        /// <summary>Comes from other threads.</summary>
        public Action<Report> Progress = delegate { };
        /// <summary>Asks the person to close Jarvis. isAgain: they were asked before, and it is still open. Comes back when they say that it is closed.</summary>
        public Action<bool> AskToClose = delegate { };

        public Work(Wishes wishes)
        {
            _wishes = wishes;
            Places = new Places(wishes.Trial);
            Facts = new Facts(wishes.Pretend, Places.Program);
            Log = new Log(Path.Combine(Places.Temp, "Jarvis-setup.log"), wishes.Quiet);
            Version = Resource("version.txt").Trim();
            Pieces = Piece.ReadList(Resource("pieces.txt"));
            _loader = new Loader(Path.Combine(Places.Work, "loaded"), wishes.Mirror, Log, () => _stop);
            Missing = Pieces;
        }

        public static string Resource(string name)
        {
            using (StreamReader reader = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream(name), Encoding.UTF8))
                return reader.ReadToEnd();
        }

        public Situation Situation { get; private set; }

        /// <summary>The new version has its place, or Jarvis is removed. Nothing after that can be stopped.</summary>
        public bool IsDone
        {
            get { return _isDone; }
        }

        public string OldVersion
        {
            get { return _old == null ? "" : _old.Version; }
        }

        /// <summary>The folder of a Jarvis that came without this setup, if there is one whose memory could be taken over.</summary>
        public string Other { get; private set; }
        public bool OtherStartsWithWindows { get; private set; }
        /// <summary>False when some file of the other Jarvis couldn't be copied.</summary>
        public bool TookAllOver { get; private set; }
        public bool HasIcon { get; private set; }
        public bool HasMenu { get; private set; }
        /// <summary>The pieces that aren't there already.</summary>
        public List<Piece> Missing { get; private set; }

        public long BytesToLoad
        {
            get { return Missing.Sum(p => p.Size - _loader.Has(p)); }
        }

        /// <summary>Twice what is unpacked, so that there is room for what is loaded, and for the old version until the new one has taken its place.</summary>
        public long BytesNeeded
        {
            get { return 2 * Missing.Sum(p => p.Unpacked) + (50 << 20); }
        }

        /// <summary>Is there anything that Jarvis knows?</summary>
        public bool HasOwn
        {
            get { return Own.Any(name => Files.Exists(In(name))); }
        }

        public bool HasKeys
        {
            get { return File.Exists(In(".env")); }
        }

        /// <summary>Files that neither the setup nor Jarvis has put there.</summary>
        public bool HasStrangers
        {
            get { return Directory.Exists(Places.Program) && Directory.GetFileSystemEntries(Places.Program).Any(f => !Own.Contains(Path.GetFileName(f), StringComparer.OrdinalIgnoreCase)); }
        }

        string In(string name)
        {
            return Path.Combine(Places.Program, name);
        }

        void Say(string step, double share, string amount = "")
        {
            Progress(new Report { Step = step, Share = share, Amount = amount });
        }

        public void Stop()
        {
            _stop = true;
        }

        // ---- before anything is done

        /// <summary>Looks at what is there. Changes nothing, unless an earlier setup was ended in the middle of renaming.</summary>
        public void Look()
        {
            _stop = _isDone = false;
            TakeBackHalfway();
            _loader.ForgetOld();
            _old = Installed.Read(Places.Program);
            _loader.OldVersion = OldVersion;
            int order = _old == null ? 0 : System.Version.Parse(_old.Version).CompareTo(System.Version.Parse(Version));
            Situation = _old == null ? Situation.Nothing : order < 0 ? Situation.Older : order == 0 ? Situation.Same : Situation.Newer;
            // Setting the same version up again trusts nothing that is there.
            HashSet<string> units = new HashSet<string>(Pieces.Where(p => Situation != Situation.Older || !_old.IsWhole(Places.Program, p.Sha256)).Select(Unit));
            Missing = Pieces.Where(p => units.Contains(Unit(p))).ToList();
            Other = Situation == Situation.Nothing && !HasOwn ? Places.FindOther(Facts.IsOurs, Log) : null;
            OtherStartsWithWindows = Other != null && Leads(Path.Combine(Places.Startup, Places.Link), Other);
            Log.Write("setup for " + Version + ", found: " + Situation + " " + OldVersion + ", to load: " + Missing.Count + " pieces, " + (BytesToLoad >> 20) + " MB");
        }

        /// <summary>Python and Microsoft's runtime are in one folder, so they are renewed together.</summary>
        static string Unit(Piece piece)
        {
            return piece.Kind == "runtime" ? "python" : piece.Kind == "python" ? "python" : piece.Sha256;
        }

        /// <summary>Why Jarvis can't be set up on this PC, or null. The button Try again only helps with some of it.</summary>
        public Problem Obstacle()
        {
            if (Facts.OldSystem != null)
                return new Problem(Texts.OtherWindows(Facts.OldSystem)) { IsFinal = true };
            if (!Facts.IsX64)
                return new Problem(Texts.OtherProcessor) { IsFinal = true };
            if (!Facts.HasWebView)
                return new Problem(Texts.NoWebView);
            return Facts.Free < BytesNeeded ? new Problem(Texts.TooLittleSpace(Facts.Drive, BytesNeeded, Facts.Free)) : null;
        }

        // ---- setting up

        public void SetUp(bool takeOver, bool withIcon)
        {
            Problem obstacle = Obstacle();
            if (obstacle != null)
                throw obstacle;
            takeOver = takeOver && Other != null;
            _isDone = false;
            try
            {
                long needed = Math.Max(1, Missing.Sum(p => p.Size));
                _loader.Load(Missing, (piece, here) => Say(Texts.Loading(piece), 0.6 * here / needed, Texts.Amount(here, needed)));
                Step("everything is loaded");
                Files.RemoveFolder(In(".new"));
                Files.RemoveFolder(In(".old"));
                Installed made = Build();
                TryOut();
                Settle(made);
                WaitUntilClosed(takeOver ? new[] { Places.Program, Other } : new[] { Places.Program });
                Say(Texts.Placing, 0.96);
                Swap(made.Parts);
                if (takeOver)
                    Afterwards("taking over", TakeOver);
                Finish(withIcon, takeOver);
            }
            catch (Exception error)
            {
                Log.Write("stopped: " + error.GetType().Name + " " + error.Message);
                TidyUp(In(".new"));
                WriteProblem write = error as WriteProblem;
                if (write != null)
                    throw new Problem(Texts.NotWritten(write.File, write.Message, OldVersion));
                if (Files.IsOfDisk(error))
                    throw new Problem(Texts.NotWritten(Places.Program, error.Message, OldVersion));
                throw;
            }
        }

        /// <summary>Every place where the setup could be ended. The tests end it at each of them.</summary>
        void Step(string what)
        {
            Log.Write(what);
            if (++_step == _wishes.StopAt)
                Process.GetCurrentProcess().Kill();
            _stop |= _step == Facts.PressesStopAt;
            if (_stop && !_isDone)
                throw new Stopped();
        }

        /// <summary>Something that comes after the new version has got its place. What goes wrong there is only written down, because Jarvis is set up all the same.</summary>
        void Afterwards(string what, Action action)
        {
            try
            {
                action();
            }
            catch (Exception error)
            {
                Log.Write("not done: " + what + ", " + error);
            }
        }

        Installed Build()
        {
            Installed made = new Installed { Version = Version };
            long all = Pieces.Sum(p => p.Unpacked), done = 0;
            HashSet<string> missing = new HashSet<string>(Missing.Select(p => p.Sha256));
            Action<Piece> put = delegate(Piece piece)
            {
                Action<long> more = n => Say(Texts.Unpacking(piece), 0.6 + 0.25 * Interlocked.Add(ref done, n) / all);
                more(0);
                List<KeyValuePair<string, long>> files = missing.Contains(piece.Sha256) ? Unpack(piece, more) : TakeAlong(piece, more);
                lock (made)
                    made.Pieces[piece.Sha256] = files;
            };
            Together.Do(Pieces.Where(p => Unit(p) == "python"), 1, put);
            Step("Python is unpacked");
            Run(In(@".new\python\python.exe"), "-I -B -m venv --without-pip \"" + In(@".new\.venv") + "\"", 120, null);
            Files.RemoveFolder(In(@".new\.venv\Include"));
            foreach (string script in Directory.GetFiles(In(@".new\.venv\Scripts")).Where(f => !f.EndsWith("\\python.exe") && !f.EndsWith("\\pythonw.exe")))
                File.Delete(script);
            Step("Python has a place for the packages");
            Together.Do(Pieces.Where(p => p.Kind == "package" || p.Kind == "source"), 3, put);
            Step("the packages are unpacked");
            Together.Do(Pieces.Where(p => p.Kind == "model"), 2, put);
            Step("the models are there");
            using (Stream own = Assembly.GetExecutingAssembly().GetManifestResourceStream("jarvis.zip"))
                Files.Unzip(own, In(".new"), name => name, delegate { }, () => _stop);
            Files.CopyWhole(Assembly.GetExecutingAssembly().Location, In(@".new\" + SetupFile));
            Step("Jarvis' own files are there");
            return made;
        }

        List<KeyValuePair<string, long>> Unpack(Piece piece, Action<long> more)
        {
            string fresh = In(".new");
            using (FileStream content = new FileStream(_loader.FileOf(piece), FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 16))
            {
                if (piece.Kind == "model")
                {
                    string place = "models\\" + piece.File.Replace('/', '\\');
                    long size = Files.Write(Path.Combine(fresh, place), content);
                    more(piece.Unpacked);
                    return new List<KeyValuePair<string, long>> { new KeyValuePair<string, long>(place, size) };
                }
                if (piece.Kind == "source")
                    return Files.Untar(content, fresh, name => PlaceOfSource(piece, name));
                Func<string, string> places = piece.Kind == "python" ? PlaceOfPython : piece.Kind == "runtime" ? PlaceOfRuntime : (Func<string, string>)PlaceInPackages;
                List<KeyValuePair<string, long>> files = Files.Unzip(content, fresh, places, more, () => _stop);
                if (piece.Kind == "runtime" && !files.Where(f => f.Key.EndsWith(".dll")).All(f => Native.IsFromMicrosoft(Path.Combine(fresh, f.Key))))
                    throw new Problem(Texts.WrongContent(piece, OldVersion));
                return files;
            }
        }

        static string PlaceOfPython(string name)
        {
            return name.StartsWith("Doc/") || name.StartsWith("Lib/site-packages/") ? null : "python/" + name;
        }

        /// <summary>The DLLs that Python doesn't bring itself belong beside its program, where every other DLL finds them.</summary>
        static string PlaceOfRuntime(string name)
        {
            string[] parts = name.Split('/');
            if (!parts[0].EndsWith(".data"))
                return Packages + name;
            return parts.Length == 3 && parts[1] == "data" && parts[2].EndsWith(".dll") ? "python/" + parts[2] : null;
        }

        /// <summary>As the rules for packages say (PEP 427). The small programs that some bring aren't used by Jarvis.</summary>
        static string PlaceInPackages(string name)
        {
            string[] parts = name.Split(new[] { '/' }, 3);
            if (!parts[0].EndsWith(".data") || parts.Length < 3)
                return Packages + name;
            return parts[1] == "purelib" || parts[1] == "platlib" ? Packages + parts[2] : parts[1] == "data" ? ".venv/" + parts[2] : null;
        }

        static string PlaceOfSource(Piece piece, string name)
        {
            string inside = name.Substring(name.IndexOf('/') + 1);
            if (inside == "PKG-INFO")
                return Packages + piece.Name + "-" + piece.Version + ".dist-info/METADATA";
            return inside.StartsWith(piece.Name + "/") ? Packages + inside : null;
        }

        /// <summary>A piece that hasn't changed: its files get a second name in the new version.</summary>
        List<KeyValuePair<string, long>> TakeAlong(Piece piece, Action<long> more)
        {
            List<KeyValuePair<string, long>> files = _old.Pieces[piece.Sha256];
            foreach (KeyValuePair<string, long> file in files)
            {
                if (_stop)
                    throw new Stopped();
                string to = Path.Combine(In(".new"), file.Key);
                Directory.CreateDirectory(Path.GetDirectoryName(to));
                Native.Link(In(file.Key), to);
            }
            more(piece.Unpacked);
            return files;
        }

        /// <summary>Lets the new Jarvis look at itself before it gets its place: with a folder for its data that is thrown away, without a key, without sound and without a window.</summary>
        void TryOut()
        {
            Say(Texts.Checking, 0.86);
            string place = In(@".new\try");
            Directory.CreateDirectory(place);
            string said = Run(In(@".new\.venv\Scripts\python.exe"), "-X utf8 -m jarvis --check", 400, new Dictionary<string, string>
            {
                { "JARVIS_DATA_DIR", place }, { "JARVIS_DRY_RUN", "1" }, { "JARVIS_HIDDEN", "1" }, { "JARVIS_BASE_URL", "http://127.0.0.1:9" },
                { "JARVIS_AUDIO_IN", Path.Combine(place, "in.wav") }, { "JARVIS_AUDIO_OUT", Path.Combine(place, "out.wav") }
            });
            Dictionary<string, string> lines = new Dictionary<string, string>();
            foreach (string line in said.Split('\n'))
                foreach (string part in MustWork)
                    foreach (string status in new[] { "OK", "PROBLEM", "NOT CHECKED" })
                        if (line.StartsWith(status + " ") && line.Substring(status.Length).TrimStart().StartsWith(part + " "))
                            lines[part] = status == "OK" ? "" : line.Substring(status.Length).Trim().Substring(part.Length).Trim();
            Log.Write(string.Join("; ", MustWork.Select(p => p + ": " + (!lines.ContainsKey(p) ? "no answer" : lines[p] == "" ? "OK" : lines[p]))));
            string bad = MustWork.FirstOrDefault(p => !lines.ContainsKey(p) || lines[p] != "");
            if (bad != null)
                throw new Problem(Texts.DoesNotWork(lines.Count == 0 ? Texts.NoAnswer : bad + ": " + (lines.ContainsKey(bad) ? lines[bad] : Texts.NoAnswer), OldVersion)) { IsFinal = true };
            Files.RemoveFolder(place);
            Step("the new version has been tried");
        }

        /// <summary>Tells the new version where it will be, and writes down what belongs to it.</summary>
        void Settle(Installed made)
        {
            File.WriteAllText(In(@".new\.venv\pyvenv.cfg"), "home = " + In("python") + "\ninclude-system-site-packages = false\nversion = " + Pieces.First(p => p.Kind == "python").Version
                + "\nexecutable = " + In(@"python\python.exe") + "\n", new UTF8Encoding(false));
            made.Parts = Directory.GetFileSystemEntries(In(".new")).Select(Path.GetFileName).ToList();
            if (made.Parts.Intersect(Own, StringComparer.OrdinalIgnoreCase).Any())
                throw new InvalidOperationException("a part of the new version has the name of something that belongs to the person");
            made.Write(In(".new"), Pieces);
            Step("the new version is complete");
        }

        // ---- changing places

        /// <summary>The old parts go into .old and the new ones to their place, all in one step.</summary>
        void Swap(List<string> parts)
        {
            List<KeyValuePair<string, string>> moves = MovesOut(parts.Union(_old == null ? new List<string>() : _old.Parts, StringComparer.OrdinalIgnoreCase));
            moves.AddRange(parts.Select(name => new KeyValuePair<string, string>(In(@".new\" + name), In(name))));
            Step("Jarvis is closed");
            Move(moves);
            _isDone = true;
            Step("the new version is in its place");
        }

        List<KeyValuePair<string, string>> MovesOut(IEnumerable<string> parts)
        {
            Directory.CreateDirectory(In(".old"));
            return parts.Where(name => !Own.Contains(name, StringComparer.OrdinalIgnoreCase) && Files.Exists(In(name))).Select(name => new KeyValuePair<string, string>(In(name), In(@".old\" + name))).ToList();
        }

        void Move(List<KeyValuePair<string, string>> moves)
        {
            for (int left = 40; ; left--)
            {
                try
                {
                    // --stop-at -1 ends the setup in the middle: everything is renamed, but Windows hasn't been told yet that this counts
                    if (_wishes.OneByOne || !Native.MoveTogether(moves, delegate { if (_wishes.StopAt == -1) Process.GetCurrentProcess().Kill(); }))
                        MoveOneByOne(moves);
                    return;
                }
                catch (IOException error)               // somebody has a file open: Explorer, a virus scanner, or a Jarvis that is just starting
                {
                    if (left == 0)
                        throw new Problem(Texts.InUse(error.Message, OldVersion));
                }
                Thread.Sleep(500);
            }
        }

        string Journal
        {
            get { return In(".moving"); }
        }

        /// <summary>For a Windows that can't do it in one step. What is to be renamed is written down first, so that the next start of the setup can take it back.</summary>
        void MoveOneByOne(List<KeyValuePair<string, string>> moves)
        {
            Log.Write("one by one");
            File.WriteAllLines(Journal, moves.Select(m => m.Key + "\t" + m.Value), new UTF8Encoding(false));
            try
            {
                for (int n = 0; n < moves.Count; n++)
                {
                    if (_wishes.StopAt == -1 && n == moves.Count / 2)
                        Process.GetCurrentProcess().Kill();
                    Directory.Move(moves[n].Key, moves[n].Value);
                }
            }
            catch (Exception)
            {
                TakeBackHalfway();
                throw;
            }
            File.Delete(Journal);
        }

        void TakeBackHalfway()
        {
            if (!File.Exists(Journal))
                return;
            foreach (string[] move in File.ReadAllLines(Journal, Encoding.UTF8).Reverse().Select(line => line.Split('\t')).Where(m => m.Length == 2))
                if (Files.Exists(move[1]) && !Files.Exists(move[0]))
                    Files.Patiently(delegate { Directory.Move(move[1], move[0]); });
            File.Delete(Journal);
            Log.Write("an earlier setup was ended while renaming; that has been taken back");
        }

        /// <summary>Nobody ends Jarvis but the person. It could be in the middle of something.</summary>
        void WaitUntilClosed(params string[] folders)
        {
            Stopwatch since = Stopwatch.StartNew();
            for (int asked = 0; folders.Any(f => Native.IsRunningIn(f)); asked++)
            {
                if (asked == 0)
                    Log.Write("Jarvis is open");
                if (!_wishes.Quiet)
                    AskToClose(asked > 0);
                else if (since.Elapsed.TotalMinutes > 10)
                    throw new Problem(Texts.StillOpen);
                if (_stop)
                    throw new Stopped();
                Thread.Sleep(300);
            }
        }

        // ---- afterwards

        void Finish(bool withIcon, bool tookOver)
        {
            Say(Texts.Placing, 0.98);
            string program = In(@".venv\Scripts\pythonw.exe"), desktop = Path.Combine(Places.Desktop, Places.Link), startup = Path.Combine(Places.Startup, Places.Link);
            // An icon that the person has thrown away doesn't come back with an update.
            HasIcon = (Situation == Situation.Nothing ? withIcon : Leads(desktop, Places.Program)) && WriteShortcut(desktop, program, "-m jarvis");
            HasMenu = WriteShortcut(Path.Combine(Places.Menu, Places.Link), program, "-m jarvis");
            if (tookOver && OtherStartsWithWindows)
                WriteShortcut(startup, program, "-m jarvis --minimized");
            Step("the icons are there");
            Afterwards("the entry", WriteEntry);
            Step("the entry is there");
            TidyUp(In(".new"));
            TidyUp(In(".old"));
            TidyUp(Path.Combine(Places.Work, "loaded"));
            Log.Write("finished");
            Say(Texts.Placing, 1);
        }

        /// <summary>The line in Windows' own list of programs, from where Jarvis can be removed.</summary>
        void WriteEntry()
        {
            using (RegistryKey entry = Places.User.CreateSubKey(Places.Entry))
            {
                string setup = "\"" + In(SetupFile) + "\" --remove";
                entry.SetValue("DisplayName", "Jarvis");
                entry.SetValue("DisplayVersion", Version);
                entry.SetValue("DisplayIcon", In(@"jarvis\ui\jarvis.ico"));
                entry.SetValue("InstallLocation", Places.Program);
                entry.SetValue("InstallDate", DateTime.Now.ToString("yyyyMMdd", CultureInfo.InvariantCulture));
                entry.SetValue("UninstallString", setup);
                entry.SetValue("QuietUninstallString", setup + " --quiet");
                entry.SetValue("EstimatedSize", (int)(Pieces.Sum(p => p.Unpacked) >> 10), RegistryValueKind.DWord);
                entry.SetValue("NoModify", 1, RegistryValueKind.DWord);
                entry.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            }
        }

        static bool Leads(string link, string folder)
        {
            KeyValuePair<string, string>? leads = File.Exists(link) ? Native.ReadShortcut(link) : null;
            return leads != null && (Files.IsInside(leads.Value.Key, folder) || Places.IsOrIsInside(leads.Value.Value, folder));
        }

        bool WriteShortcut(string file, string program, string arguments)
        {
            try
            {
                Native.WriteShortcut(file, program, arguments, Places.Program, In(@"jarvis\ui\jarvis.ico"), Identity);
                return true;
            }
            catch (Exception error)             // Windows can be set so that no new program may write to the desktop
            {
                Log.Write("no shortcut: " + error.GetType().Name + " " + error.Message);
                return false;
            }
        }

        /// <summary>Copies what the other Jarvis knows. Its own folder stays as it is. A file that belongs to somebody else stays there, too: skills are programs, and a key is worth money.</summary>
        void TakeOver()
        {
            string from = Other.TrimEnd('\\'), data = Path.Combine(from, "data"), skills = Path.Combine(from, "skills");
            List<string> files = new List<string>();
            if (File.Exists(Path.Combine(from, ".env")))
                files.Add(".env");
            if (Directory.Exists(data))
                files.AddRange(Directory.GetFiles(data, "*.json").Select(f => "data\\" + Path.GetFileName(f)));
            files.AddRange(Files.Below(skills).Select(f => f.Substring(from.Length + 1)).Where(f => !f.Contains("\\__pycache__\\")));
            int copied = 0;
            foreach (string file in files)
                try
                {
                    if (!Facts.IsOurs(Path.Combine(from, file)))
                    {
                        Log.Write("one file wasn't taken over: it belongs to somebody else");
                        continue;
                    }
                    Files.CopyWhole(Path.Combine(from, file), In(file));
                    copied++;
                }
                catch (Exception error)
                {
                    Log.Write("one file wasn't taken over: " + error.GetType().Name);
                }
            TookAllOver = copied == files.Count;
            Step("taken over: " + copied + " of " + files.Count + " files");
        }

        void TidyUp(string folder)
        {
            try
            {
                Files.RemoveFolder(folder);
            }
            catch (Exception error)
            {
                Log.Write("left behind: " + folder + ", " + error.GetType().Name);
            }
        }

        public void StartJarvis()
        {
            Process.Start(new ProcessStartInfo(In(@".venv\Scripts\pythonw.exe"), "-m jarvis") { WorkingDirectory = Places.Program, UseShellExecute = false });
        }

        public void OpenReadMe()
        {
            Process.Start(new ProcessStartInfo(In(ReadMe)) { UseShellExecute = true });
        }

        // ---- removing

        /// <summary>Takes away what the setup has put there, and only if that is wished, too, what Jarvis knows.</summary>
        public void Remove(bool withOwn)
        {
            Say(Texts.Removing, 0.1);
            WaitUntilClosed(Places.Program);
            TidyUp(In(".new"));
            TidyUp(In(".old"));
            Log.Write("removing " + OldVersion + (withOwn ? " with everything" : ", what Jarvis knows stays"));
            if (Directory.Exists(Places.Program))
                Move(MovesOut(_old == null ? new List<string>() : _old.Parts));         // first all at once, so that a file in use shows up before anything is gone
            _isDone = true;
            Say(Texts.Removing, 0.4);
            foreach (string place in new[] { Places.Desktop, Places.Menu, Places.Startup })
                RemoveShortcut(Path.Combine(place, Places.Link), place == Places.Startup);
            Places.User.DeleteSubKeyTree(Places.Entry, false);
            TidyUp(In(".old"));
            Say(Texts.Removing, 0.9);
            if (withOwn)
                foreach (string name in Own)
                {
                    Files.RemoveFile(In(name));
                    Files.RemoveFolder(In(name));
                }
            if (Directory.Exists(Places.Program) && !Directory.EnumerateFileSystemEntries(Places.Program).Any())
                Files.RemoveFolder(Places.Program);
            TidyUp(Path.Combine(Places.Work, "loaded"));
            Log.Write("removed");
            Say(Texts.Removing, 1);
        }

        void RemoveShortcut(string file, bool isStartup)
        {
            if (!Leads(file, Places.Program))
                return;
            try
            {
                Files.RemoveFile(file);
                if (isStartup)
                    using (RegistryKey switches = Places.User.OpenSubKey(Places.Switches, true))
                        if (switches != null)
                            switches.DeleteValue(Places.Link, false);
            }
            catch (UnauthorizedAccessException)
            {
                Log.Write("left behind: " + file);
            }
        }

        // ---- other programs

        /// <summary>Runs a program without a window until it has ended, and gives back what it has said.</summary>
        string Run(string program, string arguments, int seconds, Dictionary<string, string> more)
        {
            ProcessStartInfo info = new ProcessStartInfo(program, arguments)
            {
                WorkingDirectory = In(".new"), UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true, RedirectStandardInput = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
            };
            foreach (string name in info.EnvironmentVariables.Keys.Cast<string>().Where(n => n.StartsWith("python", StringComparison.OrdinalIgnoreCase) || n.StartsWith("jarvis", StringComparison.OrdinalIgnoreCase)).ToList())
                info.EnvironmentVariables.Remove(name);
            info.EnvironmentVariables["PYTHONUTF8"] = "1";
            foreach (KeyValuePair<string, string> setting in more ?? new Dictionary<string, string>())
                info.EnvironmentVariables[setting.Key] = setting.Value;
            StringBuilder said = new StringBuilder(), errors = new StringBuilder();
            using (Process process = new Process { StartInfo = info })
            {
                process.OutputDataReceived += delegate(object from, DataReceivedEventArgs line) { lock (said) said.Append(line.Data + "\n"); };
                process.ErrorDataReceived += delegate(object from, DataReceivedEventArgs line) { lock (errors) errors.Append(line.Data + "\n"); };
                process.Start();
                Native.KeepWithUs(process);
                process.StandardInput.Close();
                process.BeginOutputReadLine();
                process.BeginErrorReadLine();
                for (Stopwatch since = Stopwatch.StartNew(); !process.WaitForExit(200); )
                    if (_stop || since.Elapsed.TotalSeconds > seconds)
                    {
                        process.Kill();
                        if (_stop)
                            throw new Stopped();
                        Log.Write("too slow: " + arguments);
                        break;
                    }
                process.WaitForExit();
                Log.Write(Path.GetFileName(program) + " " + arguments + ": code " + process.ExitCode);
            }
            string complaint = errors.ToString().Trim();
            if (complaint != "")
                Log.Write("it said: " + (complaint.Length > 3000 ? complaint.Substring(complaint.Length - 3000) : complaint));
            return said.ToString();
        }
    }
}
