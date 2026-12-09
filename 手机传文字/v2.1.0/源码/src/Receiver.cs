using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

namespace PhoneText
{
    internal sealed class Receiver : IDisposable
    {
        private const int PreferredPort = 41572;
        internal const int MaxTextBytes = 1024 * 1024;
        private static readonly UTF8Encoding Utf8 = new UTF8Encoding(false, true);
        private static readonly Regex Identifier = new Regex(@"\A[0-9a-f]{32}\z");
        private readonly TcpListener listener;
        private readonly SemaphoreSlim connections = new SemaphoreSlim(12);
        private readonly string host;
        private readonly string sessionPath;
        private readonly Func<Receiver, string, bool> onText;
        private readonly PhoneOutbox outbox;
        private volatile bool stopped;

        internal string Url { get; private set; }

        internal Receiver(IPAddress address, string pairingKey, Func<Receiver, string, bool> onText, PhoneOutbox outbox)
        {
            this.onText = onText;
            this.outbox = outbox;
            sessionPath = "/s/" + pairingKey;

            try { listener = Listen(address, PreferredPort); }
            catch (SocketException) { listener = Listen(address, 0); }

            host = listener.LocalEndpoint.ToString();
            Url = "http://" + host + sessionPath;
            new Thread(AcceptClients) { IsBackground = true, Name = "Phone text receiver" }.Start();
        }

        private static TcpListener Listen(IPAddress address, int port)
        {
            var server = new TcpListener(address, port);
            server.ExclusiveAddressUse = true;
            try { server.Start(16); }
            catch { server.Stop(); throw; }
            return server;
        }

        private void AcceptClients()
        {
            while (!stopped)
            {
                TcpClient client;
                try { client = listener.AcceptTcpClient(); }
                catch (SocketException) { return; }
                catch (InvalidOperationException) { return; }

                if (!connections.Wait(0))
                {
                    client.Close();
                    continue;
                }
                ThreadPool.QueueUserWorkItem(HandleClient, client);
            }
        }

        private void HandleClient(object state)
        {
            using (var client = (TcpClient)state)
            {
                try
                {
                    client.ReceiveTimeout = 5000;
                    client.SendTimeout = 5000;
                    var stream = client.GetStream();
                    using (var input = new BufferedStream(stream))
                    {
                        try
                        {
                            Respond(input, stream);
                            // The app closes after reading Content-Length. Let it close first so the listener can restart on the same port.
                            client.ReceiveTimeout = 400;
                            input.ReadByte();
                        }
                        catch (HttpError error)
                        {
                            WriteResponse(stream, error.Status, "text/plain; charset=utf-8", Utf8.GetBytes(error.Message));
                            FinishRejectedRequest(client, input);
                        }
                    }
                }
                catch (IOException) { }
                catch (SocketException) { }
                catch (ObjectDisposedException) { }
                finally { connections.Release(); }
            }
        }

        private static void FinishRejectedRequest(TcpClient client, Stream input)
        {
            // Send the error before closing a socket that may still have an incoming body.
            client.Client.Shutdown(SocketShutdown.Send);
            client.ReceiveTimeout = 500;
            var timer = Stopwatch.StartNew();
            var buffer = new byte[8192];
            int remaining = MaxTextBytes + buffer.Length;
            while (remaining > 0 && timer.ElapsedMilliseconds < 500)
            {
                int read = input.Read(buffer, 0, Math.Min(remaining, buffer.Length));
                if (read == 0)
                    return;
                remaining -= read;
            }
        }

