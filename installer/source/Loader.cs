using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Runtime.ExceptionServices;
using System.Threading;

namespace JarvisSetup
{
    /// <summary>One thing that this PC loads from its maker.</summary>
    sealed class Piece
    {
        public string Kind, Name, Version, Licence, Page, File, Url, Sha256;
        public long Size, Unpacked;

        public string Title
        {
            get { return Version == "" ? Name : Name + " " + Version; }
        }

        public string Host
        {
            get { return new Uri(Url).Host; }
        }

        /// <summary>One line for each, its parts divided by tabs, as build.py writes them.</summary>
        public static List<Piece> ReadList(string text)
        {
            return text.Split('\n').Where(line => line != "").Select(delegate(string line)
            {
                string[] p = line.Split('\t');
                return new Piece { Kind = p[0], Name = p[1], Version = p[2], Licence = p[3], Page = p[4], File = p[5], Url = p[6], Size = long.Parse(p[7]), Sha256 = p[8], Unpacked = long.Parse(p[9]) };
            }).ToList();
        }
    }

    /// <summary>Loads pieces into a folder. What is whole there already isn't loaded again, and what broke off in the middle goes on from there.</summary>
    sealed class Loader
    {
        const int Tries = 4, AtOnce = 4, Patience = 30000;
        readonly string _folder, _mirror;
        readonly Log _log;
        readonly Func<bool> _stop;
        readonly Dictionary<string, long> _here = new Dictionary<string, long>();

        public Loader(string folder, string mirror, Log log, Func<bool> stop)
        {
            _folder = folder;
            _mirror = mirror;
            _log = log;
            _stop = stop;
        }

        /// <summary>What stands in the texts about a problem: the version that is there and keeps working, or "".</summary>
        public string OldVersion = "";

        public string FileOf(Piece piece)
        {
            return Path.Combine(_folder, piece.Sha256.Substring(0, 24));
        }

        /// <summary>How much of this piece needn't be loaded any more.</summary>
        public long Has(Piece piece)
        {
            return Math.Min(piece.Size, Math.Max(Length(FileOf(piece)), Length(FileOf(piece) + ".part")));
        }

        /// <summary>What was loaded for an earlier try is kept for a week.</summary>
        public void ForgetOld()
        {
            DirectoryInfo folder = new DirectoryInfo(_folder);
            if (folder.Exists && folder.GetFiles().All(f => f.LastWriteTimeUtc < DateTime.UtcNow.AddDays(-7)))
                Files.RemoveFolder(_folder);
        }

        /// <summary>progress gets the piece that something has arrived of, and the number of bytes that are here, of all these pieces together.</summary>
        public void Load(IEnumerable<Piece> pieces, Action<Piece, long> progress)
        {
            Directory.CreateDirectory(_folder);
            ServicePointManager.DefaultConnectionLimit = 2 * AtOnce;
            _here.Clear();
            Together.Do(pieces.OrderByDescending(p => p.Size), AtOnce, piece => LoadOne(piece, delegate(long here)
            {
                long all;
                lock (_here)
                {
                    _here[piece.Sha256] = here;
                    all = _here.Values.Sum();
                }
                progress(piece, all);
            }));
        }

        void LoadOne(Piece piece, Action<long> here)
        {
            string file = FileOf(piece), part = file + ".part";
            if (File.Exists(file))
            {
                if (IsRight(piece, file))
                {
                    here(piece.Size);
                    return;
                }
                Files.RemoveFile(file);
            }
            int wrong = 0;
            for (int number = 1; ; number++)
            {
                if (_stop())
                    throw new Stopped();
                string trouble;
                try
                {
                    Receive(piece, part, here);
                    if (IsRight(piece, part))
                    {
                        File.Move(part, file);
                        return;
                    }
                    _log.Write("wrong content: " + piece.Title + ", " + Length(part) + " bytes");
                    Files.RemoveFile(part);
                    here(0);
                    if (++wrong == 2)
                        throw new Problem(Texts.WrongContent(piece, OldVersion));
                    continue;
                }
                catch (WebException error)
                {
                    HttpWebResponse answer = error.Response as HttpWebResponse;
                    int code = answer == null ? 0 : (int)answer.StatusCode;
                    _log.Write("not loaded: " + piece.Title + ", " + error.Status + " " + code);
                    if (code == 401 || code == 404 || code == 410)
                        throw new Problem(Texts.Gone(piece, OldVersion)) { IsFinal = true };
                    trouble = answer == null ? Texts.NoConnection(piece) : Texts.ServerTrouble(piece, code);
                }
                catch (IOException error)
                {
                    if (Files.IsOfDisk(error))
                        throw;
                    _log.Write("broken off: " + piece.Title + " at " + Length(part) + " bytes");
                    trouble = Texts.NoConnection(piece);
                }
                if (number == Tries)
                    throw new Problem(trouble);
                for (int tenths = number * number * 10; tenths > 0 && !_stop(); tenths--)
                    Thread.Sleep(100);
            }
        }

        static bool IsRight(Piece piece, string file)
        {
            return Length(file) == piece.Size && Files.Sha256(file) == piece.Sha256;
        }

        void Receive(Piece piece, string part, Action<long> here)
        {
            long from = Length(part);
            if (from >= piece.Size)
                from = 0;
            here(from);
            HttpWebRequest request = (HttpWebRequest)WebRequest.Create(_mirror == null ? piece.Url : _mirror + piece.Url.Substring(piece.Url.IndexOf("//") + 2));
            request.UserAgent = "setup/1.0";
            request.Timeout = request.ReadWriteTimeout = Patience;
            if (from > 0)
                request.AddRange(from);
            using (HttpWebResponse answer = (HttpWebResponse)request.GetResponse())
            using (Stream content = answer.GetResponseStream())
            using (FileStream target = new FileStream(part, answer.StatusCode == HttpStatusCode.PartialContent ? FileMode.Append : FileMode.Create, FileAccess.Write))
            {
                byte[] buffer = new byte[1 << 16];
                for (int n; (n = content.Read(buffer, 0, buffer.Length)) > 0 && target.Position <= piece.Size; )       // more than that isn't what was asked for
                {
                    if (_stop())
                        throw new Stopped();
                    target.Write(buffer, 0, n);
                    here(target.Position);
                }
            }
            if (Length(part) < piece.Size)
                throw new IOException("the connection ended too early");
        }

        static long Length(string file)
        {
            FileInfo info = new FileInfo(file);
            return info.Exists ? info.Length : 0;
        }
    }

    /// <summary>Does the same with many things, a few at a time. The first one that fails ends the others, and its reason is the one that counts.</summary>
    static class Together
    {
        public static void Do<T>(IEnumerable<T> things, int atOnce, Action<T> action)
        {
            Queue<T> waiting = new Queue<T>(things);
            Exception first = null;
            List<Thread> threads = new List<Thread>();
            for (int n = 0; n < atOnce; n++)
            {
                Thread thread = new Thread(delegate()
                {
                    while (true)
                    {
                        T thing;
                        lock (waiting)
                        {
                            if (first != null || waiting.Count == 0)
                                return;
                            thing = waiting.Dequeue();
                        }
                        try
                        {
                            action(thing);
                        }
                        catch (Exception error)
                        {
                            lock (waiting)
                                if (first == null || first is Stopped)
                                    first = error;
                        }
                    }
                });
                thread.IsBackground = true;
                thread.Start();
                threads.Add(thread);
            }
            foreach (Thread thread in threads)
                thread.Join();
            if (first != null)
                ExceptionDispatchInfo.Capture(first).Throw();
        }
    }
}
