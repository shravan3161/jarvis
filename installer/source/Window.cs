using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

namespace JarvisSetup
{
    /// <summary>A button of the row at the bottom.</summary>
    sealed class Choice
    {
        public readonly string Text;
        public readonly Action Action;

        public Choice(string text, Action action)
        {
            Text = text;
            Action = action;
        }
    }

    /// <summary>One window whose page changes: what will happen, what is happening, what has happened. The pages are those of FEATURE-7-INSTALL.md, sections 4 and 5.</summary>
    sealed class SetupWindow : Form
    {
        const int WideAt100 = 660, HighAt100 = 520;

        readonly Work _work;
        readonly Wishes _wishes;
        readonly float _k;
        readonly Font _plain, _large, _small;
        readonly System.Windows.Forms.Timer _timer = new System.Windows.Forms.Timer { Interval = 100 };
        readonly EventWaitHandle _wanted;
        readonly List<PushButton> _buttons = new List<PushButton>();
        int _y;
        bool _takeOver = true, _withIcon = true, _start = true, _goesOnAnyway, _isUpdate;
        // while something is being done
        bool _busy, _closes;
        Meter _meter;
        Label _doing, _amount;
        volatile Report _report = new Report();         // written by the thread that works
        bool _asks;                                     // it waits until Jarvis is closed
        readonly AutoResetEvent _closed = new AutoResetEvent(false);

        /// <summary>wanted: set by another setup that was started meanwhile and wants this one to come to the front.</summary>
        public SetupWindow(Work work, Wishes wishes, EventWaitHandle wanted)
        {
            _work = work;
            _wishes = wishes;
            _wanted = wanted;
            using (Graphics screen = Graphics.FromHwnd(IntPtr.Zero))
                _k = Math.Min(wishes.Percent > 0 ? wishes.Percent / 100f : screen.DpiX / 96f, MostThatFits(screen.DpiX / 96f));
            _plain = new Font("Segoe UI", 15 * _k, GraphicsUnit.Pixel);
            _small = new Font("Segoe UI", 13 * _k, GraphicsUnit.Pixel);
            _large = new Font("Segoe UI Semibold", 25 * _k, GraphicsUnit.Pixel);
            AutoScaleMode = AutoScaleMode.None;
            Font = _plain;
            Text = Texts.Window;
            Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location);
            BackColor = Look.Ground;
            ForeColor = Look.Text;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(Px(WideAt100), Px(HighAt100));
            _work.Progress = delegate(Report report) { _report = report; };
            _work.AskToClose = delegate(bool isAgain)
            {
                BeginInvoke((Action)delegate { ShowOpen(isAgain); });
                _closed.WaitOne();
            };
            _timer.Tick += delegate { EveryMoment(); };
            _timer.Start();
        }

        /// <summary>The largest scale at which the whole window is on the screen. On a small screen with large letters, Windows would cut off the bottom of it, and with that the buttons.</summary>
        static float MostThatFits(float scaleOfWindows)
        {
            Size room = Screen.PrimaryScreen.WorkingArea.Size;
            float most = Math.Min((room.Width - 20 * scaleOfWindows) / WideAt100, (room.Height - 48 * scaleOfWindows) / HighAt100);       // less the frame and the title
            return Math.Max(most, 0.75f);
        }

        int Px(double at100)
        {
            return (int)Math.Round(at100 * _k);
        }

