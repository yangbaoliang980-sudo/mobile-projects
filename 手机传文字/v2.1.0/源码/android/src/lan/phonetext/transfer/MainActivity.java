package lan.phonetext.transfer;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputType;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final int CAMERA_PERMISSION = 21;
    private static final int SCAN = 22;
    private static final int MATCH = LinearLayout.LayoutParams.MATCH_PARENT;
    private static final int WRAP = LinearLayout.LayoutParams.WRAP_CONTENT;
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final ExecutorService inboxIo = Executors.newSingleThreadExecutor();
    private final Handler inboxHandler = new Handler(Looper.getMainLooper());
    private final Runnable inboxTick = this::pollInbox;

    private SharedPreferences prefs;
    private String address;
    private String computer;
    private String deviceId;
    private String receivedAddress;
    private TransferClient.Incoming latestReceived;
    private boolean busy;
    private boolean foreground;
    private boolean inboxInFlight;
    private boolean inboxHadError;
    private EditText input;
    private TextView pairTitle;
    private TextView pairDetail;
    private TextView byteCount;
    private TextView status;
    private TextView receivedStatus;
    private TextView receivedPreview;
    private Button scan;
    private Button manual;
    private Button send;
    private Button copyReceived;

    @Override protected void onCreate(Bundle savedState) {
        super.onCreate(savedState);
        prefs = getSharedPreferences("pairing", MODE_PRIVATE);
        address = PairingAddress.parse(prefs.getString("address", null));
        computer = prefs.getString("computer", "电脑");
        deviceId = prefs.getString("deviceId", null);
        if (deviceId == null) {
            deviceId = UUID.randomUUID().toString().replace("-", "");
            prefs.edit().putString("deviceId", deviceId).apply();
        }
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE |
                WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN);
        makeScreen();
        if (savedState != null) {
            String draft = savedState.getString("draft");
            if (draft != null) input.setText(draft);
            String receivedId = savedState.getString("receivedId");
            String receivedText = savedState.getString("receivedText");
            if (receivedId != null && receivedText != null) {
                receivedAddress = savedState.getString("receivedAddress");
                latestReceived = new TransferClient.Incoming(receivedId, receivedText);
                renderReceived();
            }
        } else {
            readSharedText(getIntent());
        }
        showStatus(address == null ? "配对后即可发送" : "单次最多发送 1 MB", Ui.MUTED);
        updatePairing();
        updateInput();
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        readSharedText(intent);
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if (input.length() <= 65536) state.putString("draft", input.getText().toString());
        if (latestReceived != null && latestReceived.text.length() <= 65536) {
            state.putString("receivedId", latestReceived.id);
            state.putString("receivedText", latestReceived.text);
            state.putString("receivedAddress", receivedAddress);
        }
    }

    @Override protected void onResume() {
        super.onResume();
        foreground = true;
        scheduleInbox(0);
    }

    @Override protected void onPause() {
        foreground = false;
        inboxHandler.removeCallbacks(inboxTick);
        super.onPause();
    }

    @Override protected void onDestroy() {
        io.shutdownNow();
        inboxIo.shutdownNow();
        super.onDestroy();
    }

    private void makeScreen() {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Ui.CANVAS);
        setContentView(root);
        Ui.fitSystemBars(this, root);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        root.addView(scroll, new FrameLayout.LayoutParams(MATCH, MATCH));

        LinearLayout content = Ui.column(this);
        content.setPadding(dp(20), dp(23), dp(20), dp(24));
        content.setFocusableInTouchMode(true);
        scroll.addView(content, new ScrollView.LayoutParams(MATCH, WRAP));
        content.requestFocus();

        LinearLayout heading = row();
        TextView mark = Ui.text(this, "↔", 27, Ui.WHITE, false);
        mark.setGravity(Gravity.CENTER);
        mark.setImportantForAccessibility(TextView.IMPORTANT_FOR_ACCESSIBILITY_NO);
        mark.setBackground(Ui.surface(this, Ui.GREEN, 13, 0));
        heading.addView(mark, new LinearLayout.LayoutParams(dp(46), dp(46)));
        LinearLayout titles = Ui.column(this);
        LinearLayout.LayoutParams titleSpace = new LinearLayout.LayoutParams(0, WRAP, 1);
        titleSpace.setMarginStart(dp(13));
        heading.addView(titles, titleSpace);
        titles.addView(Ui.text(this, "手机传文字", 23, Ui.INK, true));
        titles.addView(Ui.text(this, "在手机和电脑之间双向发送文字", 13, Ui.MUTED, false));
        add(content, heading, 0);

        LinearLayout connections = card();
        pairTitle = Ui.text(this, "配对电脑", 17, Ui.INK, true);
        pairDetail = Ui.text(this, "", 13, Ui.MUTED, false);
        connections.addView(pairTitle);
        add(connections, pairDetail, 4);
        LinearLayout pairingActions = row();
        scan = Ui.button(this, "扫码配对", true);
        manual = Ui.button(this, "输入地址", false);
        scan.setOnClickListener(view -> scanCode());
        manual.setOnClickListener(view -> showAddressDialog());
        addWeighted(pairingActions, scan, 1, 0);
        addWeighted(pairingActions, manual, 1, 8);
        add(connections, pairingActions, 12);
        add(content, connections, 19);

        LinearLayout editor = card();
        LinearLayout editorHeading = row();
        editorHeading.addView(Ui.text(this, "要发送的文字", 17, Ui.INK, true),
                new LinearLayout.LayoutParams(0, WRAP, 1));
        byteCount = Ui.text(this, "0 B", 12, Ui.MUTED, false);
        editorHeading.addView(byteCount);
        add(editor, editorHeading, 0);

        input = new EditText(this);
        input.setContentDescription("要发送的文字");
        input.setHint("粘贴或输入文字");
        input.setTextSize(16);
        input.setTextColor(Ui.INK);
        input.setHintTextColor(Ui.MUTED);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setGravity(Gravity.TOP | Gravity.START);
        input.setMinLines(5);
        input.setMaxLines(9);
        input.setVerticalScrollBarEnabled(true);
        input.setPadding(dp(12), dp(10), dp(12), dp(10));
        input.setBackground(Ui.surface(this, Ui.CANVAS, 11, Ui.EDGE));
        add(editor, input, 11);

        LinearLayout editActions = row();
        Button paste = Ui.button(this, "粘贴", false);
        paste.setOnClickListener(view -> pasteText());
        Button clear = Ui.button(this, "清空", false);
        clear.setOnClickListener(view -> {
            input.setText("");
            if (!busy) showStatus("已清空", Ui.MUTED);
        });
        addWeighted(editActions, paste, 1, 0);
        addWeighted(editActions, clear, 1, 8);
        add(editor, editActions, 10);

        send = Ui.button(this, "发送到电脑", true);
        send.setOnClickListener(view -> sendText());
        add(editor, send, 9);
        status = Ui.text(this, "", 13, Ui.MUTED, false);
        status.setAccessibilityLiveRegion(TextView.ACCESSIBILITY_LIVE_REGION_POLITE);
        add(editor, status, 8);
        add(content, editor, 13);
        add(content, makeInbox(), 13);

        input.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable text) {
                int length = updateInput();
                if (!busy) {
                    if (length > TransferClient.MAX_BYTES) showStatus("超过 1 MB，请分段发送。", Ui.ERROR);
                    else showStatus(address == null ? "配对后即可发送" : "单次最多发送 1 MB", Ui.MUTED);
                }
            }
        });
    }

    private LinearLayout makeInbox() {
        LinearLayout inbox = card();
        LinearLayout heading = row();
        heading.addView(Ui.text(this, "收到的文字", 17, Ui.INK, true), new LinearLayout.LayoutParams(0, WRAP, 1));
        copyReceived = Ui.button(this, "复制文字", false);
        copyReceived.setEnabled(false);
        copyReceived.setOnClickListener(view -> copyReceivedText());
        heading.addView(copyReceived, new LinearLayout.LayoutParams(WRAP, WRAP));
        add(inbox, heading, 0);

        receivedStatus = Ui.text(this, "配对后，在这里接收电脑发来的文字", 13, Ui.MUTED, false);
        receivedStatus.setAccessibilityLiveRegion(TextView.ACCESSIBILITY_LIVE_REGION_POLITE);
        add(inbox, receivedStatus, 4);
        receivedPreview = Ui.text(this, "", 16, Ui.INK, false);
        receivedPreview.setMaxLines(5);
        receivedPreview.setEllipsize(TextUtils.TruncateAt.END);
        receivedPreview.setPadding(dp(12), dp(10), dp(12), dp(10));
        receivedPreview.setBackground(Ui.surface(this, Ui.CANVAS, 11, Ui.EDGE));
        receivedPreview.setVisibility(android.view.View.GONE);
        add(inbox, receivedPreview, 10);
        return inbox;
    }

    private void scheduleInbox(long delay) {
        inboxHandler.removeCallbacks(inboxTick);
        if (foreground && address != null && !inboxInFlight) inboxHandler.postDelayed(inboxTick, delay);
    }

    private void pollInbox() {
        if (!foreground || address == null || inboxInFlight) return;
        String endpoint = address;
        String acknowledgment = endpoint.equals(receivedAddress) && latestReceived != null ? latestReceived.id : null;
        inboxInFlight = true;
        inboxIo.execute(() -> {
            try {
                TransferClient.Incoming message = TransferClient.pollInbox(endpoint, deviceId, Build.MODEL, acknowledgment);
                onScreen(() -> finishInboxPoll(endpoint, message, null));
            } catch (IOException error) {
                onScreen(() -> finishInboxPoll(endpoint, null, error));
            }
        });
    }

    private void finishInboxPoll(String endpoint, TransferClient.Incoming message, IOException error) {
        inboxInFlight = false;
        if (!foreground || !endpoint.equals(address)) {
            scheduleInbox(0);
            return;
        }

        if (error != null) {
            inboxHadError = true;
            int statusCode = error instanceof TransferClient.ReceiverError ? ((TransferClient.ReceiverError) error).status : 0;
            if (statusCode == 409)
                setReceivedStatus("电脑已绑定另一部手机。在电脑重置配对后可以切换。", Ui.ERROR);
            else if (statusCode == 404)
                setReceivedStatus("请确认电脑端已更新到 2.1.0，或重新扫码配对。", Ui.ERROR);
            else
                setReceivedStatus("正在等待电脑连接…", Ui.MUTED);
            scheduleInbox(3000);
            return;
        }

        boolean recovered = inboxHadError;
        inboxHadError = false;
        if (message != null && (latestReceived == null || !message.id.equals(latestReceived.id))) {
            latestReceived = message;
            receivedAddress = endpoint;
            renderReceived();
            scheduleInbox(150);
        } else {
            if (latestReceived == null) setReceivedStatus("等待电脑发送文字", Ui.MUTED);
            else if (recovered) setReceivedStatus("已收到电脑发来的文字", Ui.GREEN);
            scheduleInbox(1400);
        }
    }

    private void renderReceived() {
        String full = latestReceived.text;
        String preview = full.length() <= 4096 ? full : full.substring(0, full.offsetByCodePoints(0, 2000)) + "…";
        receivedPreview.setText(preview);
        receivedPreview.setVisibility(android.view.View.VISIBLE);
        copyReceived.setEnabled(true);
        setReceivedStatus("已收到电脑发来的文字", Ui.GREEN);
    }

    private void copyReceivedText() {
        if (latestReceived == null) return;
        ClipboardManager clipboard = getSystemService(ClipboardManager.class);
        if (clipboard == null) return;
        clipboard.setPrimaryClip(ClipData.newPlainText("手机传文字", latestReceived.text));
        setReceivedStatus("已复制到剪贴板", Ui.GREEN);
    }

    private void setReceivedStatus(String message, int color) {
        if (!message.contentEquals(receivedStatus.getText())) receivedStatus.setText(message);
        receivedStatus.setTextColor(color);
    }

    private void scanCode() {
        if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            startActivityForResult(new Intent(this, ScanActivity.class), SCAN);
        } else {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, CAMERA_PERMISSION);
        }
    }

    @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode != CAMERA_PERMISSION) return;
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) scanCode();
        else showStatus("扫码需要相机权限，也可以点「输入地址」。", Ui.ERROR);
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == SCAN && resultCode == RESULT_OK && data != null) pairWith(data.getStringExtra("address"));
    }

    private void showAddressDialog() {
        FrameLayout body = new FrameLayout(this);
        body.setPadding(dp(22), dp(4), dp(22), 0);
        EditText field = new EditText(this);
        field.setContentDescription("配对地址");
        field.setHint("http:// 开头的完整地址");
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        field.setSingleLine(true);
        body.addView(field, new FrameLayout.LayoutParams(MATCH, WRAP));

        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("输入配对地址")
                .setMessage("在电脑窗口点「复制地址」，或输入二维码下方的地址。")
                .setView(body)
                .setNegativeButton("取消", null)
                .setPositiveButton("连接", null)
                .create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            String candidate = PairingAddress.parse(field.getText().toString());
            if (candidate == null) {
                field.setError("请输入完整的局域网配对地址");
                return;
            }
            dialog.dismiss();
            pairWith(candidate);
        }));
        dialog.show();
    }

    private void pairWith(String candidate) {
        if (busy) return;
        String validated = PairingAddress.parse(candidate);
        if (validated == null) {
            showStatus("二维码无效，请扫描电脑接收端的二维码。", Ui.ERROR);
            return;
        }
        setBusy(true);
        showStatus("正在连接电脑…", Ui.MUTED);
        io.execute(() -> {
            try {
                String name = TransferClient.pair(validated);
                onScreen(() -> {
                    address = validated;
                    computer = name;
                    prefs.edit().putString("address", address).putString("computer", computer).apply();
                    setBusy(false);
                    updatePairing();
                    showStatus("配对成功，可以发送了。", Ui.GREEN);
                    scheduleInbox(0);
                });
            } catch (IOException error) {
                onScreen(() -> finishWithError(error));
            }
        });
    }

    private void sendText() {
        String draft = input.getText().toString();
        String destination = address;
        byte[] payload = draft.getBytes(StandardCharsets.UTF_8);
        if (busy || destination == null || draft.trim().isEmpty() || payload.length > TransferClient.MAX_BYTES) return;
        setBusy(true);
        showStatus("正在发送…", Ui.MUTED);
        io.execute(() -> {
            try {
                TransferClient.send(destination, payload);
                onScreen(() -> {
                    if (input.getText().toString().equals(draft)) input.setText("");
                    setBusy(false);
                    showStatus("已发送到电脑", Ui.GREEN);
                });
            } catch (IOException error) {
                onScreen(() -> finishWithError(error));
            }
        });
    }

    private void finishWithError(IOException error) {
        setBusy(false);
        int code = error instanceof TransferClient.ReceiverError ? ((TransferClient.ReceiverError) error).status : 0;
        if (code == 403 || code == 404 || code == 410) {
            showStatus("配对已失效，请扫描电脑上的当前二维码。", Ui.ERROR);
        } else if (code == 400 || code == 413) {
            showStatus("请检查文字内容，单次最多发送 1 MB。", Ui.ERROR);
        } else {
            showStatus("无法连接电脑。请确认接收端已打开、两台设备在同一局域网，再重试或重新扫码。", Ui.ERROR);
        }
    }

    private void pasteText() {
        ClipboardManager clipboard = getSystemService(ClipboardManager.class);
        ClipData clip = clipboard == null ? null : clipboard.getPrimaryClip();
        CharSequence text = clip == null || clip.getItemCount() == 0 ? null : clip.getItemAt(0).getText();
        if (text == null || text.length() == 0) {
            if (!busy) showStatus("剪贴板里没有文字。", Ui.MUTED);
            return;
        }
        int start = Math.max(0, input.getSelectionStart());
        int end = Math.max(0, input.getSelectionEnd());
        input.getText().replace(Math.min(start, end), Math.max(start, end), text);
    }

    private void readSharedText(Intent intent) {
        if (!Intent.ACTION_SEND.equals(intent.getAction())) return;
        CharSequence shared;
        try { shared = intent.getCharSequenceExtra(Intent.EXTRA_TEXT); }
        catch (RuntimeException invalidExtra) { return; }
        if (shared == null || shared.length() == 0) return;
        String draft = shared.toString();
        if (input.length() == 0 || draft.contentEquals(input.getText())) {
            input.setText(draft);
            input.setSelection(input.length());
        } else {
            new AlertDialog.Builder(this).setTitle("替换输入框里的文字？")
                    .setNegativeButton("保留原文", null)
                    .setPositiveButton("使用分享的文字", (dialog, which) -> {
                        input.setText(draft);
                        input.setSelection(input.length());
                    }).show();
        }
    }

    private void updatePairing() {
        boolean paired = address != null;
        pairTitle.setText(paired ? "已配对 · " + computer : "配对电脑");
        pairDetail.setText(paired ? "保持电脑接收端打开，手机和电脑连到同一局域网。" : "打开电脑接收端，两台设备连到同一局域网后扫码。");
        scan.setText(paired ? "重新扫码" : "扫码配对");
        Ui.styleButton(scan, !paired);
        updateInput();
    }

    private int updateInput() {
        String text = input.getText().toString();
        int bytes = text.getBytes(StandardCharsets.UTF_8).length;
        byteCount.setText(bytes < 1024 ? bytes + " B" : String.format(Locale.ROOT, "%.1f KB", bytes / 1024.0));
        byteCount.setTextColor(bytes > TransferClient.MAX_BYTES ? Ui.ERROR : Ui.MUTED);
        send.setEnabled(!busy && address != null && !text.trim().isEmpty() && bytes <= TransferClient.MAX_BYTES);
        return bytes;
    }

    private void setBusy(boolean value) {
        busy = value;
        scan.setEnabled(!busy);
        manual.setEnabled(!busy);
        updateInput();
    }

    private void onScreen(Runnable task) {
        runOnUiThread(() -> { if (!isFinishing() && !isDestroyed()) task.run(); });
    }

    private void showStatus(String message, int color) {
        status.setText(message);
        status.setTextColor(color);
    }

    private LinearLayout row() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.HORIZONTAL);
        layout.setGravity(Gravity.CENTER_VERTICAL);
        return layout;
    }

    private LinearLayout card() {
        LinearLayout layout = Ui.column(this);
        layout.setBackground(Ui.surface(this, Ui.WHITE, 17, Ui.EDGE));
        layout.setPadding(dp(16), dp(14), dp(16), dp(14));
        return layout;
    }

    private void add(LinearLayout parent, android.view.View child, int gap) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(MATCH, WRAP);
        params.topMargin = dp(gap);
        parent.addView(child, params);
    }

    private void addWeighted(LinearLayout parent, android.view.View child, int weight, int gap) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, WRAP, weight);
        params.setMarginStart(dp(gap));
        parent.addView(child, params);
    }

    private int dp(float amount) { return Ui.dp(this, amount); }
}
