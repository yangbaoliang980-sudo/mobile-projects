package com.ankicollector.app.v14;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.text.TextUtils;
import android.view.ActionMode;
import android.view.Gravity;
import android.view.Menu;
import android.view.MenuItem;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONException;

import java.io.IOException;
import java.util.EnumMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.regex.Pattern;

public final class CaptureActivity extends Activity {
    public static final String EXTRA_CATEGORY = "com.ankicollector.app.extra.CATEGORY";

    private static final int CREAM = 0xFFF6F3EB;
    private static final int PAPER = Color.WHITE;
    private static final int INK = 0xFF202820;
    private static final int GREEN = 0xFF245744;
    private static final int MUTED = 0xFF55645A;
    private static final int SOFT_GREEN = 0xFFE4ECE2;
    private static final int BORDER = 0xFFD5DED4;
    private static final int KEEP_SELECTION = 1;
    private static final Pattern WEB_LINK = Pattern.compile("(?:https?://|www\\.)\\S+", Pattern.CASE_INSENSITIVE);

    private enum XLinkState { NONE, LOADING, READY, FAILED }

    private final EnumMap<Category, Button> choices = new EnumMap<>(Category.class);
    private final ExecutorService xPostLoader = Executors.newSingleThreadExecutor();
    private CollectorStore store;
    private EditText editor;
    private Category category;
    private LinearLayout guidanceRow;
    private TextView guidance;
    private Button retry;
    private String baseGuidance;
    private String xPostUrl;
    private XLinkState xLinkState = XLinkState.NONE;
    private Future<?> pendingLoad;
    private int requestVersion;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        store = new CollectorStore(this);
        Intent intent = getIntent();
        String action = intent.getAction();
        boolean selectedText = Intent.ACTION_PROCESS_TEXT.equals(action);
        boolean sharedText = Intent.ACTION_SEND.equals(action);
        if (action != null && !selectedText && !sharedText) {
            finish();
            return;
        }