        int Edge { get { return Px(36); } }
        int Inner { get { return ClientSize.Width - 2 * Px(36); } }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            if (!SystemInformation.HighContrast)
                Native.DarkTitle(Handle, ColorTranslator.ToWin32(Look.Ground));
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            Activate();
            Begin();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            base.OnFormClosing(e);
            if (!_busy || e.CloseReason == CloseReason.WindowsShutDown)
                return;
            e.Cancel = true;
            if (_asks)
                StopNow();
            else
                AskToStop();
        }

        void EveryMoment()
        {
            if (_wanted.WaitOne(0))
            {
                if (WindowState == FormWindowState.Minimized)
                    WindowState = FormWindowState.Normal;
                Activate();
            }
            Report report = _report;
            if (_meter == null || _closes)
                return;
            _meter.Share = report.Share;
            if (_doing.Text != report.Step)
                _doing.Text = report.Step;
            if (_amount.Text != report.Amount)
                _amount.Text = report.Amount;
        }

        // ---- the first page

        void Begin()
        {
            InBackground(_work.Look, delegate
            {
                _isUpdate = _work.Situation == Situation.Older;
                Problem obstacle = _work.Obstacle();
                if (_wishes.Remove)
                    ShowRemove();
                else if (_work.Situation == Situation.Newer)
                    Page(Texts.NewerTitle, Texts.Newer(_work), new Choice(Texts.Close, Close));
                else if (obstacle != null)
                    ShowProblem(obstacle, Begin);
                else if (_work.Facts.HasSmartAppControl && !_goesOnAnyway)
                    Page(Texts.SmartAppControlTitle, Texts.SmartAppControl, new Choice(Texts.Cancel, Close), new Choice(Texts.GoOnAnyway, delegate { _goesOnAnyway = true; ShowFirst(); }));
                else
                    ShowFirst();
            }, Begin);
        }

        void ShowFirst()
        {
            if (_work.Situation == Situation.Older)
                Page(Texts.UpdateTitle, Texts.UpdateText(_work), new Choice(Texts.Update, () => { if (_work.Missing.Count == 0) SetUp(); else ShowParts(ShowFirst); }), new Choice(Texts.Cancel, Close));
            else if (_work.Situation == Situation.Same)
                Page(Texts.SameTitle(_work), Texts.Same, new Choice(Texts.SetUpAgain, () => ShowParts(ShowFirst)), new Choice(Texts.Cancel, Close));
            else
                ShowWelcome();
        }

        void ShowWelcome()
        {
            Clear(Texts.Welcome(_work));
            Paragraph(Texts.WhatItNeeds(_work));
            Tick icon = Put(new Tick(Texts.IconWish, _k) { Checked = _withIcon });
            icon.CheckedChanged += delegate { _withIcon = icon.Checked; };
            Buttons(new Choice(Texts.Next, delegate { if (_work.Other != null) ShowTakeOver(); else ShowParts(ShowWelcome); }), new Choice(Texts.Cancel, Close));
        }

        void ShowTakeOver()
        {
            Clear(Texts.TakeOverTitle);
            Paragraph(Texts.TakeOver(_work));
            Dot yes = Put(new Dot(Texts.TakeOverYes, _k) { Checked = _takeOver }), no = Put(new Dot(Texts.TakeOverNo, _k) { Checked = !_takeOver });
            _y += Px(12);
            Paragraph(Texts.TakeOverWarning);
            Label start = Paragraph(_work.OtherStartsWithWindows ? Texts.TakeOverStart : "");
            start.Visible = _takeOver;
            yes.CheckedChanged += delegate { _takeOver = start.Visible = yes.Checked; };
            Buttons(new Choice(Texts.Next, () => ShowParts(ShowTakeOver)), new Choice(Texts.Back, ShowWelcome), new Choice(Texts.Cancel, Close));
        }

        // ---- what is loaded

        void ShowParts(Action back)
        {
            Clear(Texts.PartsTitle);
            Paragraph(Texts.Parts(_work));
            string terms = Texts.SpecialTerms(_work.Missing);
            int below = Px(112) + (terms == "" ? 0 : Px(52));
            PartsList list = new PartsList(_work.Missing, _k) { Font = _small, Bounds = new Rectangle(Edge, _y, Inner, ClientSize.Height - _y - below), AccessibleName = Texts.PartsTitle };
            Controls.Add(list);
            list.Prepare();
            _y = list.Bottom + Px(6);
            LinkLabel page = Link(Texts.OpenItsPage, () => list.OpenPage());
            _y = page.Bottom + Px(8);
            if (terms != "")
                Paragraph(terms);
            Buttons(new Choice(Texts.Install, SetUp), new Choice(Texts.Back, back), new Choice(Texts.Cancel, Close));
        }

        // ---- doing it

        void SetUp()
        {
            bool takeOver = _work.Other != null && _takeOver;
            ShowMeter(Texts.Busy(_isUpdate));
            InBackground(() => _work.SetUp(takeOver, _withIcon), delegate
            {
                if (_isUpdate || _work.Situation == Situation.Same)
                    Clear(Texts.UpdatedTitle(_work));
                else
                    Clear(Texts.ReadyTitle);
                Paragraph(_isUpdate || _work.Situation == Situation.Same ? Texts.Updated : Texts.Ready(_work));
                if (takeOver && !_work.TookAllOver)
                    Paragraph(Texts.NotAllTakenOver(_work));
                Tick start = Put(new Tick(Texts.StartNow, _k) { Checked = _start });
                start.CheckedChanged += delegate { _start = start.Checked; };
                _y += Px(10);
                Link(Texts.HowToUse, _work.OpenReadMe);
                Buttons(new Choice(Texts.Finish, delegate
                {
                    if (_start)
                        _work.StartJarvis();
                    Close();
                }));
            }, SetUp);
        }

        void ShowMeter(string title)
        {
            Clear(title);
            _doing = Paragraph(" ");
            _doing.AutoEllipsis = true;
            Meter meter = new Meter { Bounds = new Rectangle(Edge, _y, Inner, Px(8)), AccessibleName = title };
            Controls.Add(meter);
            _y += Px(18);
            _amount = Paragraph(" ");
            _y += Px(14);
            if (!_wishes.Remove)
                Paragraph(Texts.Meanwhile).ForeColor = Look.Muted;
            _meter = meter;
            Buttons(new Choice(Texts.Cancel, AskToStop));
        }

        /// <summary>The work goes on while the person thinks about it.</summary>
        void AskToStop()
        {
            if (_wishes.Remove)
            {
                StopNow();
                return;
            }
            Page(Texts.StopTitle, Texts.StopText, new Choice(Texts.GoOn, () => ShowMeter(Texts.Busy(_isUpdate))), new Choice(Texts.Stop, StopNow));
        }

        void StopNow()
        {
            _closes = true;
            _work.Stop();
            _closed.Set();
            foreach (PushButton button in _buttons)
                button.Enabled = false;
        }

        void ShowOpen(bool isAgain)
        {
            _asks = true;
            if (_closes)
                _closed.Set();
            else
                Page(Texts.OpenTitle, isAgain ? Texts.StillOpen : Texts.Open, new Choice(Texts.GoOn, delegate
                {
                    _asks = false;
                    ShowMeter(_wishes.Remove ? Texts.Removing : Texts.Busy(_isUpdate));
                    _closed.Set();
                }), new Choice(Texts.Cancel, StopNow));
        }

        // ---- removing

        void ShowRemove()
        {
            if (_work.Situation == Situation.Nothing)
            {
                Page(Texts.RemovedTitle, Texts.NothingToRemove, new Choice(Texts.Close, Close));
                return;
            }
            Clear(Texts.RemoveTitle);
            Paragraph(Texts.RemoveText);
            Tick own = Put(new Tick(Texts.RemoveOwn, _k) { Checked = _wishes.WithData, Visible = _work.HasOwn });
            own.CheckedChanged += delegate { _wishes.WithData = own.Checked; };
            Buttons(new Choice(Texts.Remove, delegate
            {
                if (_wishes.WithData && _work.HasOwn)
                    Page(Texts.ReallyTitle, Texts.Really, new Choice(Texts.KeepIt, () => Remove(false)), new Choice(Texts.DeleteIt, () => Remove(true)));
                else
                    Remove(false);
            }), new Choice(Texts.Cancel, Close));
        }

        void Remove(bool withOwn)
        {
            ShowMeter(Texts.Removing);
            InBackground(() => _work.Remove(withOwn), () => Page(Texts.RemovedTitle, Texts.Removed(_work, withOwn), new Choice(Texts.Close, Close)), () => Remove(withOwn));
        }

        // ---- problems

        void ShowProblem(Problem problem, Action again)
        {
            Clear(_wishes.Remove ? Texts.RemoveProblemTitle : _isUpdate ? Texts.UpdateProblemTitle : Texts.ProblemTitle);
            Paragraph(problem.Message);
            if (System.IO.File.Exists(_work.Log.File))
                Paragraph(Texts.Details(_work.Log.File)).ForeColor = Look.Muted;
            if (problem.IsFinal)
                Buttons(new Choice(Texts.Close, Close));
            else if (problem.Message == Texts.NoWebView)
                Buttons(new Choice(Texts.TryAgain, again), new Choice(Texts.OpenThePage, () => PartsList.Open(Texts.WebViewPage)), new Choice(Texts.Cancel, Close));
            else
                Buttons(new Choice(Texts.TryAgain, again), new Choice(Texts.Cancel, Close));
        }

        /// <summary>Does something in a thread of its own, then goes on with one of the two.</summary>
        void InBackground(Action work, Action then, Action again)
        {
            _busy = true;
            Thread thread = new Thread(delegate()
            {
                Exception failure = null;
                try
                {
                    work();
                }
                catch (Exception error)
                {
                    failure = error;
                    if (!(error is Problem || error is Stopped))
                        _work.Log.Write(error.ToString());
                }
                BeginInvoke((Action)delegate
                {
                    _busy = _asks = false;
                    _meter = null;
                    if (_closes && !_work.IsDone)
                        Close();
                    else if (failure == null)
                    {
                        _closes = false;            // it was too late to stop
                        then();
                    }
                    else
                        ShowProblem(failure as Problem ?? new Problem(Texts.Unexpected(failure.Message, _work.OldVersion)), () => LookAgain(again));
                });
            });
            thread.SetApartmentState(ApartmentState.STA);
            thread.IsBackground = true;
            thread.Start();
        }

        /// <summary>Before another try: what is there may have changed.</summary>
        void LookAgain(Action again)
        {
            InBackground(_work.Look, again, () => LookAgain(again));
        }

        // ---- the parts of a page

        void Page(string title, string text, params Choice[] buttons)
        {
            Clear(title);
            Paragraph(text);
            Buttons(buttons);
        }

        void Clear(string title)
        {
            foreach (Control control in Controls.Cast<Control>().ToList())
                control.Dispose();
            _buttons.Clear();
            _meter = null;
            _y = Px(30);
            Label headline = new Label { Text = title, Font = _large, UseMnemonic = false, AutoSize = true, MaximumSize = new Size(Inner, 0), Location = new Point(Edge - Px(4), _y) };
            Controls.Add(headline);
            _y = headline.Bottom + Px(14);
        }

        Label Paragraph(string text)
        {
            Label label = new Label { Text = text, Font = _plain, UseMnemonic = false, AutoSize = true, MaximumSize = new Size(Inner, 0), Location = new Point(Edge - Px(2), _y) };
            Controls.Add(label);
            _y = label.Bottom + Px(14);
            return label;
        }

        T Put<T>(T mark) where T : ButtonBase, IMark
        {
            mark.Font = _plain;
            mark.Location = new Point(Edge - Px(4), _y);
            mark.Size = Mark.Fit(mark, Inner + Px(4), _k);
            Controls.Add(mark);
            _y = mark.Bottom + Px(2);
            return mark;
        }

        LinkLabel Link(string text, Action action)
        {
            LinkLabel link = new LinkLabel
            {
                Text = text, Font = _plain, UseMnemonic = false, AutoSize = true, Location = new Point(Edge - Px(2), _y), LinkColor = Look.Signal, ActiveLinkColor = Look.Focus, VisitedLinkColor = Look.Signal,
                LinkBehavior = LinkBehavior.AlwaysUnderline
            };
            link.LinkClicked += delegate { action(); };
            Controls.Add(link);
            return link;
        }

        /// <summary>The first one is on the right, is lit and answers to Enter. Escape is Cancel, Close or, when there is neither, nothing.</summary>
        void Buttons(params Choice[] choices)
        {
            int right = ClientSize.Width - Px(32), top = ClientSize.Height - Px(64);
            foreach (Choice choice in choices)
            {
                Action action = choice.Action;
                PushButton button = new PushButton(choice.Text, _buttons.Count == 0, _k) { Font = _plain, TabIndex = 100 + _buttons.Count };
                button.Size = new Size(Math.Max(Px(116), TextRenderer.MeasureText(choice.Text, _plain).Width + Px(40)), Px(44));
                button.Location = new Point(right - button.Width, top);
                right -= button.Width + Px(4);
                button.Click += delegate { action(); };
                Controls.Add(button);
                _buttons.Add(button);
            }
            AcceptButton = _buttons[0];
            CancelButton = _buttons.FirstOrDefault(b => b.Text == Texts.Cancel || b.Text == Texts.Close);
            _buttons[0].Select();
        }
    }
}
