package app.zhijing.offline;

import java.io.*;
import java.util.concurrent.CountDownLatch;

public class WireTest {
    public static void main(String[] args) throws Exception {
        String ip = PeerWire.addresses().get(0);
        try (PeerWire echo = new PeerWire(ip, packet -> packet)) {
            String packet = "{\"message\":\"安卓互传\"}";
            if (!packet.equals(PeerWire.post(ip, echo.port(), packet))) throw new IOException();
        }
        BufferedReader input = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        try (PeerWire wire = new PeerWire(ip, packet -> {
            System.out.println(packet);
            return input.readLine();
        })) {
            System.out.println(ip + ":" + wire.port());
            new CountDownLatch(1).await();
        }
    }
}
