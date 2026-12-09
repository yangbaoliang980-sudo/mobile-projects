using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;
using QRCoder;

namespace PhoneText
{
    internal sealed class MainWindow : Form
    {
        private static readonly Color Canvas = Color.FromArgb(243, 246, 244);
        private static readonly Color Ink = Color.FromArgb(22, 43, 35);
        private static readonly Color Muted = Color.FromArgb(84, 102, 94);
        private static readonly Color Green = Color.FromArgb(23, 100, 73);
        private static readonly Color PaleGreen = Color.FromArgb(234, 241, 237);
        private static readonly Color Edge = Color.FromArgb(220, 230, 223);
        private static readonly Color ErrorColor = Color.FromArgb(163, 43, 37);

        private readonly PictureBox qr = new PictureBox();
        private readonly TextBox address = new TextBox();
        private readonly ComboBox networks = new ComboBox();
        private readonly Label networkStatus = LabelOf("", 9, Muted);
        private readonly Label messageStatus = LabelOf("等待手机发送", 9, Muted);
        private readonly RichTextBox display = new RichTextBox();
        private readonly Button copyAddress = ButtonOf("复制地址", false);
        private readonly Button copyText = ButtonOf("复制文字", true);
        private readonly Button clearText = ButtonOf("清空", false);
        private readonly Timer networkRefreshTimer = new Timer { Interval = 2500 };
        private readonly TextBox draft = new TextBox();
        private readonly Button sendPhone = ButtonOf("发送到手机", true);
        private readonly Label sendStatus = LabelOf("在手机上打开 App 接收", 9, Muted);
        private readonly Timer sendRefreshTimer = new Timer { Interval = 400 };
        private PhoneOutbox outbox = new PhoneOutbox();
        private string submittedId;
        private string submittedDraft;
        private bool draftHasText;
        private bool draftTooLarge;
        private Receiver receiver;
        private IPAddress boundAddress;
        private NetworkChoice preferredNetwork;
        private string latest;
        private string pairingKey;
        private bool keySaved;
        private DateTime receivedAt;
        private bool selectingNetwork;

        internal MainWindow()
        {
            Text = "手机传文字";
            Name = "PhoneTextReceiver";
            Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            Font = new Font("Microsoft YaHei UI", 10F);
            BackColor = Canvas;
            ForeColor = Ink;
            AutoScaleDimensions = new SizeF(96F, 96F);
            AutoScaleMode = AutoScaleMode.Dpi;
            ClientSize = new Size(860, 620);
            MinimumSize = new Size(695, 533);
            StartPosition = FormStartPosition.CenterScreen;

            var root = Grid(1, 2);
            root.Padding = new Padding(26, 20, 26, 24);
            root.RowStyles.Add(new RowStyle(SizeType.Absolute, 78));
            root.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Controls.Add(root);
            root.Controls.Add(CreateHeader(), 0, 0);

            var cards = Grid(2, 1);
            cards.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 312));
            cards.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            root.Controls.Add(cards, 0, 1);

            var connectCard = Card(CreateConnectPanel());
            connectCard.Margin = new Padding(0, 0, 14, 0);
            cards.Controls.Add(connectCard, 0, 0);
            var transfers = Grid(1, 2);
            transfers.RowStyles.Add(new RowStyle(SizeType.Percent, 53));
            transfers.RowStyles.Add(new RowStyle(SizeType.Percent, 47));
            var sendCard = Card(CreateSendPanel());
            sendCard.Margin = new Padding(0, 0, 0, 12);
            transfers.Controls.Add(sendCard, 0, 0);
            transfers.Controls.Add(Card(CreateReceivePanel()), 0, 1);
            cards.Controls.Add(transfers, 1, 0);

