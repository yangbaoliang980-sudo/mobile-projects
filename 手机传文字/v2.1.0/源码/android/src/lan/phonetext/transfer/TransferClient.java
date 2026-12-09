package lan.phonetext.transfer;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.regex.Pattern;

final class TransferClient {
    static final int MAX_BYTES = 1024 * 1024;
    private static final String PAIR_MARKER = "PhoneText/1\n";
    private static final Pattern MESSAGE_ID = Pattern.compile("[a-f0-9]{32}");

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

    static Incoming pollInbox(String address, String deviceId, String model, String acknowledgment) throws IOException {
        HttpURLConnection connection = open(address, "/inbox", 2000, 6000);
        try {
            connection.setRequestProperty("X-PhoneText-Device", deviceId);
            connection.setRequestProperty("X-PhoneText-Device-Name", URLEncoder.encode(model, "UTF-8").replace("+", "%20"));
            if (acknowledgment != null) connection.setRequestProperty("X-PhoneText-Ack", acknowledgment);
            post(connection, new byte[0]);
            String text = readResponse(connection, MAX_BYTES);
            String id = connection.getHeaderField("X-PhoneText-Message");
            if (id == null && text.isEmpty()) return null;
            if (id == null || !MESSAGE_ID.matcher(id).matches() || text.isEmpty())
                throw new IOException("Unexpected phone inbox response");
            return new Incoming(id, text);
        } finally {
            connection.disconnect();
        }
    }

    private static String request(String address, String action, byte[] payload) throws IOException {
        HttpURLConnection connection = open(address, action, 5000, 15000);
        try {
            if (payload != null) post(connection, payload);
            return readResponse(connection, 512);
        } finally {
            connection.disconnect();
        }
    }

    private static HttpURLConnection open(String address, String action, int connectTimeout, int readTimeout) throws IOException {
        String validated = PairingAddress.parse(address);
        if (validated == null) throw new IOException("Invalid pairing address");
        HttpURLConnection connection = (HttpURLConnection) new URL(validated + action).openConnection(Proxy.NO_PROXY);
        connection.setConnectTimeout(connectTimeout);
        connection.setReadTimeout(readTimeout);
        connection.setInstanceFollowRedirects(false);
        connection.setUseCaches(false);
        connection.setRequestProperty("X-PhoneText-Client", "1");
        connection.setRequestProperty("Connection", "close");
        return connection;
    }

    private static void post(HttpURLConnection connection, byte[] payload) throws IOException {
        connection.setRequestMethod("POST");
        connection.setDoOutput(true);
        connection.setRequestProperty("Content-Type", "text/plain; charset=utf-8");
        connection.setFixedLengthStreamingMode(payload.length);
        try (OutputStream output = connection.getOutputStream()) {
            output.write(payload);
        }
    }

    private static String readResponse(HttpURLConnection connection, int limit) throws IOException {
        int code = connection.getResponseCode();
        if (code != HttpURLConnection.HTTP_OK) throw new ReceiverError(code);

        try (InputStream input = connection.getInputStream(); ByteArrayOutputStream buffer = new ByteArrayOutputStream()) {
            byte[] chunk = new byte[8192];
            int read;
            while ((read = input.read(chunk)) != -1) {
                if (buffer.size() + read > limit) throw new IOException("Unexpected response length");
                buffer.write(chunk, 0, read);
            }
            return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(buffer.toByteArray())).toString();
        }
    }

    static final class Incoming {
        final String id;
        final String text;

        Incoming(String id, String text) {
            this.id = id;
            this.text = text;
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
