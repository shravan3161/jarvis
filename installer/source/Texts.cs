using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace JarvisSetup
{
    /// <summary>Every word that the setup shows, as FEATURE-7-INSTALL.md has it in its sections 4 and 5.</summary>
    static class Texts
    {
        public const string Window = "Jarvis setup";
        public const string Next = "Next", Back = "Back", Cancel = "Cancel", Close = "Close", Install = "Install", Update = "Update", SetUpAgain = "Set up again", Finish = "Finish", Remove = "Remove",
            DeleteIt = "Delete it", KeepIt = "Keep it", TryAgain = "Try again", GoOn = "Go on", GoOnAnyway = "Go on anyway", Stop = "Stop", OpenItsPage = "Open its page", OpenThePage = "Open the page",
            HowToUse = "How to use Jarvis";

        static string Gb(long bytes)
        {
            return Math.Max(0.1, bytes / (double)(1 << 30)).ToString("0.0", CultureInfo.InvariantCulture);
        }

        static long Mb(long bytes)
        {
            return bytes == 0 ? 0 : Math.Max(1, (bytes + (1 << 19)) >> 20);
        }

        // ---- the first time

        public static string Welcome(Work work)
        {
            return "Set up Jarvis " + work.Version;
        }

        public static string WhatItNeeds(Work work)
        {
            return "Jarvis is an assistant for this PC. You talk or type to it, and it answers out loud and on screen.\n\nWhat it needs:\n"
                + "• " + Gb(work.BytesNeeded) + " GB of free space, and " + Mb(work.BytesToLoad) + " MB from the internet now\n"
                + "• a Claude key of your own. Using Claude costs money. When Jarvis starts for the first time, it shows you where to get the key.\n"
                + "• a microphone, if you want to talk to it\n\n"
                + "Jarvis is set up only for you, in " + work.Places.Program + ". You don't need an administrator."
                + (work.Facts.Memory < 7.5 ? "\n\nThis PC has " + Math.Round(work.Facts.Memory) + " GB of memory. Jarvis takes about 700 MB of it, so other programs may become slower." : "")
                + (work.HasOwn ? "\n\nWhat Jarvis knew before is still in this folder. It will find it again." : "");
        }

        public const string IconWish = "Put an icon on the desktop";

        public const string TakeOverTitle = "Take over what Jarvis knows?";

        public static string TakeOver(Work work)
        {
            return "There is already a Jarvis in " + work.Other + ". Its reminders, what it remembers, its settings, your keys and your skills can be copied to the new one. The old folder stays as it is.";
        }

        public const string TakeOverYes = "Yes, copy them", TakeOverNo = "No, start fresh";
        public const string TakeOverWarning = "Afterwards, use only one of the two. They don't know about each other, so every reminder would come twice.";
        public const string TakeOverStart = "The old one starts with Windows. From now on the new one does.";

        public const string PartsTitle = "What is loaded";
        public static readonly string[] Columns = { "Part", "Licence", "MB", "From" };

        public static string Parts(Work work)
        {
            return "This file holds only Jarvis itself. The rest comes straight from its makers: " + work.Missing.Select(p => p.Title).Distinct().Count() + " parts, " + Mb(work.BytesToLoad) + " MB.";
        }

        public static string SpecialTerms(IEnumerable<Piece> pieces)
        {
            bool wake = pieces.Any(p => p.Licence.Contains("BY-NC")), voice = pieces.Any(p => p.Licence.Contains("GPL"));
            string first = "“Hey Jarvis” may not be used to earn money.", second = "The built-in voice is under the GPL, version 3.";
            return wake && voice ? "Two of them have special terms. " + first + " " + second : wake ? "One of them has special terms. " + first : voice ? "One of them has special terms. " + second : "";
        }

        public static string Busy(bool isUpdate)
        {
            return isUpdate ? "Updating Jarvis" : "Setting up Jarvis";
        }

        public static string Loading(Piece piece)
        {
            return "Loading " + piece.Title;
        }

        public static string Unpacking(Piece piece)
        {
            return "Unpacking " + piece.Title;
        }

        public const string Checking = "Checking that everything works", Placing = "Putting it in its place", Removing = "Removing Jarvis", Stopping = "Stopping";

        public static string Amount(long here, long all)
        {
            return Mb(here) + " of " + Mb(all) + " MB";
        }

        public const string Meanwhile = "You can go on working. Jarvis starts only when you want it to.";
        public const string ReadyTitle = "Jarvis is ready";

        public static string Ready(Work work)
        {
            string start = work.HasIcon ? "Start it with the icon on the desktop. " : work.HasMenu ? "Start it from the start menu. " : "Windows didn't let the setup make an icon. Start it with pythonw.exe -m jarvis in " + work.Places.Program + @"\.venv\Scripts. ";
            return start + (work.HasKeys ? "The first start takes about half a minute. Your keys and everything Jarvis knew are there."
                : "The first start takes about half a minute. Then Jarvis asks for your Claude key and shows you where to get it.");
        }

        public static string NotAllTakenOver(Work work)
        {
            return "Not everything could be copied from " + work.Other + ". The old folder is as it was.";
        }

        public const string StartNow = "Start Jarvis now";

        // ---- when there is one already

        public const string UpdateTitle = "Update Jarvis";

        public static string UpdateText(Work work)
        {
            return "This PC has Jarvis " + work.OldVersion + ". This file brings it to " + work.Version + ". What Jarvis knows stays: your reminders, what it remembers, your settings, keys and skills.\n\n"
                + (work.BytesToLoad == 0 ? "Nothing has to be loaded." : Mb(work.BytesToLoad) + " MB are loaded.");
        }

        public static string SameTitle(Work work)
        {
            return "Jarvis " + work.Version + " is already here";
        }

        public const string Same = "You can set it up again, for example when something in it is damaged. What Jarvis knows stays.";
        public const string NewerTitle = "A newer Jarvis is already here";

        public static string Newer(Work work)
        {
            return "This PC has Jarvis " + work.OldVersion + ", and this file holds " + work.Version + ". Nothing was changed.";
        }

        public static string UpdatedTitle(Work work)
        {
            return "Jarvis is now version " + work.Version;
        }

        public const string Updated = "Everything it knew is still there.";

        // ---- removing

        public const string RemoveTitle = "Remove Jarvis?", RemoveText = "Jarvis is removed from this PC, with its icons.";
        public const string RemoveOwn = "Also delete what Jarvis knows: your reminders, what it remembers, your settings, keys and skills";
        public const string ReallyTitle = "Delete for good what Jarvis knows?", Really = "It can't be brought back.";
        public const string RemovedTitle = "Jarvis is removed";

        public static string Removed(Work work, bool withOwn)
        {
            string others = work.HasStrangers ? "\n\nSome files in " + work.Places.Program + " didn't come from the setup, so they are still there." : "";
            return (work.HasOwn ? "What it knows is still in " + work.Places.Program + ". If you set Jarvis up again, it finds it there."
                : withOwn ? "What it knew is deleted too. Your keys still exist at Anthropic and ElevenLabs. If you don't need them any more, delete them there." : "") + others;
        }

        public const string NothingToRemove = "There is no Jarvis here that this setup could remove.";

        // ---- when something is in the way

        public const string ProblemTitle = "Jarvis couldn't be set up", RemoveProblemTitle = "Jarvis couldn't be removed", UpdateProblemTitle = "Jarvis couldn't be updated";

        public static string Unchanged(string oldVersion)
        {
            return oldVersion == "" ? "Nothing was changed." : "Your Jarvis " + oldVersion + " is as it was.";
        }

        public static string OtherWindows(string system)
        {
            return "Jarvis needs Windows 11, or Windows 10 from version 2004 on. This PC has " + system + ". Update Windows" + InTheBrowser;
        }

        const string InTheBrowser = ", or use the Jarvis for the browser: it is on the page where you got this file.";
        public const string OtherProcessor = "This Jarvis is only made for PCs with an Intel or AMD processor, and this one has another kind. Look for another PC" + InTheBrowser;
        public const string NoWebView = "A part of Windows is missing that Jarvis needs for its window: Microsoft Edge WebView2. Get it from Microsoft, then press Try again.";
        public const string WebViewPage = "https://developer.microsoft.com/microsoft-edge/webview2/";
        public const string SmartAppControlTitle = "Smart App Control is on";
        public const string SmartAppControl = "Smart App Control is switched on on this PC. It stops programs that carry no paid signature, and some parts of Jarvis have none. So Jarvis probably won't run here.";

        public static string TooLittleSpace(string drive, long needed, long free)
        {
            return "There isn't enough room on drive " + drive + ". Setting up takes " + Gb(needed) + " GB, and " + Gb(free) + " GB are free. Nothing was changed.";
        }

        public static string NoConnection(Piece piece)
        {
            return "The connection was lost while " + piece.Title + " was loading. What is already here is kept. When the PC is online again, press Try again.";
        }

        public static string ServerTrouble(Piece piece, int code)
        {
            return piece.Host + " doesn't hand out " + piece.Title + " at the moment (it answers " + code + "). What is already here is kept. Press Try again later.";
        }

        public static string Gone(Piece piece, string oldVersion)
        {
            return piece.Title + " is no longer where it was. This setup file is too old for it. Ask for a newer one from whoever gave you this one. " + Unchanged(oldVersion);
        }

        public static string WrongContent(Piece piece, string oldVersion)
        {
            return piece.Title + " isn't what it should be, so it wasn't used. " + Unchanged(oldVersion) + " If it happens again later, ask for a newer setup file from whoever gave you this one.";
        }

        public const string OpenTitle = "Jarvis is open";
        public const string Open = "Jarvis is open. Let it finish what it is doing, close it, then press Go on.";
        public const string StillOpen = "Jarvis is still open. Look for its window or its icon in the taskbar.";

        public static string DoesNotWork(string firstLine, string oldVersion)
        {
            return "Jarvis was put together, but it doesn't work on this PC: " + firstLine.TrimEnd('.') + ". " + Unchanged(oldVersion);
        }

        public const string NoAnswer = "it doesn't start";

        public static string NotWritten(string file, string reason, string oldVersion)
        {
            return file + " couldn't be written: " + reason.Trim().TrimEnd('.') + ". " + Unchanged(oldVersion);
        }

        public static string InUse(string path, string oldVersion)
        {
            return "Another program is using " + path + ". Close it, or restart the PC, then press Try again. " + Unchanged(oldVersion);
        }

        public static string Unexpected(string reason, string oldVersion)
        {
            return "Something happened that the setup doesn't know: " + reason.Trim().TrimEnd('.') + ". " + Unchanged(oldVersion);
        }

        public static string Details(string log)
        {
            return "Details are in " + log + ".";
        }

        public const string StopTitle = "Stop setting up Jarvis?", StopText = "What is loaded is kept for a week, in case you try again.";
        public const string RunsAlready = "The setup is already running.";

        public static string UnknownSwitch(string name)
        {
            return "This file doesn't know " + name + ". It knows --quiet, --no-icon, --take-over, --remove and --with-data.";
        }
    }
}
