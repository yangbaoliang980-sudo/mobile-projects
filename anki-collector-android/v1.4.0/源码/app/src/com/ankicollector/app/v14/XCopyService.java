package com.ankicollector.app.v14;

import android.accessibilityservice.AccessibilityService;
import android.content.ClipData;
import android.content.ClipDescription;
import android.content.ClipboardManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.Looper;
import android.os.PersistableBundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.TextView;
import android.widget.Toast;

import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

public final class XCopyService extends AccessibilityService {
    enum Status { DISABLED, WAITING, CONNECTED }

    private static final String X_PACKAGE = "com.twitter.android";
    private static final int COPY_EVENT_MAX_AGE_MS = 1000;
    private static final int COPY_TIMESTAMP_TOLERANCE_MS = 350;
    private static final int READ_TIMEOUT_MS = 1200;
    private static final Set<Runnable> connectionListeners = new HashSet<>();
    private static boolean connected;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable readClipboard = this::readFreshCopy;
    private final Runnable removeBanner = this::clearBanner;
    private WindowManager windows;
    private ClipboardManager clipboard;
    private CollectorStore store;
    private int xMenuId = -1;
    private long earliestClipTimestamp;
    private long readDeadline;
    private TextView banner;
    private WindowManager.LayoutParams bannerParams;

