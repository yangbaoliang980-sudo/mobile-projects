package com.yanlingbrigade.mobile;

import android.content.Context;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import org.json.JSONObject;
import java.io.File;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.atomic.AtomicLong;

/** A single owner serializes all game and native collection operations. */
public final class UnityBridge {
    private static final ExecutorService worker = Executors.newSingleThreadExecutor();
    private static final ConcurrentHashMap<Long, String> results = new ConcurrentHashMap<>();
    private static final AtomicLong next = new AtomicLong();
    private static boolean initialized;
    private static File syncProgressFile;

    /**
     * Loads the native collection, the embedded Python runtime and the packaged
     * backend once per process. Every entry point must call this first: the
     * login dialog used to reach Python before the runtime existed, which turned
     * a working account into a generic "login not completed" failure.
     */
    private static synchronized void ensureInitialized(Context application) throws Exception {
        if (initialized) return;
        AccountVault.initialize(application);
        System.loadLibrary("rsdroid");
        if (!Python.isStarted()) Python.start(new AndroidPlatform(application));
        File folder = new File(application.getFilesDir(), "yanling");
        syncProgressFile = new File(folder, "game-save/sync-progress.json");
        if (!folder.isDirectory() && !folder.mkdirs()) throw new IllegalStateException("Cannot open app storage");
        File bundle = new File(folder, "backend.zip");
        File temporary = new File(folder, "backend.zip.partial");
        try (InputStream asset = application.getAssets().open("game-probe.zip")) {
            Files.copy(asset, temporary.toPath(), StandardCopyOption.REPLACE_EXISTING);
        }
        Files.move(temporary.toPath(), bundle.toPath(), StandardCopyOption.REPLACE_EXISTING);
        Python.getInstance().getModule("android_game_runtime").callAttr("initialize", bundle.toString(), folder.toString(), application.getPackageName());
        initialized = true;
    }

    public static long submit(Context context, String route, String body) {
        long id = next.incrementAndGet();
        Context application = context.getApplicationContext();
        boolean syncing = "studyAdventure".equals(route) && body != null && body.contains("accountSync");
        android.app.Activity activity = context instanceof android.app.Activity ? (android.app.Activity)context : null;
        if (syncing && activity != null) activity.runOnUiThread(() -> activity.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
        worker.execute(() -> {
            String result;
            try {
                ensureInitialized(application);
                result = Python.getInstance().getModule("android_game_runtime").callAttr("request", route, body).toString();
            } catch (Throwable error) {
                android.util.Log.e("YanlingBackend", "Local operation failed", error);
                JSONObject failure = new JSONObject();
                try { failure.put("ok", false).put("error", String.valueOf(error.getMessage())); }
                catch (Exception ignored) { }
                result = failure.toString();
            }
            results.put(id, result);
            if (syncing && activity != null) activity.runOnUiThread(() -> activity.getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
        });
        return id;
    }

    public static String poll(long id) { return results.remove(id); }
    public static void suspend(boolean wait) {
        java.util.concurrent.Future<?> task = worker.submit(() -> {
            if (initialized) Python.getInstance().getModule("android_game_runtime").callAttr("suspend");
        });
        if (wait) try { task.get(5, java.util.concurrent.TimeUnit.SECONDS); }
        catch (Exception error) { android.util.Log.w("YanlingBackend", "Suspend still pending; durable recovery retained"); }
    }
    public static String syncProgress() {
        try { return syncProgressFile != null && syncProgressFile.isFile() ? new String(Files.readAllBytes(syncProgressFile.toPath()), java.nio.charset.StandardCharsets.UTF_8) : null; }
        catch (Exception ignored) { return null; }
    }

    public static long login(android.app.Activity activity) {
        long id = next.incrementAndGet();
        activity.runOnUiThread(() -> {
            android.widget.LinearLayout form = new android.widget.LinearLayout(activity);
            form.setOrientation(android.widget.LinearLayout.VERTICAL);
            form.setPadding(32, 16, 32, 16);
            android.widget.EditText user = new android.widget.EditText(activity);
            user.setHint("AnkiWeb 邮箱"); user.setSingleLine(true);
            user.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
            android.widget.EditText password = new android.widget.EditText(activity);
            password.setHint("密码（仅用于本次登录）"); password.setSingleLine(true);
            password.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
            form.addView(user); form.addView(password);
            android.app.AlertDialog dialog = new android.app.AlertDialog.Builder(activity)
                .setTitle("登录 AnkiWeb").setView(form)
                .setNegativeButton("取消", (d, which) -> results.put(id, "{\"ok\":true,\"value\":{\"state\":\"cancelled\"}}"))
                .setPositiveButton("登录", (d, which) -> {
                    String name = user.getText().toString(); String secret = password.getText().toString();
                    password.setText(""); user.setText("");
                    worker.execute(() -> {
                        try {
                            ensureInitialized(activity.getApplicationContext());
                            String value = Python.getInstance().getModule("android_game_runtime").callAttr("login", name, secret).toString();
                            results.put(id, value);
                        } catch (Throwable error) {
                            android.util.Log.e("YanlingBackend", "AnkiWeb login bridge failed: " + error.getClass().getSimpleName());
                            results.put(id, "{\"ok\":false,\"error\":\"手机登录组件未能完成操作，请重开游戏后重试。\"}");
                        }
                    });
                }).create();
            dialog.setOnCancelListener(d -> results.put(id, "{\"ok\":true,\"value\":{\"state\":\"cancelled\"}}"));
            dialog.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
            dialog.show();
        });
        return id;
    }
}
