using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace PhoneText
{
    internal static class PairingKey
    {
        private static readonly string FilePath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PhoneText", "pairing-key.txt");

        internal static string LoadOrSave(string firstKey)
        {
            if (File.Exists(FilePath))
            {
                string key = File.ReadAllText(FilePath);
                if (Regex.IsMatch(key, @"\A[A-Za-z0-9_-]{22}\z"))
                    return key;
            }
            Save(firstKey);
            return firstKey;
        }

        internal static void Save(string key)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(FilePath));
            string pending = FilePath + ".new";
            File.WriteAllText(pending, key, new UTF8Encoding(false));
            if (File.Exists(FilePath))
                File.Replace(pending, FilePath, null);
            else
                File.Move(pending, FilePath);
        }

        internal static string Create()
        {
            var bytes = new byte[16];
            using (var random = RandomNumberGenerator.Create())
                random.GetBytes(bytes);
            return Convert.ToBase64String(bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_');
        }
    }
}
