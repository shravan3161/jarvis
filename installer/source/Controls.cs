using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.Linq;
using System.Windows.Forms;

namespace JarvisSetup
{
    /// <summary>The colours of Jarvis' own window (jarvis/ui/page.css), or those of Windows when the person has chosen high contrast.</summary>
    static class Look
    {
        static readonly bool Plain = SystemInformation.HighContrast;
        public static readonly Color Ground = Plain ? SystemColors.Window : Color.FromArgb(0x01, 0x07, 0x0C), Field = Plain ? SystemColors.Window : Color.FromArgb(0x04, 0x15, 0x1C),
            Text = Plain ? SystemColors.WindowText : Color.FromArgb(0xD2, 0xFB, 0xFA), Muted = Plain ? SystemColors.WindowText : Color.FromArgb(0x7F, 0xC3, 0xC7),
            Signal = Plain ? SystemColors.Highlight : Color.FromArgb(0x17, 0xEF, 0xEE), OnSignal = Plain ? SystemColors.HighlightText : Color.FromArgb(0x00, 0x27, 0x2B),
            Edge = Plain ? SystemColors.WindowText : Color.FromArgb(0x12, 0xA5, 0xA9), Focus = Plain ? SystemColors.WindowText : Color.FromArgb(0xF4, 0xFF, 0xFF),
            Raised = Plain ? SystemColors.Window : Color.FromArgb(0x06, 0x22, 0x2A), Unlit = Plain ? SystemColors.ControlDark : Color.FromArgb(0x07, 0x3E, 0x45);

        public static GraphicsPath Round(RectangleF area, float radius)
        {
            GraphicsPath path = new GraphicsPath();
            float d = 2 * radius;
            path.AddArc(area.Left, area.Top, d, d, 180, 90);
            path.AddArc(area.Right - d, area.Top, d, d, 270, 90);
            path.AddArc(area.Right - d, area.Bottom - d, d, d, 0, 90);
            path.AddArc(area.Left, area.Bottom - d, d, d, 90, 90);
            path.CloseFigure();
            return path;
        }

        public static void Outline(Graphics g, RectangleF area, float radius, Color colour, float width)
        {
            using (GraphicsPath shape = Round(area, radius))
            using (Pen pen = new Pen(colour, width))
                g.DrawPath(pen, shape);
        }
    }

    sealed class PushButton : Button
    {
        readonly float _k;
        readonly bool _isMain;
        bool _over;

        public PushButton(string text, bool isMain, float k)
        {
            Text = text;
            UseMnemonic = false;
            _isMain = isMain;
            _k = k;
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
        }

