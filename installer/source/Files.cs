using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Threading;

namespace JarvisSetup
{
    /// <summary>Windows refuses to write a file. The message is its reason.</summary>
    sealed class WriteProblem : Exception
    {
        public readonly string File;

        public WriteProblem(string file, Exception cause) : base(cause.Message, cause)
        {
            File = file;
        }
    }

    /// <summary>Reading, unpacking and removing files. Paths inside Jarvis' folder are written relative to it.</summary>
    static class Files
    {
        public static bool IsInside(string path, string folder)
        {
            return path.StartsWith(folder.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase);
        }

        public static bool Exists(string path)
        {
            return File.Exists(path) || Directory.Exists(path);
        }

        /// <summary>Does it belong to the person who runs this program? When its owner can't be read, or when it only leads somewhere else, it doesn't count as theirs.</summary>
        public static bool IsOurs(string path)
        {
            try
            {
                if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                    return false;
                FileSystemSecurity rights = Directory.Exists(path) ? (FileSystemSecurity)Directory.GetAccessControl(path, AccessControlSections.Owner) : File.GetAccessControl(path, AccessControlSections.Owner);
                using (WindowsIdentity me = WindowsIdentity.GetCurrent())
                    return me.User.Equals(rights.GetOwner(typeof(SecurityIdentifier)));
            }
            catch (Exception)
            {
                return false;
            }
        }

        /// <summary>Every file in a folder and in the folders inside it. It doesn't follow a folder that only leads somewhere else.</summary>
        public static IEnumerable<string> Below(string folder)
        {
            DirectoryInfo top = new DirectoryInfo(folder);
            if (!top.Exists || (top.Attributes & FileAttributes.ReparsePoint) != 0)
                return new string[0];
            return top.GetFiles().Select(f => f.FullName).Concat(top.GetDirectories().SelectMany(d => Below(d.FullName)));
        }

        /// <summary>True for what Windows says about a disk, false for what a broken connection says.</summary>
        public static bool IsOfDisk(Exception error)
        {
            return error is UnauthorizedAccessException || error is IOException && (error.HResult & 0xFFFF0000) == 0x80070000;
        }

        public static string Sha256(string file)
        {
            using (SHA256 hash = new SHA256Cng())
            using (FileStream stream = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20, FileOptions.SequentialScan))
                return string.Concat(hash.ComputeHash(stream).Select(b => b.ToString("x2")));
        }

        /// <summary>Removes a folder of ours with everything in it. What is only linked into it stays where it really is.</summary>
        public static void RemoveFolder(string folder)
        {
            DirectoryInfo top = new DirectoryInfo(folder);
            if (!top.Exists)
                return;
            if ((top.Attributes & FileAttributes.ReparsePoint) == 0)
            {
                foreach (FileInfo file in top.GetFiles())
                    RemoveFile(file.FullName);
                foreach (DirectoryInfo inner in top.GetDirectories())
                    RemoveFolder(inner.FullName);
            }
            Patiently(delegate { top.Delete(); });
        }

        public static void RemoveFile(string file)
        {
            if (!File.Exists(file))
                return;
            if ((File.GetAttributes(file) & FileAttributes.ReadOnly) != 0)
                File.SetAttributes(file, FileAttributes.Normal);
            Patiently(delegate { File.Delete(file); });
        }

        /// <summary>Virus scanners and Explorer hold a new file for a moment. So a refusal counts only when it lasts.</summary>
        public static void Patiently(Action action)
        {
            for (int left = 40; ; left--)
            {
                try
                {
                    action();
                    return;
                }
                catch (Exception error)
                {
                    if (left == 0 || !(error is IOException || error is UnauthorizedAccessException))
                        throw;
                }
                Thread.Sleep(250);
            }
        }

        /// <summary>Writes a new file and gives back how long it has become.</summary>
        public static long Write(string path, Stream content)
        {
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using (FileStream file = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None, 1 << 16))
                {
                    content.CopyTo(file);
                    return file.Length;
                }
            }
            catch (Exception error)
            {
                if (IsOfDisk(error))
                    throw new WriteProblem(path, error);
                throw;
            }
        }

        /// <summary>Copies the content of a file, so that there is never half of it under its name. Windows' note that a file came from the internet stays behind.</summary>
        public static void CopyWhole(string from, string to)
        {
            RemoveFile(to + ".part");
            using (FileStream source = new FileStream(from, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                Write(to + ".part", source);
            RemoveFile(to);
            Patiently(delegate { File.Move(to + ".part", to); });
        }

        /// <summary>Unpacks a zip file. place says where each of its files belongs below the folder, or null for one that isn't wanted. Gives back what was written.</summary>
        public static List<KeyValuePair<string, long>> Unzip(Stream archive, string folder, Func<string, string> place, Action<long> more, Func<bool> stop)
        {
            List<KeyValuePair<string, long>> written = new List<KeyValuePair<string, long>>();
            using (ZipArchive zip = new ZipArchive(archive, ZipArchiveMode.Read, true))
            {
                foreach (ZipArchiveEntry entry in zip.Entries)
                {
                    if (stop())
                        throw new Stopped();
                    string to = entry.FullName.EndsWith("/") ? null : place(entry.FullName);
                    if (to == null)
                        continue;
                    using (Stream content = entry.Open())
                        written.Add(Unpack(folder, to, content));
                    more(entry.Length);
                }
            }
            return written;
        }

        /// <summary>Unpacks a tar.gz file, which is how one package is published. It knows only ordinary files, which is all there may be.</summary>
        public static List<KeyValuePair<string, long>> Untar(Stream archive, string folder, Func<string, string> place)
        {
            List<KeyValuePair<string, long>> written = new List<KeyValuePair<string, long>>();
            MemoryStream whole = new MemoryStream();
            using (GZipStream unpacked = new GZipStream(archive, CompressionMode.Decompress, true))
                unpacked.CopyTo(whole);
            byte[] tar = whole.ToArray();
            for (int at = 0; at + 512 <= tar.Length && tar[at] != 0; )
            {
                string name = Text(tar, at, 100), before = Text(tar, at + 257, 5) == "ustar" ? Text(tar, at + 345, 155) : "";
                int size = Convert.ToInt32(Text(tar, at + 124, 12).Trim(), 8);
                bool isFile = tar[at + 156] == '0' || tar[at + 156] == 0;
                string to = isFile ? place(before == "" ? name : before + "/" + name) : null;
                if (to != null)
                    written.Add(Unpack(folder, to, new MemoryStream(tar, at + 512, size)));
                at += 512 + (size + 511) / 512 * 512;
            }
            return written;
        }

        static string Text(byte[] bytes, int at, int length)
        {
            int end = Array.IndexOf(bytes, (byte)0, at, length);
            return Encoding.UTF8.GetString(bytes, at, (end < 0 ? at + length : end) - at);
        }

        static KeyValuePair<string, long> Unpack(string folder, string to, Stream content)
        {
            string path = Path.GetFullPath(Path.Combine(folder, to.Replace('/', '\\')));
            if (!IsInside(path, folder))
                throw new InvalidDataException("a file wants to leave its folder: " + to);
            return new KeyValuePair<string, long>(path.Substring(folder.TrimEnd('\\').Length + 1), Write(path, content));
        }
    }
}
