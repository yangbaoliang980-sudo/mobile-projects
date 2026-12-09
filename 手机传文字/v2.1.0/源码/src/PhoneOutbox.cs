using System;

namespace PhoneText
{
    internal sealed class PhoneOutbox
    {
        private readonly object gate = new object();
        private string deviceId;
        private string deviceName;
        private DateTime lastSeen;
        private Message pending;
        private string deliveredId;

        internal bool Poll(string device, string name, string acknowledgment, out Message message)
        {
            lock (gate)
            {
                if (deviceId != null && deviceId != device)
                {
                    message = null;
                    return false;
                }

                deviceId = device;
                deviceName = name;
                lastSeen = DateTime.UtcNow;
                if (pending != null && acknowledgment == pending.Id)
                {
                    deliveredId = pending.Id;
                    pending = null;
                }
                message = pending;
                return true;
            }
        }

        internal string Queue(byte[] payload)
        {
            lock (gate)
            {
                if (deviceId == null || pending != null || payload.Length == 0 || payload.Length > Receiver.MaxTextBytes)
                    return null;

                pending = new Message(Guid.NewGuid().ToString("N"), payload);
                return pending.Id;
            }
        }

        internal Status GetStatus()
        {
            lock (gate)
            {
                bool online = deviceId != null && DateTime.UtcNow - lastSeen < TimeSpan.FromSeconds(8);
                return new Status(deviceName, online, pending != null, deliveredId);
            }
        }

        internal sealed class Message
        {
            internal readonly string Id;
            internal readonly byte[] Payload;

            internal Message(string id, byte[] payload)
            {
                Id = id;
                Payload = payload;
            }
        }

        internal struct Status
        {
            internal readonly string DeviceName;
            internal readonly bool Online;
            internal readonly bool Pending;
            internal readonly string DeliveredId;

            internal Status(string deviceName, bool online, bool pending, string deliveredId)
            {
                DeviceName = deviceName;
                Online = online;
                Pending = pending;
                DeliveredId = deliveredId;
            }
        }
    }
}