    static Status status(Context context) {
        if (Settings.Secure.getInt(context.getContentResolver(), Settings.Secure.ACCESSIBILITY_ENABLED, 0) == 0) {
            return Status.DISABLED;
        }
        String enabled = Settings.Secure.getString(context.getContentResolver(),
                Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        if (enabled == null) return Status.DISABLED;
        ComponentName component = new ComponentName(context, XCopyService.class);
        for (String service : enabled.split(":")) {
            if (component.equals(ComponentName.unflattenFromString(service))) {
                return connected ? Status.CONNECTED : Status.WAITING;
            }
        }
        return Status.DISABLED;
    }

    static void addConnectionListener(Runnable listener) {
        connectionListeners.add(listener);
    }

    static void removeConnectionListener(Runnable listener) {
        connectionListeners.remove(listener);
    }

    private static void setConnected(boolean active) {
        if (connected == active) return;
        connected = active;
        for (Runnable listener : connectionListeners) listener.run();
    }

    @Override protected void onServiceConnected() {
        windows = getSystemService(WindowManager.class);
        clipboard = getSystemService(ClipboardManager.class);
        store = new CollectorStore(this);
        setConnected(windows != null && clipboard != null);
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent event) {
        if (event.getPackageName() == null || !X_PACKAGE.contentEquals(event.getPackageName())) return;
        if (event.getEventType() == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
            if (isXSelectionMenu(event)) xMenuId = event.getWindowId();
            return;
        }
        if (event.getEventType() != AccessibilityEvent.TYPE_VIEW_CLICKED
                || xMenuId < 0 || event.getWindowId() != xMenuId || !isCopyClick(event)) return;
        // Select All keeps the same toolbar open. Only consume it on Copy.
        xMenuId = -1;

        long age = SystemClock.uptimeMillis() - event.getEventTime();
        if (age < 0 || age > COPY_EVENT_MAX_AGE_MS) return;
        AccessibilityNodeInfo current = getRootInActiveWindow();
        if (current == null || current.getPackageName() == null
                || !X_PACKAGE.contentEquals(current.getPackageName())) return;

        clearBanner();
        earliestClipTimestamp = System.currentTimeMillis() - age - COPY_TIMESTAMP_TOLERANCE_MS;
        readDeadline = SystemClock.uptimeMillis() + READ_TIMEOUT_MS;
        showBanner();
    }

    private boolean isXSelectionMenu(AccessibilityEvent event) {
        String labels = event.getText().toString().toLowerCase(Locale.ROOT);
        return labels.contains("grok") && (labels.contains("复制") || labels.contains("copy"))
                && (labels.contains("全选") || labels.contains("select all")
                    || labels.contains("隐藏") || labels.contains("hide"));
    }

    private boolean isCopyClick(AccessibilityEvent event) {
        for (CharSequence label : event.getText()) {
            if (isCopyLabel(label)) return true;
        }
        return isCopyLabel(event.getContentDescription());
    }

    private boolean isCopyLabel(CharSequence label) {
        if (label == null) return false;
        String value = label.toString().trim();
        return "复制".equals(value) || "複製".equals(value) || "copy".equalsIgnoreCase(value);
    }

    private void showBanner() {
        if (windows == null || clipboard == null || store == null) return;
        banner = new TextView(this) {
            @Override public void onWindowFocusChanged(boolean focused) {
                super.onWindowFocusChanged(focused);
                if (focused) handler.post(readClipboard);
            }
        };
        banner.setText("Anki 采词 · 正在保存");
        banner.setTextColor(Color.WHITE);
        banner.setTextSize(14);
        banner.setPadding(dp(14), dp(8), dp(14), dp(8));
        GradientDrawable surface = new GradientDrawable();
        surface.setColor(0xff245744);
        surface.setCornerRadius(dp(18));
        banner.setBackground(surface);

        bannerParams = new WindowManager.LayoutParams(WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                        | WindowManager.LayoutParams.FLAG_ALT_FOCUSABLE_IM, PixelFormat.TRANSLUCENT);
        bannerParams.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
        bannerParams.y = dp(20);
        try {
            windows.addView(banner, bannerParams);
        } catch (WindowManager.BadTokenException | SecurityException error) {
            clearBanner();
            Toast.makeText(this, "本次未能自动保存", Toast.LENGTH_SHORT).show();
            return;
        }
        handler.postDelayed(readClipboard, 80);
    }

    private void readFreshCopy() {
        if (banner == null || readDeadline == 0) return;
        handler.removeCallbacks(readClipboard);
        if (SystemClock.uptimeMillis() > readDeadline) {
            settleBanner("本次未读到新复制的文字");
            return;
        }
        if (banner.hasWindowFocus()) {
            // Read the description first so an old clip is never retrieved.
            ClipDescription description = clipboard.getPrimaryClipDescription();
            if (isFreshLocalText(description)) {
                ClipData clip = clipboard.getPrimaryClip();
                if (clip != null && clip.getItemCount() == 1
                        && clip.getDescription().getTimestamp() == description.getTimestamp()) {
                    CharSequence value = clip.getItemAt(0).getText();
                    if (value != null && value.length() > 0) {
                        CollectorStore.AddResult result = store.add(Category.WORD, value.toString());
                        switch (result) {
                            case ADDED: settleBanner("已存入单词待办"); break;
                            case TAGGED_DUPLICATE: settleBanner("已存入单词待办，已标记重复"); break;
                            case DUPLICATE: settleBanner("已在单词待办中"); break;
                            case EMPTY: settleBanner("复制内容为空"); break;
                            default: settleBanner("保存失败，可重新复制");
                        }
                        return;
                    }
                }
            }
        }
        handler.postDelayed(readClipboard, 75);
    }

    private boolean isFreshLocalText(ClipDescription description) {
        if (description == null || description.getTimestamp() < earliestClipTimestamp
                || !description.hasMimeType("text/*")) return false;
        PersistableBundle extras = description.getExtras();
        return extras == null || (!extras.getBoolean(ClipDescription.EXTRA_IS_SENSITIVE)
                && !extras.getBoolean(ClipDescription.EXTRA_IS_REMOTE_DEVICE));
    }

    private void settleBanner(String result) {
        readDeadline = 0;
        banner.setText(result);
        banner.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        bannerParams.flags |= WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE;
        windows.updateViewLayout(banner, bannerParams);
        handler.postDelayed(removeBanner, 1100);
    }

    private void clearBanner() {
        handler.removeCallbacks(readClipboard);
        handler.removeCallbacks(removeBanner);
        readDeadline = 0;
        TextView old = banner;
        banner = null;
        if (old != null && old.getParent() != null) windows.removeViewImmediate(old);
    }

    @Override public void onInterrupt() {
        xMenuId = -1;
        clearBanner();
    }

    @Override public boolean onUnbind(Intent intent) {
        setConnected(false);
        onInterrupt();
        return super.onUnbind(intent);
    }

    @Override public void onDestroy() {
        setConnected(false);
        clearBanner();
        super.onDestroy();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