        String incoming = readText(intent, selectedText);
        boolean linkOnly = sharedText && WEB_LINK.matcher(incoming.trim()).matches();
        xPostUrl = sharedText ? XPostSource.canonicalUrl(incoming) : null;
        baseGuidance = selectedText ? "要添加整句，可在这里补全，或返回原文拖动选区。" : "";
        if (linkOnly && xPostUrl == null) {
            baseGuidance = "来源应用只分享了链接，可以在下方粘贴原文。";
        }
        category = sharedText ? Category.SENTENCE : Category.WORD;
        if (action == null) {
            String requested = intent.getStringExtra(EXTRA_CATEGORY);
            for (Category option : Category.values()) {
                if (option.name().equals(requested)) {
                    category = option;
                    break;
                }
            }
        }
        if (state != null) {
            category = Category.valueOf(state.getString("category", category.name()));
            incoming = state.getString("text", incoming);
            xPostUrl = state.getString("xPostUrl");
            xLinkState = XLinkState.valueOf(state.getString("xLinkState", XLinkState.NONE.name()));
        } else if (linkOnly) {
            incoming = "";
        }
        showSheet(incoming);
        if (xPostUrl != null && (xLinkState == XLinkState.NONE || xLinkState == XLinkState.LOADING)) {
            loadXPost();
        }
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if (editor != null) {
            state.putString("category", category.name());
            state.putString("text", editor.getText().toString());
            state.putString("xPostUrl", xPostUrl);
            state.putString("xLinkState", xLinkState.name());
        }
    }

    @Override protected void onDestroy() {
        cancelXLoad();
        xPostLoader.shutdownNow();
        super.onDestroy();
    }

    private String readText(Intent intent, boolean selectedText) {
        String key = selectedText ? Intent.EXTRA_PROCESS_TEXT : Intent.EXTRA_TEXT;
        CharSequence text = intent.getCharSequenceExtra(key);
        ClipData clip = intent.getClipData();
        if (TextUtils.isEmpty(text) && clip != null && clip.getItemCount() > 0) {
            text = clipText(clip.getItemAt(0));
        }
        if (TextUtils.isEmpty(text) && Intent.ACTION_SEND.equals(intent.getAction())) {
            Uri uri = intent.getData();
            if (uri != null) text = XPostSource.canonicalUrl(uri.toString());
        }
        return text == null ? "" : text.toString();
    }

    private CharSequence clipText(ClipData.Item item) {
        CharSequence text = item.getText();
        Uri uri = item.getUri();
        return TextUtils.isEmpty(text) && uri != null ? XPostSource.canonicalUrl(uri.toString()) : text;
    }

    private void showSheet(String incoming) {
        FrameLayout root = new FrameLayout(this);
        root.setFocusableInTouchMode(true);
        root.setOnClickListener(view -> finish());
        root.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);

        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((view, windowInsets) -> {
                android.graphics.Insets insets = windowInsets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                root.setPadding(insets.left, insets.top, insets.right, insets.bottom);
                return windowInsets;
            });
        }

        ScrollView scroll = new ScrollView(this);
        scroll.setBackground(surface(CREAM, 26, Color.TRANSPARENT));
        scroll.setVerticalScrollBarEnabled(false);
        scroll.setClickable(true);
        FrameLayout.LayoutParams sheetPosition = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        sheetPosition.setMargins(dp(8), dp(8), dp(8), dp(8));
        root.addView(scroll, sheetPosition);

        LinearLayout sheet = new LinearLayout(this);
        sheet.setOrientation(LinearLayout.VERTICAL);
        sheet.setPadding(dp(18), dp(16), dp(18), dp(18));
        scroll.addView(sheet, new ScrollView.LayoutParams(-1, -2));

        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = text("记录原文", 24, INK);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        if (Build.VERSION.SDK_INT >= 28) {
            title.setAccessibilityHeading(true);
        }
        titleRow.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        Button cancel = button("取消", 14);
        cancel.setTextColor(GREEN);
        cancel.setBackground(textButtonBackground());
        cancel.setOnClickListener(view -> finish());
        titleRow.addView(cancel, new LinearLayout.LayoutParams(dp(58), dp(48)));
        sheet.addView(titleRow, new LinearLayout.LayoutParams(-1, -2));

        guidanceRow = new LinearLayout(this);
        guidanceRow.setGravity(Gravity.CENTER_VERTICAL);
        guidance = text("", 13, MUTED);
        guidance.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        guidanceRow.addView(guidance, new LinearLayout.LayoutParams(0, -2, 1));
        retry = button("重试", 14);
        retry.setTextColor(GREEN);
        retry.setBackground(textButtonBackground());
        retry.setOnClickListener(view -> loadXPost());
        guidanceRow.addView(retry, new LinearLayout.LayoutParams(dp(58), dp(48)));
        sheet.addView(guidanceRow, spaced(0, 10));
        updateGuidance();

        editor = new EditText(this);
        editor.setId(View.generateViewId());
        editor.setTextColor(INK);
        editor.setHintTextColor(MUTED);
        editor.setTextSize(16);
        editor.setGravity(Gravity.TOP | Gravity.START);
        editor.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        editor.setMinLines(3);
        editor.setMaxLines(6);
        editor.setPadding(dp(14), dp(12), dp(14), dp(12));
        editor.setBackground(surface(PAPER, 14, BORDER));
        editor.setText(incoming);
        editor.setCustomSelectionActionModeCallback(new ActionMode.Callback() {
            @Override public boolean onCreateActionMode(ActionMode mode, Menu menu) {
                if (xLinkState == XLinkState.READY) {
                    menu.add(Menu.NONE, KEEP_SELECTION, 0, "只记选中")
                            .setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS);
                }
                return true;
            }

            @Override public boolean onPrepareActionMode(ActionMode mode, Menu menu) { return false; }

            @Override public boolean onActionItemClicked(ActionMode mode, MenuItem item) {
                if (item.getItemId() != KEEP_SELECTION) return false;
                int start = Math.min(editor.getSelectionStart(), editor.getSelectionEnd());
                int end = Math.max(editor.getSelectionStart(), editor.getSelectionEnd());
                if (start >= 0 && end > start) {
                    String selected = editor.getText().subSequence(start, end).toString();
                    mode.finish();
                    editor.setText(selected);
                    editor.setSelection(editor.length());
                }
                return true;
            }

            @Override public void onDestroyActionMode(ActionMode mode) {}
        });

        LinearLayout inputRow = new LinearLayout(this);
        inputRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView inputLabel = text("待办内容", 13, MUTED);
        inputLabel.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        inputLabel.setLabelFor(editor.getId());
        inputRow.addView(inputLabel, new LinearLayout.LayoutParams(0, -2, 1));
        Button paste = button("粘贴文字或链接", 13);
        paste.setTextColor(GREEN);
        paste.setBackground(textButtonBackground());
        paste.setPadding(dp(8), 0, dp(8), 0);
        paste.setOnClickListener(view -> paste());
        inputRow.addView(paste, new LinearLayout.LayoutParams(-2, dp(48)));
        sheet.addView(inputRow, spaced(0, 0));
        sheet.addView(editor, spaced(2, 12));

        TextView label = text("保存为", 13, MUTED);
        label.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        sheet.addView(label, spaced(0, 6));

        LinearLayout types = new LinearLayout(this);
        for (Category option : Category.values()) {
            Button choice = button(option.label, 14);
            LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(0, dp(48), 1);
            if (types.getChildCount() > 0) {
                size.setMarginStart(dp(6));
            }
            choices.put(option, choice);
            types.addView(choice, size);
            choice.setOnClickListener(view -> select(option));
        }
        sheet.addView(types, spaced(0, 14));
        select(category);

        Button save = button("添加到待办", 16);
        save.setTextColor(PAPER);
        save.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        save.setBackground(new RippleDrawable(ColorStateList.valueOf(0x36FFFFFF),
                surface(GREEN, 14, Color.TRANSPARENT), null));
        save.setOnClickListener(view -> save());
        sheet.addView(save, new LinearLayout.LayoutParams(-1, dp(50)));

        setContentView(root);
        root.requestFocus();
        root.requestApplyInsets();
    }

    private void select(Category selected) {
        category = selected;
        editor.setHint(selected.placeholder);
        for (Category option : choices.keySet()) {
            Button choice = choices.get(option);
            boolean active = option == selected;
            choice.setSelected(active);
            choice.setTextColor(active ? GREEN : MUTED);
            choice.setTypeface(Typeface.DEFAULT, active ? Typeface.BOLD : Typeface.NORMAL);
            choice.setBackground(new RippleDrawable(ColorStateList.valueOf(0x25245744),
                    surface(active ? SOFT_GREEN : PAPER, 12, active ? GREEN : BORDER), null));
        }
    }

    private void save() {
        CollectorStore.AddResult result = store.add(category, editor.getText().toString());
        switch (result) {
            case ADDED:
                Toast.makeText(this, "已添加到" + category.label + "待办", Toast.LENGTH_SHORT).show();
                finish();
                break;
            case TAGGED_DUPLICATE:
                Toast.makeText(this, "已添加并标记为重复", Toast.LENGTH_SHORT).show();
                finish();
                break;
            case DUPLICATE:
                Toast.makeText(this, "这条内容已在" + category.label + "待办中", Toast.LENGTH_SHORT).show();
                finish();
                break;
            case EMPTY:
                editor.setError("请输入要添加的内容");
                editor.requestFocus();
                break;
            case FAILED:
                Toast.makeText(this, "保存失败，请重试", Toast.LENGTH_SHORT).show();
                break;
        }
    }

    private void paste() {
        ClipboardManager clipboard = getSystemService(ClipboardManager.class);
        ClipData clip = clipboard == null ? null : clipboard.getPrimaryClip();
        CharSequence copied = clip == null || clip.getItemCount() == 0 ? null : clipText(clip.getItemAt(0));
        if (copied == null || copied.toString().trim().isEmpty()) {
            Toast.makeText(this, "剪贴板中没有文本", Toast.LENGTH_SHORT).show();
            return;
        }
        String xUrl = XPostSource.canonicalUrl(copied.toString());
        if (xUrl != null) {
            xPostUrl = xUrl;
            loadXPost();
            return;
        }
        cancelXLoad();
        xPostUrl = null;
        xLinkState = XLinkState.NONE;
        updateGuidance();
        editor.setText(copied.toString());
        editor.setSelection(editor.length());
    }

    private void loadXPost() {
        if (xPostUrl == null) return;
        cancelXLoad();
        int version = requestVersion;
        String url = xPostUrl;
        String draft = editor.getText().toString();
        xLinkState = XLinkState.LOADING;
        updateGuidance();
        pendingLoad = xPostLoader.submit(() -> {
            String result;
            try {
                result = XPostSource.fetchText(url);
            } catch (IOException | JSONException failure) {
                result = null;
            }
            String body = result;
            runOnUiThread(() -> applyXPost(version, draft, body));
        });
    }

    private void applyXPost(int version, String draft, String body) {
        if (version != requestVersion || isFinishing() || isDestroyed()) return;
        pendingLoad = null;
        if (body == null) {
            xLinkState = XLinkState.FAILED;
        } else if (!draft.contentEquals(editor.getText())) {
            xPostUrl = null;
            xLinkState = XLinkState.NONE;
        } else {
            editor.setText(body);
            editor.setSelection(0);
            editor.setError(null);
            xLinkState = XLinkState.READY;
        }
        updateGuidance();
    }

    private void cancelXLoad() {
        requestVersion++;
        if (pendingLoad != null) {
            pendingLoad.cancel(true);
            pendingLoad = null;
        }
    }

    private void updateGuidance() {
        String hint = baseGuidance;
        switch (xLinkState) {
            case LOADING:
                hint = "正在读取 X 的公开正文…";
                break;
            case READY:
                hint = "长按选词后点「只记选中」，或直接保存整句。";
                break;
            case FAILED:
                hint = "暂时没能读取 X 正文，可以重试或粘贴原文。";
                break;
            default:
                break;
        }
        guidance.setText(hint);
        retry.setVisibility(xLinkState == XLinkState.FAILED ? View.VISIBLE : View.GONE);
        guidanceRow.setVisibility(hint.isEmpty() ? View.GONE : View.VISIBLE);
    }

    private RippleDrawable textButtonBackground() {
        return new RippleDrawable(ColorStateList.valueOf(0x20245744),
                null, surface(PAPER, 16, Color.TRANSPARENT));
    }

    private TextView text(CharSequence value, int size, int color) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        return view;
    }

    private Button button(String label, int size) {
        Button view = new Button(this);
        view.setText(label);
        view.setAllCaps(false);
        view.setTextSize(size);
        view.setLetterSpacing(0);
        view.setMinimumWidth(0);
        view.setMinWidth(0);
        view.setPadding(0, 0, 0, 0);
        view.setStateListAnimator(null);
        return view;
    }

    private GradientDrawable surface(int color, int corner, int border) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(corner));
        if (border != Color.TRANSPARENT) {
            drawable.setStroke(dp(1), border);
        }
        return drawable;
    }

    private LinearLayout.LayoutParams spaced(int top, int bottom) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(0, dp(top), 0, dp(bottom));
        return params;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
