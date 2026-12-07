package lan.phonetext.transfer;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;

final class TransferClient {
    static final int MAX_BYTES = 1024 * 1024;
    private static final String PAIR_MARKER = "PhoneText/1\n";

    private TransferClient() { }

    static String pair(String address) throws IOException {
        String response = request(address, "/pair", null);
        if (!response.startsWith(PAIR_MARKER)) throw new IOException("Unexpected receiver protocol");
        String name = response.substring(PAIR_MARKER.length()).trim();
        if (name.isEmpty() || name.length() > 128 || name.indexOf('\n') >= 0 || name.indexOf('\r') >= 0)
            throw new IOException("Unexpected computer name");
        return name;
    }

    static void send(String address, byte[] payload) throws IOException {
        if (payload.length == 0 || payload.length > MAX_BYTES) throw new IllegalArgumentException("Invalid text size");
        if (!request(address, "/text", payload).equals("已发送到电脑"))
            throw new IOException("Unexpected receipt");
    }

    private static String request(String address, String action, byte[] payload) throws IOException {
        String validated = PairingAddress.parse(address);
        if (validated == null) throw new IOException("Invalid pairing address");
        HttpURLConnection connection = (HttpURLConnection) new URL(validated + action).openConnection(Proxy.NO_PROXY);
        try {
            connection.setConnectTimeout(5000);
            connection.setReadTimeout(15000);
            connection.setInstanceFollowRedirects(false);
            connection.setUseCaches(false);
            connection.setRequestProperty("X-PhoneText-Client", "1");
            connection.setRequestProperty("Connection", "close");
            if (payload != null) {
                connection.setRequestMethod("POST");
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "text/plain; charset=utf-8");
                connection.setFixedLengthStreamingMode(payload.length);
                try (OutputStream output = connection.getOutputStream()) {
                    output.write(payload);
                }
            }

            int code = connection.getResponseCode();
            if (code != HttpURLConnection.HTTP_OK) throw new ReceiverError(code);

            try (InputStream input = connection.getInputStream(); ByteArrayOutputStream buffer = new ByteArrayOutputStream()) {
                byte[] chunk = new byte[256];
                int read;
                while ((read = input.read(chunk)) != -1) {
                    if (buffer.size() + read > 512) throw new IOException("Unexpected response length");
                    buffer.write(chunk, 0, read);
                }
                return new String(buffer.toByteArray(), StandardCharsets.UTF_8);
            }
        } finally {
            connection.disconnect();
        }
    }

    static final class ReceiverError extends IOException {
        final int status;

        ReceiverError(int status) {
            super("Receiver returned " + status);
            this.status = status;
        }
    }
}
