package app.zhijing.offline;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

final class PeerWire implements Closeable {
    static final int LIMIT = 2 * 1024 * 1024;
    static final String PATH = "/zhijing/peer/v1";
    interface Handler { String handle(String packet) throws Exception; }
    private final ServerSocket listener;
    private volatile Socket current;
    private final ScheduledExecutorService expiry = Executors.newSingleThreadScheduledExecutor();

    static boolean lan(String ip) {
        if (!ip.matches("(?:[0-9]{1,3}\\.){3}[0-9]{1,3}")) return false;
        String[] parts = ip.split("\\.");
        for (String part : parts)
            if (Integer.parseInt(part)>255 || (part.length()>1 && part.startsWith("0"))) return false;
        int b = Integer.parseInt(parts[1]);
        return parts[0].equals("10") || (parts[0].equals("192") && b==168)
            || (parts[0].equals("172") && b>=16 && b<=31);
    }

    static List<String> addresses() throws SocketException {
        List<String> found = new ArrayList<>();
        Enumeration<NetworkInterface> all = NetworkInterface.getNetworkInterfaces();
        if (all == null) return found;
        for (NetworkInterface net : Collections.list(all)) {
            if (!net.isUp() || net.isLoopback() || net.isPointToPoint()) continue;
            String name = net.getName().toLowerCase(Locale.ROOT);
            // Never offer the VPN virtual address as a reachable Wi-Fi listener.
            if (name.matches("(?:tun|tap|utun|wg|ipsec|ppp|vti|vpn|tailscale|zt).*")) continue;
            if (name.startsWith("rmnet") || name.startsWith("ccmni")) continue;
            for (InetAddress a : Collections.list(net.getInetAddresses())) {
                if (a instanceof Inet4Address && lan(a.getHostAddress()))
                    found.add(name.startsWith("wlan") ? 0 : found.size(), a.getHostAddress());
            }
        }
        return found;
    }

    PeerWire(String ip, Handler handler) throws IOException {
        if (!addresses().contains(ip)) throw new IOException("Wi-Fi 地址已改变");
        listener = new ServerSocket(0, 4, InetAddress.getByName(ip));
        expiry.schedule(this::close, 10, TimeUnit.MINUTES);
        new Thread(() -> {
            while (!listener.isClosed()) {
                try (Socket client = listener.accept()) {
                    current = client;
                    if (!listener.isClosed() && lan(client.getInetAddress().getHostAddress())) {
                        client.setSoTimeout(6000);
                        serve(client, handler);
                    }
                } catch (Exception ignored) {
                    // A disconnected or invalid peer must not terminate the listening session.
                } finally { current = null; }
            }
        }, "ZhijingPeer").start();
    }

    int port() { return listener.getLocalPort(); }

    private static void serve(Socket socket, Handler handler) throws Exception {
        DataInputStream in = new DataInputStream(new BufferedInputStream(socket.getInputStream()));
        StringBuilder header = new StringBuilder();
        while (true) {
            int c = in.read();
            if (c < 0 || header.length() >= 8192) throw new IOException();
            header.append((char)c);
            int n = header.length();
            if (c == 10 && n >= 4 && header.substring(n-4).equals("\r\n\r\n")) break;
        }
        String[] lines = header.toString().split("\r\n");
        if (!lines[0].equals("POST " + PATH + " HTTP/1.1")) return;
        int size = -1;
        boolean json = false;
        for (int i=1; i<lines.length; i++) {
            String[] field = lines[i].split(":", 2);
            if (field.length != 2) return;
            String name = field[0].trim().toLowerCase(Locale.ROOT);
            String value = field[1].trim();
            if (name.equals("origin") || name.equals("transfer-encoding")) return;
            if (name.equals("content-length")) {
                if (size != -1 || !value.matches("[0-9]{1,7}")) return;
                size = Integer.parseInt(value);
            }
            if (name.equals("content-type")) json = value.split(";")[0].trim().equalsIgnoreCase("application/json");
        }
        if (!json || size < 2 || size > LIMIT) return;
        byte[] data = new byte[size];
        in.readFully(data);
        String answer = handler.handle(new String(data, StandardCharsets.UTF_8));
        if (answer == null || answer.isEmpty()) return;
        byte[] result = answer.getBytes(StandardCharsets.UTF_8);
        if (result.length > LIMIT) return;
        OutputStream out = socket.getOutputStream();
        out.write(("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: "
                +result.length+"\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
        out.write(result);
        out.flush();
    }

    static String post(String ip, int port, String packet) throws IOException {
        if (!lan(ip) || port < 1024 || port > 65535) throw new IOException();
        byte[] data = packet.getBytes(StandardCharsets.UTF_8);
        if (data.length > LIMIT) throw new IOException();
        HttpURLConnection c = (HttpURLConnection)URI.create("http://" + ip + ":" + port + PATH).toURL().openConnection(Proxy.NO_PROXY);
        try {
            c.setConnectTimeout(8000);
            c.setReadTimeout(60000);
            c.setInstanceFollowRedirects(false);
            c.setRequestMethod("POST");
            c.setRequestProperty("Content-Type","application/json");
            c.setDoOutput(true);
            c.setFixedLengthStreamingMode(data.length);
            try (OutputStream out = c.getOutputStream()) { out.write(data); }
            if (c.getResponseCode() != 200) throw new IOException();
            try (InputStream in = c.getInputStream()) {
                ByteArrayOutputStream result = new ByteArrayOutputStream();
                byte[] part = new byte[16384];
                for (int n; (n=in.read(part)) != -1;) {
                    if (result.size()+n > LIMIT) throw new IOException();
                    result.write(part,0,n);
                }
                return result.toString("UTF-8");
            }
        } finally { c.disconnect(); }
    }

    public void close() {
        try { listener.close(); } catch (IOException ignored) {}
        Socket s = current;
        if (s != null) try { s.close(); } catch (IOException ignored) {}
        expiry.shutdownNow();
    }
}