        protected override void OnMouseEnter(EventArgs e) { _over = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { _over = false; Invalidate(); base.OnMouseLeave(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(Look.Ground);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            float gap = 4 * _k;
            RectangleF area = new RectangleF(gap, gap, Width - 2 * gap - 1, Height - 2 * gap - 1);
            Color fill = !_isMain ? (_over ? Look.Raised : Look.Ground) : !Enabled ? Look.Unlit : _over ? ControlPaint.Light(Look.Signal, 0.4f) : Look.Signal;
            using (GraphicsPath shape = Look.Round(area, 4 * _k))
            using (Brush brush = new SolidBrush(fill))
                g.FillPath(brush, shape);
            Look.Outline(g, area, 4 * _k, _isMain && Enabled ? Look.Signal : Look.Edge, Math.Max(1, _k));
            if (Focused)
                Look.Outline(g, new RectangleF(_k, _k, Width - 2 * _k - 1, Height - 2 * _k - 1), 6 * _k, Look.Focus, 1.6f * _k);
            TextRenderer.DrawText(g, Text, Font, ClientRectangle, !Enabled ? Look.Muted : _isMain ? Look.OnSignal : Look.Text,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine | TextFormatFlags.NoPrefix);
        }
    }

    /// <summary>A box or a dot that can be marked, with a text beside it that may have several lines.</summary>
    interface IMark { }

    static class Mark
    {
        const TextFormatFlags Lines = TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix;

        static int Indent(float k)
        {
            return (int)(30 * k);
        }

        public static Size Fit(Control mark, int width, float k)
        {
            Size text = TextRenderer.MeasureText(mark.Text, mark.Font, new Size(width - Indent(k), 0), Lines);
            return new Size(Math.Min(width, text.Width + Indent(k) + (int)(6 * k)), text.Height + (int)(10 * k));
        }

        public static void Paint(Graphics g, Control mark, bool isMarked, bool isRound, float k)
        {
            g.Clear(Look.Ground);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            RectangleF box = new RectangleF(4 * k, 6 * k, 17 * k, 17 * k);
            float radius = isRound ? 8.5f * k : 3 * k;
            using (GraphicsPath shape = Look.Round(box, radius))
            using (Brush fill = new SolidBrush(isMarked ? Look.Signal : Look.Field))
                g.FillPath(fill, shape);
            Look.Outline(g, box, radius, isMarked ? Look.Signal : Look.Edge, 1.3f * k);
            if (isMarked && isRound)
                using (Brush dot = new SolidBrush(Look.OnSignal))
                    g.FillEllipse(dot, box.X + 5 * k, box.Y + 5 * k, 7 * k, 7 * k);
            else if (isMarked)
                using (Pen pen = new Pen(Look.OnSignal, 2.2f * k))
                    g.DrawLines(pen, new[] { new PointF(box.X + 4 * k, box.Y + 9 * k), new PointF(box.X + 7.5f * k, box.Y + 12.5f * k), new PointF(box.X + 13.5f * k, box.Y + 5 * k) });
            if (mark.Focused)
                Look.Outline(g, new RectangleF(k, 3 * k, 23 * k, 23 * k), isRound ? 11.5f * k : 5 * k, Look.Focus, 1.6f * k);
            TextRenderer.DrawText(g, mark.Text, mark.Font, new Rectangle(Indent(k), (int)(4 * k), mark.Width - Indent(k), mark.Height), Look.Text, Lines);
        }
    }

    sealed class Tick : CheckBox, IMark
    {
        readonly float _k;

        public Tick(string text, float k)
        {
            Text = text;
            _k = k;
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Mark.Paint(e.Graphics, this, Checked, false, _k);
        }
    }

    sealed class Dot : RadioButton, IMark
    {
        readonly float _k;

        public Dot(string text, float k)
        {
            Text = text;
            _k = k;
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Mark.Paint(e.Graphics, this, Checked, true, _k);
        }
    }

    /// <summary>How much is done.</summary>
    sealed class Meter : Control
    {
        double _share;

        public Meter()
        {
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
            SetStyle(ControlStyles.Selectable, false);
            AccessibleRole = AccessibleRole.ProgressBar;
        }

        public double Share
        {
            set
            {
                if (Math.Abs(value - _share) < 0.0005)
                    return;
                _share = value;
                AccessibleDescription = (int)(100 * value) + " %";
                Invalidate();
            }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.Clear(Look.Unlit);
            using (Brush fill = new SolidBrush(Look.Signal))
                e.Graphics.FillRectangle(fill, 0, 0, (float)(Width * Math.Min(1, _share)), Height);
        }
    }

    /// <summary>The parts that will be loaded, each with its licence, its size and where it comes from.</summary>
    sealed class PartsList : ListView
    {
        readonly float _k;

        public PartsList(IEnumerable<Piece> pieces, float k)
        {
            _k = k;
            View = View.Details;
            FullRowSelect = true;
            MultiSelect = false;
            HideSelection = false;
            HeaderStyle = ColumnHeaderStyle.Nonclickable;
            BackColor = Look.Field;
            ForeColor = Look.Text;
            BorderStyle = BorderStyle.FixedSingle;
            OwnerDraw = true;
            DoubleBuffered = true;
            foreach (string name in Texts.Columns)
                Columns.Add(name);
            Columns[2].TextAlign = HorizontalAlignment.Right;
            foreach (IGrouping<string, Piece> part in pieces.GroupBy(p => p.Title))
            {
                Piece first = part.First();
                double size = part.Sum(p => p.Size) / 1048576.0;
                Items.Add(new ListViewItem(new[] { part.Key, first.Licence, size.ToString(size < 10 ? "0.0" : "0", CultureInfo.InvariantCulture), first.Host }) { Tag = first.Page });
            }
            if (Items.Count > 0)
                Items[0].Selected = Items[0].Focused = true;
        }

        /// <summary>Once it is in the window: the columns fill the width that the scrollbar leaves.</summary>
        public void Prepare()
        {
            Native.DarkScrollbar(Handle);
            int width = ClientSize.Width;
            int[] shares = { 36, 32, 9, 23 };
            for (int n = 0; n < shares.Length; n++)
                Columns[n].Width = n < 3 ? width * shares[n] / 100 : width - Columns[0].Width - Columns[1].Width - Columns[2].Width;
        }

        public void OpenPage()
        {
            if (SelectedItems.Count > 0)
                Open((string)SelectedItems[0].Tag);
        }

        public static void Open(string page)
        {
            Process.Start(new ProcessStartInfo(page) { UseShellExecute = true });
        }

        protected override void OnDrawColumnHeader(DrawListViewColumnHeaderEventArgs e)
        {
            using (Brush fill = new SolidBrush(Look.Raised))
                e.Graphics.FillRectangle(fill, e.Bounds);
            Write(e.Graphics, e.Header.Text, e.Bounds, e.ColumnIndex, Look.Muted);
        }

        protected override void OnDrawItem(DrawListViewItemEventArgs e) { }

        protected override void OnDrawSubItem(DrawListViewSubItemEventArgs e)
        {
            bool marked = e.Item.Selected;
            Color fill = !marked ? Look.Field : SystemInformation.HighContrast ? SystemColors.Highlight : Look.Unlit;
            using (Brush brush = new SolidBrush(fill))
                e.Graphics.FillRectangle(brush, e.Bounds);
            if (marked && Focused && e.ColumnIndex == 0)
                using (Brush bar = new SolidBrush(Look.Focus))
                    e.Graphics.FillRectangle(bar, e.Bounds.X, e.Bounds.Y, 2 * _k, e.Bounds.Height);
            Write(e.Graphics, e.SubItem.Text, e.Bounds, e.ColumnIndex, marked && SystemInformation.HighContrast ? SystemColors.HighlightText : e.ColumnIndex == 0 ? Look.Text : Look.Muted);
        }

        void Write(Graphics g, string text, Rectangle area, int column, Color colour)
        {
            area.Inflate((int)(-6 * _k), 0);
            TextRenderer.DrawText(g, text, Font, area, colour, (column == 2 ? TextFormatFlags.Right : TextFormatFlags.Left) | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix);
        }
    }
}