            copyAddress.Click += delegate { CopyToClipboard(address.Text, networkStatus, "已复制手机访问地址"); };
            copyText.Click += delegate { CopyToClipboard(latest, messageStatus, "已复制 · " + receivedAt.ToString("HH:mm:ss")); };
            clearText.Click += delegate { ResetText("已清空，等待手机发送"); };
            networks.SelectedIndexChanged += delegate
            {
                if (selectingNetwork)
                    return;
                preferredNetwork = (NetworkChoice)networks.SelectedItem;
                ApplyNetwork();
            };
            networkRefreshTimer.Tick += delegate { RefreshNetworks(); };
            sendRefreshTimer.Tick += delegate { RefreshSendStatus(); };
            draft.TextChanged += delegate
            {
                string text = draft.Text;
                draftHasText = !string.IsNullOrWhiteSpace(text);
                draftTooLarge = Encoding.UTF8.GetByteCount(text) > Receiver.MaxTextBytes;
                RefreshSendStatus();
            };
            sendPhone.Click += delegate { SendDraft(); };
            RefreshSendStatus();
            ResetText("等待手机发送");
            Shown += delegate
            {
                pairingKey = PairingKey.Create();
                try { pairingKey = PairingKey.LoadOrSave(pairingKey); keySaved = true; }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
                RefreshNetworks(true);
                networkRefreshTimer.Start();
                sendRefreshTimer.Start();
            };
        }

        private static TableLayoutPanel CreateHeader()
        {
            var header = Grid(2, 2);
            header.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 64));
            header.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            header.RowStyles.Add(new RowStyle(SizeType.Absolute, 38));
            header.RowStyles.Add(new RowStyle(SizeType.Percent, 100));

            var mark = new Label
            {
                Text = "→", Font = new Font("Segoe UI Symbol", 21F), ForeColor = Color.White, BackColor = Green,
                Anchor = AnchorStyles.Top | AnchorStyles.Left, TextAlign = ContentAlignment.MiddleCenter,
                Size = new Size(48, 48), Margin = new Padding(0, 5, 0, 0)
            };
            header.Controls.Add(mark, 0, 0);
            header.SetRowSpan(mark, 2);
            header.Controls.Add(LabelOf("手机传文字", 21, Ink, true), 1, 0);
            var subtitle = LabelOf("在同一局域网与安卓手机双向发送文字", 10, Muted);
            subtitle.TextAlign = ContentAlignment.TopLeft;
            header.Controls.Add(subtitle, 1, 1);
            return header;
        }

        private TableLayoutPanel CreateConnectPanel()
        {
            var panel = Grid(1, 6);
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 24));
            panel.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 65));
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 38));
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 25));
            panel.Controls.Add(LabelOf("连接手机", 14, Ink, true), 0, 0);
            panel.Controls.Add(LabelOf("在安卓 App 里点「扫码配对」", 9, Muted), 0, 1);

            qr.Dock = DockStyle.Fill;
            qr.Margin = new Padding(0, 4, 0, 6);
            qr.SizeMode = PictureBoxSizeMode.CenterImage;
            qr.AccessibleName = "手机访问二维码";
            panel.Controls.Add(qr, 0, 2);
            qr.SizeChanged += delegate { DrawQr(); };

            var linkRow = Grid(2, 2);
            linkRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            linkRow.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 79));
            linkRow.RowStyles.Add(new RowStyle(SizeType.Absolute, 34));
            linkRow.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            address.Dock = DockStyle.Fill;
            address.Margin = new Padding(0, 0, 0, 2);
            address.Font = new Font("Consolas", 9F);
            address.BackColor = Canvas;
            address.ForeColor = Ink;
            address.BorderStyle = BorderStyle.FixedSingle;
            address.Multiline = true;
            address.WordWrap = true;
            address.ReadOnly = true;
            address.TabStop = false;
            address.AccessibleName = "手机访问地址";
            linkRow.Controls.Add(address, 0, 0);
            linkRow.SetColumnSpan(address, 2);
            var resetPairing = ButtonOf("重置配对", false);
            resetPairing.Dock = DockStyle.None;
            resetPairing.Anchor = AnchorStyles.Left | AnchorStyles.Top | AnchorStyles.Bottom;
            resetPairing.Width = 79;
            resetPairing.Click += delegate { ResetPairing(); };
            linkRow.Controls.Add(resetPairing, 0, 1);
            linkRow.Controls.Add(copyAddress, 1, 1);
            panel.Controls.Add(linkRow, 0, 3);

            var networkRow = Grid(2, 1);
            networkRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            networkRow.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 79));
            networks.Dock = DockStyle.Fill;
            networks.Margin = new Padding(0, 5, 8, 0);
            networks.Font = new Font("Microsoft YaHei UI", 9F);
            networks.DropDownStyle = ComboBoxStyle.DropDownList;
            networks.AccessibleName = "接收网络";
            var refresh = ButtonOf("刷新网络", false);
            refresh.Click += delegate { RefreshNetworks(true); };
            networkRow.Controls.Add(networks, 0, 0);
            networkRow.Controls.Add(refresh, 1, 0);
            panel.Controls.Add(networkRow, 0, 4);
            panel.Controls.Add(networkStatus, 0, 5);
            return panel;
        }

        private TableLayoutPanel CreateReceivePanel()
        {
            var panel = Grid(1, 4);
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 24));
            panel.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 40));
            panel.Controls.Add(LabelOf("收到的文字", 14, Ink, true), 0, 0);
            panel.Controls.Add(messageStatus, 0, 1);

            var textSurface = new Panel { Dock = DockStyle.Fill, Margin = new Padding(0, 8, 0, 14), Padding = new Padding(12), BackColor = Canvas };
            display.Dock = DockStyle.Fill;
            display.Font = new Font("Microsoft YaHei UI", 11F);
            display.BackColor = Canvas;
            display.BorderStyle = BorderStyle.None;
            display.ReadOnly = true;
            display.DetectUrls = false;
            display.AccessibleName = "收到的文字";
            textSurface.Controls.Add(display);
            panel.Controls.Add(textSurface, 0, 2);

            var actions = Grid(3, 1);
            actions.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 114));
            actions.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 77));
            actions.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            copyText.Margin = new Padding(0, 0, 8, 0);
            clearText.Margin = new Padding(0);
            actions.Controls.Add(copyText, 0, 0);
            actions.Controls.Add(clearText, 1, 0);
            panel.Controls.Add(actions, 0, 3);
            return panel;
        }

        private TableLayoutPanel CreateSendPanel()
        {
            var panel = Grid(1, 4);
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 24));
            panel.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            panel.RowStyles.Add(new RowStyle(SizeType.Absolute, 40));
            panel.Controls.Add(LabelOf("发送到手机", 14, Ink, true), 0, 0);
            panel.Controls.Add(sendStatus, 0, 1);

            draft.Dock = DockStyle.Fill;
            draft.Margin = new Padding(0, 6, 0, 10);
            draft.Multiline = true;
            draft.ScrollBars = ScrollBars.Vertical;
            draft.BorderStyle = BorderStyle.FixedSingle;
            draft.BackColor = Canvas;
            draft.ForeColor = Ink;
            draft.Font = new Font("Microsoft YaHei UI", 11F);
            draft.MaxLength = Receiver.MaxTextBytes + 1;
            draft.AccessibleName = "要发给手机的文字";
            panel.Controls.Add(draft, 0, 2);

            var actions = Grid(2, 1);
            actions.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 126));
            actions.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            sendPhone.Margin = new Padding(0);
            actions.Controls.Add(sendPhone, 0, 0);
            panel.Controls.Add(actions, 0, 3);
            return panel;
        }

        private static TableLayoutPanel Grid(int columns, int rows)
        {
            return new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = columns, RowCount = rows, Margin = new Padding(0) };
        }

        private static Panel Card(Control body)
        {
            var panel = new Panel { Dock = DockStyle.Fill, BackColor = Color.White, Padding = new Padding(16), Margin = new Padding(0) };
            panel.Paint += delegate(object sender, PaintEventArgs args)
            {
                using (var pen = new Pen(Edge))
                    args.Graphics.DrawRectangle(pen, 0, 0, panel.Width - 1, panel.Height - 1);
            };
            panel.Controls.Add(body);
            return panel;
        }

        private static Label LabelOf(string text, float size, Color color, bool bold = false)
        {
            return new Label
            {
                Text = text, Dock = DockStyle.Fill, Margin = new Padding(0), ForeColor = color,
                TextAlign = ContentAlignment.MiddleLeft, AutoEllipsis = true,
                Font = new Font("Microsoft YaHei UI", size, bold ? FontStyle.Bold : FontStyle.Regular)
            };
        }

        private static Button ButtonOf(string text, bool primary)
        {
            var button = new Button
            {
                Text = text, FlatStyle = FlatStyle.Flat, Dock = DockStyle.Fill, Margin = new Padding(0, 2, 0, 5),
                BackColor = primary ? Green : PaleGreen, ForeColor = primary ? Color.White : Green,
                Font = new Font("Microsoft YaHei UI", 9F, primary ? FontStyle.Bold : FontStyle.Regular),
                UseVisualStyleBackColor = false, Cursor = Cursors.Hand
            };
            button.FlatAppearance.BorderSize = 0;
            if (primary)
                button.EnabledChanged += delegate { button.BackColor = button.Enabled ? Green : PaleGreen; };
            return button;
        }

        private void RefreshNetworks(bool force = false)
        {
            if (!force && networks.DroppedDown)
                return;

            NetworkChoice[] choices;
            try { choices = NetworkChoice.Find().ToArray(); }
            catch (NetworkInformationException) { return; }

            bool changed = !networks.Items.Cast<NetworkChoice>().Select(choice => choice.Identity)
                .SequenceEqual(choices.Select(choice => choice.Identity));
            if (!changed)
            {
                if (force || (receiver == null && networks.SelectedItem != null))
                    ApplyNetwork();
                return;
            }

            int previous = -1;
            if (preferredNetwork != null)
            {
                previous = Array.FindIndex(choices, choice => choice.Identity == preferredNetwork.Identity);
                if (previous < 0)
                    previous = Array.FindIndex(choices, choice => choice.AdapterId == preferredNetwork.AdapterId);
            }

            selectingNetwork = true;
            networks.BeginUpdate();
            try
            {
                networks.Items.Clear();
                networks.Items.AddRange(choices);
                networks.SelectedIndex = previous >= 0 ? previous : (choices.Length == 0 ? -1 : 0);
            }
            finally
            {
                networks.EndUpdate();
                selectingNetwork = false;
            }
            ApplyNetwork();
        }

        private void ApplyNetwork(bool reconnect = false)
        {
            var network = (NetworkChoice)networks.SelectedItem;
            if (!reconnect && receiver != null && network != null && network.Address.Equals(boundAddress))
            {
                ShowListeningStatus(network.Name);
                return;
            }

            if (receiver != null)
                receiver.Dispose();
            receiver = null;
            boundAddress = null;

            if (network == null)
                SetStatus(networkStatus, "请连接 Wi-Fi 或网线，再刷新网络", ErrorColor);
            else
            {
                try
                {
                    receiver = new Receiver(network.Address, pairingKey, AcceptText, outbox);
                    boundAddress = network.Address;
                    ShowListeningStatus(network.Name);
                }
                catch (SocketException)
                {
                    SetStatus(networkStatus, "接收服务启动失败，请刷新网络重试", ErrorColor);
                }
            }

            address.Text = receiver == null ? "" : receiver.Url;
            address.SelectionStart = 0;
            copyAddress.Enabled = receiver != null;
            DrawQr();
        }

        private void ShowListeningStatus(string name)
        {
            if (keySaved)
                SetStatus(networkStatus, "正在接收 · " + name, Green);
            else
                SetStatus(networkStatus, "无法保存配对，重启后需重新扫码", ErrorColor);
        }

        private void ResetPairing()
        {
            if (MessageBox.Show(this, "重置后，已配对的手机需要重新扫码，等待送达的消息会撤回。", "重置配对", MessageBoxButtons.OKCancel, MessageBoxIcon.Question) != DialogResult.OK)
                return;

            string newKey = PairingKey.Create();
            try { PairingKey.Save(newKey); }
            catch (IOException) { SetStatus(networkStatus, "保存新配对失败，请重试", ErrorColor); return; }
            catch (UnauthorizedAccessException) { SetStatus(networkStatus, "保存新配对失败，请重试", ErrorColor); return; }
            pairingKey = newKey;
            keySaved = true;
            outbox = new PhoneOutbox();
            submittedId = null;
            submittedDraft = null;
            ApplyNetwork(true);
            RefreshSendStatus();
        }

        private void SendDraft()
        {
            string text = draft.Text;
            if (receiver == null || string.IsNullOrWhiteSpace(text))
                return;

            string id = outbox.Queue(Encoding.UTF8.GetBytes(text));
            if (id != null)
            {
                submittedDraft = text;
                submittedId = id;
            }
            RefreshSendStatus();
        }

        private void RefreshSendStatus()
        {
            var status = outbox.GetStatus();
            if (submittedId != null && submittedId == status.DeliveredId)
            {
                bool sameDraft = draft.Text == submittedDraft;
                submittedId = null;
                submittedDraft = null;
                if (sameDraft)
                    draft.Clear();
            }

            sendPhone.Enabled = receiver != null && status.DeviceName != null && !status.Pending && !draftTooLarge && draftHasText;
            if (status.Pending)
                SetStatus(sendStatus, status.Online ? "正在送达手机…" : "等待手机打开 App 接收", Muted);
            else if (draftTooLarge)
                SetStatus(sendStatus, "超过 1 MB，请分段发送", ErrorColor);
            else if (status.DeliveredId != null && !draftHasText)
                SetStatus(sendStatus, "已送达手机 · " + status.DeviceName, Green);
            else if (status.DeviceName == null)
                SetStatus(sendStatus, "在手机上打开 2.1.0 App 接收", Muted);
            else if (!status.Online)
                SetStatus(sendStatus, "在手机上打开已配对的 App 接收", Muted);
            else
                SetStatus(sendStatus, "发送给 · " + status.DeviceName, Green);
        }

        private void DrawQr()
        {
            Image previous = qr.Image;
            qr.Image = null;
            if (previous != null)
                previous.Dispose();
            if (receiver == null)
                return;

            using (var data = QRCodeGenerator.GenerateQrCode("PHONETEXT1:" + receiver.Url, QRCodeGenerator.ECCLevel.M))
            using (var renderer = new QRCode(data))
            {
                int pixels = Math.Min(qr.ClientSize.Width, qr.ClientSize.Height) / data.ModuleMatrix.Count;
                if (pixels > 0)
                    qr.Image = renderer.GetGraphic(pixels);
            }
        }

        private bool AcceptText(Receiver sender, string text)
        {
            try { return (bool)Invoke(new Func<bool>(delegate { return ShowText(sender, text); })); }
            catch (InvalidOperationException) { return false; }
        }

        private bool ShowText(Receiver sender, string text)
        {
            if (receiver != sender || IsDisposed || Disposing)
                return false;

            latest = text;
            receivedAt = DateTime.Now;
            display.ForeColor = Ink;
            display.Text = text;
            display.Select(0, 0);
            display.ScrollToCaret();
            SetStatus(messageStatus, "已收到 · " + receivedAt.ToString("HH:mm:ss"), Green);
            copyText.Enabled = true;
            clearText.Enabled = true;
            return true;
        }

        private void ResetText(string status)
        {
            latest = null;
            display.ForeColor = Muted;
            display.Text = "手机发送的文字会显示在这里。";
            SetStatus(messageStatus, status, Muted);
            copyText.Enabled = false;
            clearText.Enabled = false;
        }

        private static void CopyToClipboard(string text, Label status, string success)
        {
            if (string.IsNullOrEmpty(text))
                return;
            try
            {
                Clipboard.SetDataObject(text, true, 4, 60);
                SetStatus(status, success, Green);
            }
            catch (ExternalException)
            {
                SetStatus(status, "剪贴板正忙，请再试一次", ErrorColor);
            }
        }

        private static void SetStatus(Label label, string text, Color color)
        {
            if (label.Text != text)
                label.Text = text;
            if (label.ForeColor != color)
                label.ForeColor = color;
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                networkRefreshTimer.Dispose();
                sendRefreshTimer.Dispose();
                if (receiver != null)
                    receiver.Dispose();
                Image picture = qr.Image;
                qr.Image = null;
                if (picture != null)
                    picture.Dispose();
            }
            base.Dispose(disposing);
        }

        private sealed class NetworkChoice
        {
            internal readonly string Name;
            internal readonly string AdapterId;
            internal readonly IPAddress Address;
            private readonly bool wifi;

            private NetworkChoice(NetworkInterface adapter, IPAddress address)
            {
                Name = adapter.Name;
                AdapterId = adapter.Id;
                Address = address;
                wifi = adapter.NetworkInterfaceType == NetworkInterfaceType.Wireless80211;
            }

            public override string ToString() { return Name + " · " + Address; }

            internal string Identity { get { return AdapterId + "|" + Name + "|" + Address; } }

            internal static IEnumerable<NetworkChoice> Find()
            {
                return from adapter in NetworkInterface.GetAllNetworkInterfaces()
                       where adapter.OperationalStatus == OperationalStatus.Up && IsLocalAdapter(adapter)
                       from unicast in adapter.GetIPProperties().UnicastAddresses
                       where IsLocalAddress(unicast.Address) && unicast.DuplicateAddressDetectionState == DuplicateAddressDetectionState.Preferred
                       let choice = new NetworkChoice(adapter, unicast.Address)
                       orderby choice.wifi descending, choice.Name, choice.Address.ToString()
                       select choice;
            }

            private static bool IsLocalAdapter(NetworkInterface adapter)
            {
                var type = adapter.NetworkInterfaceType;
                if (type == NetworkInterfaceType.Wireless80211)
                    return true;
                string description = adapter.Description;
                if (description.IndexOf("WireGuard", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    description.IndexOf("Wintun", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    description.IndexOf("VPN", StringComparison.OrdinalIgnoreCase) >= 0)
                    return false;
                return type == NetworkInterfaceType.Ethernet ||
                    type == NetworkInterfaceType.GigabitEthernet || type == NetworkInterfaceType.FastEthernetFx ||
                    type == NetworkInterfaceType.FastEthernetT;
            }

            private static bool IsLocalAddress(IPAddress address)
            {
                if (address.AddressFamily != AddressFamily.InterNetwork)
                    return false;
                byte[] bytes = address.GetAddressBytes();
                return bytes[0] == 10 || (bytes[0] == 172 && bytes[1] >= 16 && bytes[1] <= 31) ||
                    (bytes[0] == 192 && bytes[1] == 168);
            }
        }
    }
}
