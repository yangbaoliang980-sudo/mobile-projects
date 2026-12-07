package com.ankicollector.app.v14;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class MainActivity extends Activity {
    private static final int CREAM = 0xfff6f3eb;
    private static final int PAPER = Color.WHITE;
    private static final int INK = 0xff202820;
    private static final int MUTED = 0xff55645a;
    private static final int GREEN = 0xff245744;
    private static final int GREEN_LIGHT = 0xffe4ece2;
    private static final int LINE = 0xffe2e5dc;
    private static final int AMBER = 0xfff2e8cf;
    private static final int DESTRUCTIVE = 0xffa03931;
    private static final int DESTRUCTIVE_LIGHT = 0xfff8e8e5;
    private static final int GUTTER = 22;

    private Category category = Category.WORD;
    private CollectorStore store;
    private final TextView[] tabs = new TextView[Category.values().length];
    private ScrollView queueScroll;
    private LinearLayout queue;
    private TextView promptMode;
    private TextView generate;
    private TextView xAuto;
    private final Runnable refreshXAuto = this::updateXAutoStatus;
    private boolean selecting;
    private final Set<String> selectedIds = new HashSet<>();
    private final Map<String, CheckBox> entryChecks = new HashMap<>();
    private LinearLayout selectionFooter;
    private TextView selectionCount;
    private TextView selectAll;
    private TextView moveSelection;
    private TextView deleteSelection;
    private TextView labelSelection;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (state != null) {
            category = Category.valueOf(state.getString("category", Category.WORD.name()));
            selecting = state.getBoolean("selecting");
            ArrayList<String> restoredIds = state.getStringArrayList("selectedIds");
            if (selecting && restoredIds != null) selectedIds.addAll(restoredIds);
        }
        store = new CollectorStore(this);
        Window window = getWindow();
        window.setStatusBarColor(CREAM);
        window.setNavigationBarColor(PAPER);
        window.getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        if (Build.VERSION.SDK_INT >= 29) window.setNavigationBarContrastEnforced(false);

        FrameLayout background = new FrameLayout(this);
        background.setBackgroundColor(CREAM);
        LinearLayout screen = column();
        int panelWidth = Math.min(getResources().getDisplayMetrics().widthPixels, dp(660));
        boolean compactHeight = getResources().getConfiguration().screenHeightDp < 480;
        if (compactHeight) {
            queueScroll = new ScrollView(this);
            queueScroll.setFillViewport(true);
            queueScroll.addView(screen, new ScrollView.LayoutParams(-1, -2));
            background.addView(queueScroll, new FrameLayout.LayoutParams(panelWidth, -1, Gravity.CENTER));
        } else {
            background.addView(screen, new FrameLayout.LayoutParams(panelWidth, -1, Gravity.CENTER));
        }
        setContentView(background);
        addHeader(screen);
        addQueue(screen, compactHeight);
        addFooter(screen);
    }

    @Override
    protected void onStart() {
        super.onStart();
        XCopyService.addConnectionListener(refreshXAuto);
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshQueue(false);
        updateXAutoStatus();
    }

    @Override
    protected void onStop() {
        XCopyService.removeConnectionListener(refreshXAuto);
        super.onStop();
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        state.putString("category", category.name());
        state.putBoolean("selecting", selecting);
        state.putStringArrayList("selectedIds", new ArrayList<>(selectedIds));
        super.onSaveInstanceState(state);
    }

    @Override
    public void onBackPressed() {
        if (selecting) {
            exitSelection();
        } else {
            super.onBackPressed();
        }
    }

    private void addHeader(LinearLayout screen) {
        LinearLayout header = column();
        pad(header, GUTTER, 12, GUTTER, 10);
        screen.addView(header, fill(-2));

        LinearLayout brandRow = row();
        header.addView(brandRow, fill(-2));
        NotebookMark mark = new NotebookMark(GREEN, GREEN_LIGHT);
        brandRow.addView(mark, new LinearLayout.LayoutParams(dp(37), dp(37)));
        TextView brand = text("Anki 采词", 15, GREEN, true);
        LinearLayout.LayoutParams brandParams = new LinearLayout.LayoutParams(0, -2, 1);
        brandParams.leftMargin = dp(10);
        brandRow.addView(brand, brandParams);

        TextView add = action("＋  添加", 14, GREEN, PAPER, 14);
        pad(add, 14, 0, 14, 0);
        add.setContentDescription("添加待办");
        add.setOnClickListener(view -> startActivity(new Intent(this, CaptureActivity.class)
                .putExtra(CaptureActivity.EXTRA_CATEGORY, category.name())));
        brandRow.addView(add, new LinearLayout.LayoutParams(-2, dp(48)));

        LinearLayout titleRow = row();
        header.addView(titleRow, spaced(-2, 8));
        TextView title = text("待办词库", 35, INK, true);
        if (Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
        titleRow.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        xAuto = action("X 自动采词", 13, GREEN, GREEN_LIGHT, 12);
        pad(xAuto, 12, 0, 12, 0);
        xAuto.setOnClickListener(view -> showXAutoSettings());
        titleRow.addView(xAuto, new LinearLayout.LayoutParams(-2, dp(48)));

        LinearLayout categoryRow = row();
        categoryRow.setBaselineAligned(false);
        categoryRow.setBackground(round(0xffebece3, 16, 0));
        pad(categoryRow, 4, 4, 4, 4);
        header.addView(categoryRow, spaced(-2, 17));
        for (Category tab : Category.values()) {
            TextView label = action(tab.label, 14, GREEN, Color.TRANSPARENT, 12);
            label.setSingleLine();
            tabs[tab.ordinal()] = label;
            categoryRow.addView(label, new LinearLayout.LayoutParams(0, dp(48), 1));
            label.setOnClickListener(view -> {
                if (category != tab) {
                    category = tab;
                    selecting = false;
                    selectedIds.clear();
                    refreshQueue(true);
                }
            });
        }
    }

    private void updateXAutoStatus() {
        switch (XCopyService.status(this)) {
            case CONNECTED: xAuto.setText("X 自动采词 · 开"); break;
            case WAITING: xAuto.setText("X 自动采词 · 待连接"); break;
            default: xAuto.setText("X 自动采词 · 关"); break;
        }
    }

    private void showXAutoSettings() {
        String statusMessage;
        switch (XCopyService.status(this)) {
            case CONNECTED:
                statusMessage = "采词服务已连接。";
                break;
            case WAITING:
                statusMessage = "系统开关已开启，采词服务正在等待连接。若一直未连接，请在系统设置里关闭后再打开本服务。";
                break;
            default:
                statusMessage = "采词服务已关闭。请在无障碍设置里进入「" + getString(R.string.x_auto_name)
                        + "」，打开页面顶部的「使用」开关。";
                break;
        }
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("X 自动采词")
                .setMessage(statusMessage
                        + "\n\n在 X 长按选中文字并点「复制」，文字会存入本机单词待办。"
                        + "\n\n小米或红米手机可在应用信息里将本应用的「省电策略」设为「无限制」。"
                        + "若在最近任务上划清理应用后失效，请回到无障碍设置重新开启服务。")
                .setNegativeButton("关闭弹窗", null)
                .setNeutralButton("应用信息", (ignored, which) -> startActivity(
                        new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName()))))
                .setPositiveButton("打开无障碍设置", (ignored, which) ->
                        startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)))
                .create();
        showDialog(dialog);
    }

    private void addQueue(LinearLayout screen, boolean compactHeight) {
        queue = column();
        pad(queue, GUTTER, 10, GUTTER, 18);
        if (compactHeight) {
            screen.addView(queue, fill(-2));
        } else {
            queueScroll = new ScrollView(this);
            queueScroll.setVerticalScrollBarEnabled(false);
            queueScroll.setClipToPadding(false);
            screen.addView(queueScroll, new LinearLayout.LayoutParams(-1, 0, 1));
            queueScroll.addView(queue, new ScrollView.LayoutParams(-1, -2));
        }
    }

    private void addFooter(LinearLayout screen) {
        LinearLayout footer = column();
        footer.setBackground(round(PAPER, 20, LINE));
        pad(footer, 15, 6, 15, 14);
        LinearLayout.LayoutParams footerParams = fill(-2);
        footerParams.setMargins(dp(GUTTER), dp(5), dp(GUTTER), dp(12));
        screen.addView(footer, footerParams);

        LinearLayout settings = row();
        settings.setBackground(touch(round(PAPER, 12, 0), 0x18245744));
        settings.setFocusable(true);
        settings.setOnClickListener(view -> showPromptSettings());
        pad(settings, 2, 0, 2, 0);
        footer.addView(settings, new LinearLayout.LayoutParams(-1, dp(48)));

        TextView title = text("生成提示词", 14, INK, true);
        settings.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        promptMode = text("", 13, MUTED, false);
        settings.addView(promptMode, new LinearLayout.LayoutParams(-2, -2));

        selectionFooter = column();
        footer.addView(selectionFooter, fill(-2));
        LinearLayout controls = row();
        selectionFooter.addView(controls, fill(-2));
        selectionCount = text("", 14, INK, true);
        controls.addView(selectionCount, new LinearLayout.LayoutParams(0, -2, 1));
        selectAll = action("全选", 14, GREEN, PAPER, 10);
        pad(selectAll, 9, 0, 9, 0);
        selectAll.setOnClickListener(view -> toggleSelectAll());
        controls.addView(selectAll, new LinearLayout.LayoutParams(-2, dp(48)));
        TextView exit = action("退出多选", 14, MUTED, PAPER, 10);
        pad(exit, 9, 0, 9, 0);
        exit.setOnClickListener(view -> exitSelection());
        controls.addView(exit, new LinearLayout.LayoutParams(-2, dp(48)));
        LinearLayout actions = row();
        selectionFooter.addView(actions, spaced(-2, 3));
        moveSelection = action("移至分类", 14, GREEN, GREEN_LIGHT, 13);
        moveSelection.setOnClickListener(view -> showMoveChoices());
        actions.addView(moveSelection, new LinearLayout.LayoutParams(0, dp(51), 1));
        labelSelection = action("制卡状态", 14, GREEN, GREEN_LIGHT, 13);
        labelSelection.setOnClickListener(view -> showCardedChoices());
        LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(0, dp(51), 1);
        labelParams.setMarginStart(dp(8));
        actions.addView(labelSelection, labelParams);
        deleteSelection = action("删除所选", 14, DESTRUCTIVE, DESTRUCTIVE_LIGHT, 13);
        deleteSelection.setOnClickListener(view -> showDeleteSelection());
        LinearLayout.LayoutParams deleteParams = new LinearLayout.LayoutParams(0, dp(51), 1);
        deleteParams.setMarginStart(dp(8));
        actions.addView(deleteSelection, deleteParams);

        generate = action("一键生成", 17, PAPER, GREEN, 13);
        generate.setOnClickListener(view -> showGenerated());
        footer.addView(generate, spaced(dp(51), 8));
    }

    private void refreshQueue(boolean resetScroll) {
        for (Category tab : Category.values()) {
            TextView label = tabs[tab.ordinal()];
            boolean selected = category == tab;
            label.setSelected(selected);
            label.setTextColor(selected ? PAPER : MUTED);
            label.setBackground(touch(round(selected ? GREEN : Color.TRANSPARENT, 12, 0),
                    selected ? 0x25ffffff : 0x18245744));
        }

        List<CollectorStore.Entry> entries = store.entries(category);
        entryChecks.clear();
        if (entries.isEmpty()) selecting = false;
        if (!selecting) selectedIds.clear();
        if (!selectedIds.isEmpty()) {
            Set<String> availableIds = new HashSet<>();
            for (CollectorStore.Entry entry : entries) availableIds.add(entry.id);
            selectedIds.retainAll(availableIds);
        }

        queue.removeAllViews();
        LinearLayout section = row();
        if (!entries.isEmpty()) section.setMinimumHeight(dp(48));
        TextView title = text(category.label + "待办", 21, INK, true);
        if (Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
        section.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        TextView count = text(entries.size() + " 条", 13, MUTED, true);
        count.setBackground(round(GREEN_LIGHT, 11, 0));
        pad(count, 10, 5, 10, 5);
        section.addView(count, new LinearLayout.LayoutParams(-2, -2));
        if (!entries.isEmpty() && !selecting) {
            TextView choose = action("多选", 14, GREEN, PAPER, 11);
            pad(choose, 12, 0, 12, 0);
            choose.setOnClickListener(view -> {
                selecting = true;
                refreshQueue(false);
            });
            LinearLayout.LayoutParams chooseParams = new LinearLayout.LayoutParams(-2, dp(48));
            chooseParams.leftMargin = dp(8);
            section.addView(choose, chooseParams);
        }
        queue.addView(section, fill(-2));

        if (entries.isEmpty()) {
            addEmptyState();
        } else {
            for (CollectorStore.Entry entry : entries) addEntry(entry);
        }
        if (resetScroll) queueScroll.scrollTo(0, 0);

        boolean custom = store.usesCustomPrompt(category);
        promptMode.setText((custom ? "自定义模板" : "默认模板") + "  ›");
        ((View) promptMode.getParent()).setContentDescription(category.label + "生成提示词，"
                + (custom ? "当前为自定义模板" : "当前为默认模板"));
        View promptSettings = (View) promptMode.getParent();
        promptSettings.setVisibility(selecting ? View.GONE : View.VISIBLE);
        generate.setText(selecting ? "生成所选" : "一键生成");
        selectionFooter.setVisibility(selecting ? View.VISIBLE : View.GONE);
        if (selecting) {
            updateSelectionControls();
        } else {
            setPrimaryEnabled(generate, !entries.isEmpty());
        }
    }

    private void addEmptyState() {
        LinearLayout empty = column();
        empty.setGravity(Gravity.CENTER_HORIZONTAL);
        empty.setBackground(round(PAPER, 20, LINE));
        pad(empty, 18, 22, 18, 22);
        queue.addView(empty, spaced(-2, 12));

        NotebookMark mark = new NotebookMark(GREEN, AMBER);
        empty.addView(mark, new LinearLayout.LayoutParams(dp(52), dp(52)));
        TextView title = text("还没有" + category.label + "待办", 17, INK, true);
        title.setGravity(Gravity.CENTER);
        empty.addView(title, spaced(-2, 11));
        TextView hint = text("长按选中文字，在菜单中选择\n「" + getString(R.string.capture_action)
                + "」。\n也可以分享文字，或点击「添加」粘贴。", 14, MUTED, false);
        hint.setGravity(Gravity.CENTER);
        hint.setLineSpacing(dp(3), 1);
        empty.addView(hint, spaced(-2, 7));
    }

    private void addEntry(CollectorStore.Entry entry) {
        Category current = category;
        String status = (entry.carded ? "，已制卡" : "") + (entry.duplicate ? "，已重复" : "");
        LinearLayout card = row();
        card.setMinimumHeight(dp(64));
        card.setBackground(touch(round(PAPER, 15, LINE), 0x18245744));
        pad(card, 15, 12, 16, 12);
        if (selecting) {
            CheckBox checkbox = new CheckBox(this);
            checkbox.setButtonTintList(ColorStateList.valueOf(GREEN));
            checkbox.setContentDescription("选择待办，" + entry.text + status);
            checkbox.setChecked(selectedIds.contains(entry.id));
            checkbox.setOnClickListener(view -> {
                if (checkbox.isChecked()) selectedIds.add(entry.id);
                else selectedIds.remove(entry.id);
                updateSelectionControls();
            });
            entryChecks.put(entry.id, checkbox);
            card.addView(checkbox, new LinearLayout.LayoutParams(dp(48), dp(48)));
            card.setOnClickListener(view -> checkbox.performClick());
        }
        TextView body = text(entry.text, 17, INK, current == Category.WORD);
        body.setMaxLines(5);
        body.setEllipsize(TextUtils.TruncateAt.END);
        body.setLineSpacing(dp(4), 1);
        LinearLayout content = column();
        card.addView(content, new LinearLayout.LayoutParams(0, -2, 1));
        content.addView(body, fill(-2));
        if (entry.carded || entry.duplicate) {
            LinearLayout labels = row();
            content.addView(labels, spaced(-2, 6));
            if (entry.carded) addEntryLabel(labels, "已制卡", GREEN, GREEN_LIGHT);
            if (entry.duplicate) addEntryLabel(labels, "已重复", 0xff735216, AMBER);
        }
        if (!selecting) {
            TextView chevron = text("›", 24, GREEN, false);
            LinearLayout.LayoutParams arrow = new LinearLayout.LayoutParams(-2, -2);
            arrow.leftMargin = dp(12);
            card.addView(chevron, arrow);
            card.setFocusable(true);
            card.setContentDescription("编辑" + current.label + "，" + entry.text + status);
            card.setOnClickListener(view -> editEntry(current, entry));
            card.setOnLongClickListener(view -> {
                selecting = true;
                selectedIds.add(entry.id);
                refreshQueue(false);
                return true;
            });
        }
        queue.addView(card, spaced(-2, 9));
    }

    private void addEntryLabel(LinearLayout labels, String value, int color, int background) {
        TextView label = text(value, 12, color, true);
        label.setBackground(round(background, 8, 0));
        pad(label, 7, 3, 7, 3);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        if (labels.getChildCount() > 0) params.setMarginStart(dp(6));
        labels.addView(label, params);
    }

    private void exitSelection() {
        selecting = false;
        selectedIds.clear();
        refreshQueue(false);
    }

    private void toggleSelectAll() {
        boolean select = selectedIds.size() < entryChecks.size();
        selectedIds.clear();
        if (select) selectedIds.addAll(entryChecks.keySet());
        for (CheckBox checkbox : entryChecks.values()) checkbox.setChecked(select);
        updateSelectionControls();
    }

    private void updateSelectionControls() {
        selectionCount.setText("已选 " + selectedIds.size() + " 条");
        selectAll.setText(selectedIds.size() == entryChecks.size() ? "取消全选" : "全选");
        boolean hasSelection = !selectedIds.isEmpty();
        setPrimaryEnabled(generate, hasSelection);
        float actionAlpha = hasSelection ? 1f : 0.55f;
        moveSelection.setEnabled(hasSelection);
        moveSelection.setAlpha(actionAlpha);
        labelSelection.setEnabled(hasSelection);
        labelSelection.setAlpha(actionAlpha);
        deleteSelection.setEnabled(hasSelection);
        deleteSelection.setAlpha(actionAlpha);
    }

    private void showCardedChoices() {
        Category current = category;
        Set<String> ids = new HashSet<>(selectedIds);
        if (ids.isEmpty()) return;
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("已选 " + ids.size() + " 条")
                .setItems(new String[]{"标记为已制卡", "解除已制卡"},
                        (ignored, which) -> changeCarded(current, ids, which == 0))
                .setNegativeButton("取消", null)
                .create();
        showDialog(dialog);
    }

    private boolean changeCarded(Category current, Set<String> ids, boolean carded) {
        int changed = store.setCarded(current, ids, carded);
        if (changed < 0) {
            toast("制卡状态保存失败，请重试");
            return false;
        }
        refreshQueue(false);
        toast(changed > 0 ? (carded ? "已标记 " : "已解除 ") + changed + " 条"
                : (carded ? "所选待办均已制卡" : "所选待办均为未制卡"));
        return true;
    }

    private void setPrimaryEnabled(TextView action, boolean enabled) {
        action.setEnabled(enabled);
        action.setTextColor(enabled ? PAPER : MUTED);
        action.setBackground(touch(round(enabled ? GREEN : GREEN_LIGHT, 13, 0), 0x25ffffff));
    }

    private void showMoveChoices() {
        Category source = category;
        Set<String> ids = new HashSet<>(selectedIds);
        if (ids.isEmpty()) return;

        List<Category> targets = new ArrayList<>();
        List<String> labels = new ArrayList<>();
        for (Category target : Category.values()) {
            if (target != source) {
                targets.add(target);
                labels.add(target.label);
            }
        }
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("将 " + ids.size() + " 条待办移至")
                .setItems(labels.toArray(new String[0]), (ignored, which) ->
                        moveEntries(source, targets.get(which), ids))
                .setNegativeButton("取消", null)
                .create();
        showDialog(dialog);
    }

    private void moveEntries(Category source, Category target, Set<String> ids) {
        CollectorStore.MoveResult result = store.move(source, target, ids);
        if (!result.saved) {
            toast("移动失败，请重试");
            return;
        }
        refreshQueue(false);
        if (result.duplicates > 0) {
            String skipped = result.duplicates + " 条目标已有，已留在原分类";
            toast(result.moved > 0 ? "已移至" + target.label + " " + result.moved + " 条，" + skipped : skipped);
        } else if (result.moved > 0) {
            toast("已移至" + target.label + " " + result.moved + " 条");
        } else {
            toast("所选待办已更新");
        }
    }

    private void showDeleteSelection() {
        Category current = category;
        Set<String> ids = new HashSet<>(selectedIds);
        if (ids.isEmpty()) return;

        AlertDialog confirmation = new AlertDialog.Builder(this)
                .setTitle("删除选中的 " + ids.size() + " 条" + current.label + "待办？")
                .setNegativeButton("取消", null)
                .setPositiveButton("删除", (ignored, which) -> {
                    int removed = store.remove(current, ids);
                    if (removed < 0) {
                        toast("删除失败，请重试");
                        return;
                    }
                    refreshQueue(false);
                    toast(removed > 0 ? "已删除 " + removed + " 条待办" : "所选待办已更新");
                })
                .create();
        showDialog(confirmation);
        confirmation.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(DESTRUCTIVE);
    }

    private void editEntry(Category current, CollectorStore.Entry entry) {
        LinearLayout body = dialogBody();
        EditText edit = input(entry.text);
        body.addView(edit, fill(-2));
        CheckBox carded = cardedOption("已制卡", entry.carded);
        body.addView(carded, spaced(-2, 8));
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("编辑" + current.label)
                .setView(scrolled(body))
                .setPositiveButton("保存", null)
                .setNegativeButton("取消", null)
                .setNeutralButton("删除", null)
                .create();
        showDialog(dialog);
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setTextColor(DESTRUCTIVE);
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(view -> {
            AlertDialog confirmation = new AlertDialog.Builder(this)
                    .setTitle("删除这条待办？")
                    .setNegativeButton("取消", null)
                    .setPositiveButton("删除", (ignored, which) -> {
                        if (store.remove(current, entry.id)) {
                            dialog.dismiss();
                            refreshQueue(false);
                        } else {
                            toast("删除失败，请重试");
                        }
                    })
                    .create();
            showDialog(confirmation);
            confirmation.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(DESTRUCTIVE);
        });
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            switch (store.edit(current, entry.id, edit.getText().toString(), carded.isChecked())) {
                case TAGGED_DUPLICATE:
                    toast("已保存并标记为重复");
                    // Fall through to refresh the saved entry.
                case ADDED:
                    dialog.dismiss();
                    refreshQueue(false);
                    break;
                case DUPLICATE:
                    edit.setError("这条内容已在" + current.label + "待办中");
                    break;
                case EMPTY:
                    edit.setError("请输入文字");
                    break;
                default:
                    toast("保存失败，请重试");
            }
        });
    }

    private void showPromptSettings() {
        Category current = category;
        LinearLayout body = dialogBody();
        RadioGroup choices = new RadioGroup(this);
        choices.setOrientation(RadioGroup.VERTICAL);
        RadioButton standard = radio("默认提示词");
        RadioButton custom = radio("自定义提示词");
        choices.addView(standard, fill(-2));
        choices.addView(custom, fill(-2));
        body.addView(choices, fill(-2));

        TextView preview = text(current.defaultPrompt, 14, INK, false);
        preview.setLineSpacing(dp(4), 1);
        preview.setTextIsSelectable(true);
        preview.setBackground(round(GREEN_LIGHT, 12, 0));
        pad(preview, 13, 12, 13, 12);
        body.addView(preview, spaced(-2, 10));

        String savedPrompt = store.customPrompt(current);
        String initialEdit = savedPrompt.isEmpty() ? current.defaultPrompt : savedPrompt;
        EditText edit = input(initialEdit);
        edit.setHint("输入" + current.label + "提示词");
        edit.setContentDescription(current.label + "自定义提示词");
        body.addView(edit, spaced(-2, 10));
        choices.setOnCheckedChangeListener((group, checkedId) -> {
            boolean useCustom = checkedId == custom.getId();
            edit.setVisibility(useCustom ? View.VISIBLE : View.GONE);
            preview.setVisibility(useCustom ? View.GONE : View.VISIBLE);
        });
        choices.check(store.usesCustomPrompt(current) ? custom.getId() : standard.getId());

        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(current.label + "提示词")
                .setView(scrolled(body))
                .setPositiveButton("保存", null)
                .setNegativeButton("取消", null)
                .create();
        showDialog(dialog);
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            boolean useCustom = choices.getCheckedRadioButtonId() == custom.getId();
            String newPrompt = edit.getText().toString();
            if (useCustom && newPrompt.trim().isEmpty()) {
                edit.setError("请输入自定义提示词");
                return;
            }
            String draft = useCustom || !newPrompt.equals(initialEdit) ? newPrompt : null;
            if (!store.savePrompt(current, useCustom, draft)) {
                toast("保存失败，请重试");
                return;
            }
            dialog.dismiss();
            refreshQueue(false);
        });
    }

    private void showGenerated() {
        Category current = category;
        CollectorStore.Generation batch = store.generate(current, selecting ? selectedIds : null);
        String output = batch.output;
        if (output.isEmpty()) {
            refreshQueue(false);
            toast(selecting ? "所选待办均已制卡" : "当前分类没有未制卡的待办");
            return;
        }
        LinearLayout preview = column();
        CheckBox mark = cardedOption("将本次生成的 " + batch.entryIds.size() + " 条标记为已制卡", false);
        pad(mark, 16, 0, 16, 0);
        preview.addView(mark, fill(-2));
        LinearLayout body = dialogBody();
        TextView result = text(output, 15, INK, false);
        result.setLineSpacing(dp(4), 1);
        result.setTextIsSelectable(true);
        body.addView(result, fill(-2));
        preview.addView(scrolled(body), fill(-2));
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(current.label + "制卡提示词")
                .setView(preview)
                .setPositiveButton("复制全部", null)
                .setNegativeButton("关闭", null)
                .create();
        showDialog(dialog);
        TextView copy = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
        TextView close = dialog.getButton(AlertDialog.BUTTON_NEGATIVE);
        mark.setOnCheckedChangeListener((view, checked) -> {
            copy.setText(checked ? "复制并标记" : "复制全部");
            close.setText(checked ? "标记并关闭" : "关闭");
        });
        close.setOnClickListener(view -> {
            if (!mark.isChecked() || changeCarded(current, batch.entryIds, true)) dialog.dismiss();
        });
        copy.setOnClickListener(view -> {
            ClipboardManager clipboard = getSystemService(ClipboardManager.class);
            try {
                clipboard.setPrimaryClip(ClipData.newPlainText("Anki 制卡提示词", output));
            } catch (RuntimeException failure) {
                toast("复制失败，可长按生成结果手动复制");
                return;
            }
            if (mark.isChecked()) {
                if (!changeCarded(current, batch.entryIds, true)) return;
            } else if (Build.VERSION.SDK_INT < 33) {
                toast("已复制到剪贴板");
            }
            dialog.dismiss();
        });
    }

    private CheckBox cardedOption(String label, boolean checked) {
        CheckBox checkbox = new CheckBox(this);
        checkbox.setText(label);
        checkbox.setTextColor(INK);
        checkbox.setButtonTintList(ColorStateList.valueOf(GREEN));
        checkbox.setMinHeight(dp(48));
        checkbox.setChecked(checked);
        return checkbox;
    }

    private void showDialog(AlertDialog dialog) {
        dialog.show();
        dialog.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN
                | WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        TextView positive = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
        if (positive != null) positive.setTextColor(GREEN);
        TextView negative = dialog.getButton(AlertDialog.BUTTON_NEGATIVE);
        if (negative != null) negative.setTextColor(MUTED);
    }

    private LinearLayout dialogBody() {
        LinearLayout body = column();
        pad(body, 23, 14, 23, 12);
        body.setFocusableInTouchMode(true);
        body.requestFocus();
        return body;
    }

    private ScrollView scrolled(View body) {
        ScrollView scroll = new ScrollView(this);
        scroll.addView(body, new ScrollView.LayoutParams(-1, -2));
        return scroll;
    }

    private EditText input(String value) {
        EditText input = new EditText(this);
        input.setTextColor(INK);
        input.setHintTextColor(MUTED);
        input.setTextSize(15);
        input.setGravity(Gravity.TOP | Gravity.START);
        input.setMinLines(3);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE
                | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        input.setBackground(round(CREAM, 12, LINE));
        pad(input, 13, 12, 13, 12);
        input.setText(value);
        return input;
    }

    private RadioButton radio(String label) {
        RadioButton button = new RadioButton(this);
        button.setId(View.generateViewId());
        button.setText(label);
        button.setTextColor(INK);
        button.setTextSize(15);
        button.setMinHeight(dp(48));
        button.setButtonTintList(ColorStateList.valueOf(GREEN));
        return button;
    }

    private LinearLayout row() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.HORIZONTAL);
        layout.setGravity(Gravity.CENTER_VERTICAL);
        return layout;
    }

    private LinearLayout column() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        return layout;
    }

    private TextView text(String value, float size, int color, boolean bold) {
        TextView label = new TextView(this);
        label.setText(value);
        label.setTextSize(size);
        label.setTextColor(color);
        if (bold) label.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return label;
    }

    private TextView action(String value, float size, int color, int fill, int radius) {
        TextView label = text(value, size, color, true);
        label.setGravity(Gravity.CENTER);
        label.setFocusable(true);
        label.setBackground(touch(round(fill, radius, 0), 0x24245744));
        return label;
    }

    private GradientDrawable round(int fill, int radius, int stroke) {
        GradientDrawable background = new GradientDrawable();
        background.setColor(fill);
        background.setCornerRadius(dp(radius));
        if (stroke != 0) background.setStroke(dp(1), stroke);
        return background;
    }

    private RippleDrawable touch(GradientDrawable background, int color) {
        return new RippleDrawable(ColorStateList.valueOf(color), background, null);
    }

    private LinearLayout.LayoutParams fill(int height) {
        return new LinearLayout.LayoutParams(-1, height);
    }

    private LinearLayout.LayoutParams spaced(int height, int top) {
        LinearLayout.LayoutParams params = fill(height);
        params.topMargin = dp(top);
        return params;
    }

    private void pad(View view, int left, int top, int right, int bottom) {
        view.setPadding(dp(left), dp(top), dp(right), dp(bottom));
    }

    private int dp(float value) {
        return Math.round(getResources().getDisplayMetrics().density * value);
    }

    private void toast(String value) {
        Toast.makeText(this, value, Toast.LENGTH_SHORT).show();
    }

    private final class NotebookMark extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path bookmark = new Path();
        private final int ink;
        private final int paper;

        NotebookMark(int ink, int paper) {
            super(MainActivity.this);
            this.ink = ink;
            this.paper = paper;
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
            bookmark.moveTo(21, 10);
            bookmark.lineTo(21, 23);
            bookmark.lineTo(25, 20);
            bookmark.lineTo(29, 23);
            bookmark.lineTo(29, 10);
        }

        @Override
        protected void onDraw(Canvas canvas) {
            float scale = Math.min(getWidth(), getHeight()) / 42f;
            canvas.save();
            canvas.scale(scale, scale);
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(paper);
            canvas.drawRoundRect(0, 0, 42, 42, 12, 12, paint);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(1.7f);
            paint.setStrokeJoin(Paint.Join.ROUND);
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setColor(ink);
            canvas.drawRoundRect(11, 10, 31, 32, 2.5f, 2.5f, paint);
            canvas.drawLine(15.5f, 10.5f, 15.5f, 31.5f, paint);
            canvas.drawPath(bookmark, paint);
            canvas.restore();
        }
    }
}