        private void Respond(Stream input, Stream output)
        {
            var timer = Stopwatch.StartNew();
            int headerBytesRemaining = 8192;
            string[] request = ReadLine(input, timer, ref headerBytesRemaining).Split(' ');
            if (request.Length != 3 || (request[2] != "HTTP/1.1" && request[2] != "HTTP/1.0"))
                throw new HttpError("400 Bad Request", "请求格式错误。");

            var headers = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            string line;
            while ((line = ReadLine(input, timer, ref headerBytesRemaining)).Length != 0)
            {
                int separator = line.IndexOf(':');
                if (separator <= 0)
                    throw new HttpError("400 Bad Request", "请求格式错误。");
                string key = line.Substring(0, separator);
                if (headers.ContainsKey(key))
                    throw new HttpError("400 Bad Request", "请求格式错误。");
                headers.Add(key, line.Substring(separator + 1).Trim());
            }

            string requestHost;
            if (stopped || !headers.TryGetValue("Host", out requestHost) || requestHost != host)
                throw new HttpError("404 Not Found", "二维码已失效，请重新扫码。");

            string clientVersion;
            if (headers.ContainsKey("Origin") ||
                !headers.TryGetValue("X-PhoneText-Client", out clientVersion) || clientVersion != "1")
                throw new HttpError("403 Forbidden", "请在安卓「手机传文字」App 中连接电脑。");

            if (request[0] == "GET" && request[1] == sessionPath + "/pair")
            {
                WriteResponse(output, "200 OK", "text/plain; charset=utf-8", Utf8.GetBytes("PhoneText/1\n" + Environment.MachineName));
                return;
            }

            if (request[0] == "POST" && request[1] == sessionPath + "/inbox")
            {
                RespondToPhonePoll(output, headers);
                return;
            }

            if (request[0] != "POST" || request[1] != sessionPath + "/text")
                throw new HttpError("404 Not Found", "二维码已失效，请重新扫码。");

            string type;
            if (!headers.TryGetValue("Content-Type", out type) ||
                !string.Equals(type.Split(';')[0].Trim(), "text/plain", StringComparison.OrdinalIgnoreCase))
                throw new HttpError("415 Unsupported Media Type", "请通过发送页传输文字。");

            int length;
            string contentLength;
            if (headers.ContainsKey("Transfer-Encoding") ||
                !headers.TryGetValue("Content-Length", out contentLength) ||
                !int.TryParse(contentLength, NumberStyles.None, CultureInfo.InvariantCulture, out length))
                throw new HttpError("400 Bad Request", "请求长度错误。");
            if (length > MaxTextBytes)
                throw new HttpError("413 Payload Too Large", "单次最多发送 1 MB 文字。");

            var bytes = new byte[length];
            int position = 0;
            while (position < length)
            {
                CheckTime(timer);
                int received = input.Read(bytes, position, length - position);
                if (received == 0)
                    throw new HttpError("400 Bad Request", "文字没有传完整。");
                position += received;
            }

            string text;
            try { text = Utf8.GetString(bytes); }
            catch (DecoderFallbackException) { throw new HttpError("400 Bad Request", "文字编码错误。"); }
            if (string.IsNullOrWhiteSpace(text))
                throw new HttpError("400 Bad Request", "请输入要发送的文字。");
            if (stopped || !onText(this, text))
                throw new HttpError("410 Gone", "接收端已关闭或已更换二维码。");

            WriteResponse(output, "200 OK", "text/plain; charset=utf-8", Utf8.GetBytes("已发送到电脑"));
        }

        private void RespondToPhonePoll(Stream output, Dictionary<string, string> headers)
        {
            string device;
            string acknowledgment;
            string length;
            if (!headers.TryGetValue("X-PhoneText-Device", out device) || !Identifier.IsMatch(device) ||
                (headers.TryGetValue("X-PhoneText-Ack", out acknowledgment) && !Identifier.IsMatch(acknowledgment)) ||
                headers.ContainsKey("Transfer-Encoding") ||
                (headers.TryGetValue("Content-Length", out length) && length != "0"))
                throw new HttpError("400 Bad Request", "无法识别手机的接收请求。");

            string label;
            if (headers.TryGetValue("X-PhoneText-Device-Name", out label))
                label = Uri.UnescapeDataString(label).Trim();
            if (string.IsNullOrEmpty(label) || label.Length > 64 || Regex.IsMatch(label, @"\p{C}"))
                label = "Android 手机";

            PhoneOutbox.Message message;
            if (!outbox.Poll(device, label, acknowledgment, out message))
                throw new HttpError("409 Conflict", "电脑正在向另一部手机发送。需要切换时，请在电脑重置配对后重新扫码。");

            WriteResponse(output, "200 OK", "text/plain; charset=utf-8",
                message == null ? new byte[0] : message.Payload, message == null ? null : message.Id);
        }

        private static string ReadLine(Stream input, Stopwatch timer, ref int remaining)
        {
            var line = new StringBuilder();
            bool carriageReturn = false;
            while (remaining > 0)
            {
                CheckTime(timer);
                int value = input.ReadByte();
                remaining--;
                if (carriageReturn && value == '\n')
                    return line.ToString();
                if (carriageReturn || value == -1 || value == '\n' || value == 0)
                    throw new HttpError("400 Bad Request", "请求格式错误。");
                carriageReturn = value == '\r';
                if (!carriageReturn)
                    line.Append((char)value);
            }
            throw new HttpError("431 Request Header Fields Too Large", "请求头过长。");
        }

        private static void CheckTime(Stopwatch timer)
        {
            if (timer.ElapsedMilliseconds > 15000)
                throw new HttpError("408 Request Timeout", "发送超时，请重试。");
        }

        private void WriteResponse(Stream stream, string status, string type, byte[] body, string messageId = null)
        {
            string header = "HTTP/1.1 " + status + "\r\nContent-Type: " + type +
                "\r\nContent-Length: " + body.Length.ToString(CultureInfo.InvariantCulture) +
                "\r\nConnection: close\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer" +
                "\r\nX-Content-Type-Options: nosniff\r\n" +
                (messageId == null ? "" : "X-PhoneText-Message: " + messageId + "\r\n") + "\r\n";
            byte[] headerBytes = Encoding.ASCII.GetBytes(header);
            stream.Write(headerBytes, 0, headerBytes.Length);
            stream.Write(body, 0, body.Length);
        }

        public void Dispose()
        {
            stopped = true;
            listener.Stop();
        }

        private sealed class HttpError : Exception
        {
            internal readonly string Status;

            internal HttpError(string status, string message) : base(message)
            {
                Status = status;
            }
        }
    }
}
