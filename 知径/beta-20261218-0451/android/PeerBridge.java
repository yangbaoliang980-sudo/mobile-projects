package app.zhijing.offline;

import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.util.AtomicFile;
import org.json.*;
import java.io.*;
import java.util.concurrent.*;

public final class PeerBridge {
    private final WebView view;
    private final AtomicFile history;
    private PeerWire server;
    private volatile String incoming, result;
    private int requestId;
    private boolean sending;

    public static void install(WebView view) {
        view.addJavascriptInterface(new PeerBridge(view), "ZhijingPeer");
    }

    private PeerBridge(WebView web) {
        view = web;
        history = new AtomicFile(new File(web.getContext().getFilesDir(), "peer-history-v1.json"));
        web.addOnAttachStateChangeListener(new android.view.View.OnAttachStateChangeListener() {
            public void onViewDetachedFromWindow(android.view.View v) { stop(); }
            public void onViewAttachedToWindow(android.view.View v) {}
        });
    }

    @JavascriptInterface public String load() {
        try { return new String(history.readFully(), "UTF-8"); }
        catch (FileNotFoundException absent) { return "{}"; }
        catch (IOException error) { return ""; }
    }

    @JavascriptInterface public boolean store(String json) {
        FileOutputStream file = null;
        try {
            if (json.length() > 2000000) return false;
            file = history.startWrite();
            file.write(json.getBytes("UTF-8"));
            history.finishWrite(file);
            return true;
        } catch (IOException error) { history.failWrite(file); return false; }
    }

    @JavascriptInterface public String addresses() {
        try { return new JSONArray(PeerWire.addresses()).toString(); }
        catch (Exception error) { return "[]"; }
    }

    @JavascriptInterface public synchronized int start(String ip) {
        stop();
        ArrayBlockingQueue<String> mailbox = new ArrayBlockingQueue<>(1);
        try {
            server = new PeerWire(ip, packet -> {
                int id;
                synchronized (this) {
                    if (active != mailbox) return null;
                    id = ++requestId;
                    incoming = packet;
                    mailbox.clear();
                }
                view.post(() -> view.evaluateJavascript("window.zjIncoming("+id+")", null));
                return mailbox.poll(55, TimeUnit.SECONDS);
            });
            active = mailbox;
            view.post(() -> view.setKeepScreenOn(true));
            return server.port();
        } catch (Exception error) { return 0; }
    }

    private ArrayBlockingQueue<String> active;
    @JavascriptInterface public synchronized String take(int id) {
        return id == requestId ? incoming : null;
    }
    @JavascriptInterface public synchronized void reply(int id, String packet) {
        if (id == requestId && active != null) active.offer(packet);
        if (id == requestId) incoming = null;
    }
    @JavascriptInterface public synchronized void stop() {
        requestId++;
        if (active != null) active.offer("");
        active = null;
        incoming = null;
        if (server != null) {
            server.close();
            view.post(() -> view.setKeepScreenOn(false));
        }
        server = null;
    }
    @JavascriptInterface public synchronized boolean send(int id, String ip, int port, String packet) {
        if (sending) return false;
        sending = true;
        new Thread(() -> {
            try { result = PeerWire.post(ip, port, packet); }
            catch (Exception error) { result = ""; }
            synchronized (this) { sending = false; }
            view.post(() -> view.evaluateJavascript("window.zjReceived("+id+")", null));
        }, "ZhijingSend").start();
        return true;
    }
    @JavascriptInterface public String response() { return result; }
}
