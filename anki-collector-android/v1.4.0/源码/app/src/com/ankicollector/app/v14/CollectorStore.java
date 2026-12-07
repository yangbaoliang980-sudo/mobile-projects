package com.ankicollector.app.v14;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;

public final class CollectorStore {
    public enum AddResult { ADDED, TAGGED_DUPLICATE, DUPLICATE, EMPTY, FAILED }

    public static final class Generation {
        public final String output;
        public final Set<String> entryIds;

        private Generation(String output, Set<String> entryIds) {
            this.output = output;
            this.entryIds = Collections.unmodifiableSet(entryIds);
        }
    }

    public static final class MoveResult {
        public final boolean saved;
        public final int moved;
        public final int duplicates;

        private MoveResult(boolean saved, int moved, int duplicates) {
            this.saved = saved;
            this.moved = moved;
            this.duplicates = duplicates;
        }
    }

    public static final class Entry {
        public final String id;
        public final String text;
        public final long createdAt;
        public final boolean carded;
        public final boolean duplicate;

        Entry(String id, String text, long createdAt, boolean carded, boolean duplicate) {
            this.id = id;
            this.text = text;
            this.createdAt = createdAt;
            this.carded = carded;
            this.duplicate = duplicate;
        }
    }

    private static final Object LOCK = new Object();
    private final SharedPreferences preferences;

    public CollectorStore(Context context) {
        preferences = context.getSharedPreferences("collector", Context.MODE_PRIVATE);
    }

    public List<Entry> entries(Category category) {
        synchronized (LOCK) {
            return readEntries(category);
        }
    }

    public AddResult add(Category category, String text) {
        String clean = cleanText(text);
        if (clean.isEmpty()) {
            return AddResult.EMPTY;
        }
        synchronized (LOCK) {
            List<Entry> entries = readEntries(category);
            boolean duplicate = containsText(category, entries, clean, null);
            if (duplicate && category != Category.WORD) return AddResult.DUPLICATE;
            entries.add(0, new Entry(UUID.randomUUID().toString(), clean, System.currentTimeMillis(),
                    false, duplicate));
            if (!writeEntries(category, entries)) return AddResult.FAILED;
            return duplicate ? AddResult.TAGGED_DUPLICATE : AddResult.ADDED;
        }
    }

    public AddResult edit(Category category, String id, String text, boolean carded) {
        String clean = cleanText(text);
        if (clean.isEmpty()) {
            return AddResult.EMPTY;
        }
        synchronized (LOCK) {
            List<Entry> entries = readEntries(category);
            for (int i = 0; i < entries.size(); i++) {
                Entry previous = entries.get(i);
                if (!previous.id.equals(id)) continue;
                boolean textChanged = !previous.text.equals(clean);
                if (!textChanged && previous.carded == carded) return AddResult.ADDED;

                boolean duplicate = previous.duplicate;
                if (textChanged) {
                    boolean matchesAnother = containsText(category, entries, clean, id);
                    if (matchesAnother && category != Category.WORD) return AddResult.DUPLICATE;
                    duplicate = matchesAnother;
                }
                entries.set(i, new Entry(id, clean, previous.createdAt, carded, duplicate));
                if (!writeEntries(category, entries)) return AddResult.FAILED;
                return textChanged && duplicate ? AddResult.TAGGED_DUPLICATE : AddResult.ADDED;
            }
            return AddResult.FAILED;
        }
    }

    private boolean containsText(Category category, List<Entry> entries, String text, String excludedId) {
        boolean ignoreCase = category == Category.WORD;
        String key = ignoreCase ? text.toLowerCase(Locale.ROOT) : text;
        for (Entry entry : entries) {
            if (entry.id.equals(excludedId)) continue;
            String existing = ignoreCase ? cleanText(entry.text).toLowerCase(Locale.ROOT) : entry.text;
            if (existing.equals(key)) return true;
        }
        return false;
    }

    /** Returns the number of changed entries, or -1 if the change could not be saved. */
    public int setCarded(Category category, Set<String> ids, boolean carded) {
        if (ids.isEmpty()) return 0;
        synchronized (LOCK) {
            List<Entry> entries = readEntries(category);
            int changed = 0;
            for (int i = 0; i < entries.size(); i++) {
                Entry entry = entries.get(i);
                if (ids.contains(entry.id) && entry.carded != carded) {
                    entries.set(i, new Entry(entry.id, entry.text, entry.createdAt, carded, entry.duplicate));
                    changed++;
                }
            }
            return changed == 0 || writeEntries(category, entries) ? changed : -1;
        }
    }

    public boolean remove(Category category, String id) {
        return remove(category, Collections.singleton(id)) > 0;
    }

    /** Returns the deleted count, or -1 if the updated list could not be saved. */
    public int remove(Category category, Set<String> ids) {
        if (ids.isEmpty()) return 0;
        synchronized (LOCK) {
            List<Entry> entries = readEntries(category);
            int originalCount = entries.size();
            if (!entries.removeIf(entry -> ids.contains(entry.id))) return 0;
            return writeEntries(category, entries) ? originalCount - entries.size() : -1;
        }
    }

    public MoveResult move(Category source, Category target, Set<String> ids) {
        if (source == target || ids.isEmpty()) return new MoveResult(true, 0, 0);
        synchronized (LOCK) {
            List<Entry> targetEntries = readEntries(target);
            Set<String> targetTexts = new HashSet<>();
            for (Entry entry : targetEntries) targetTexts.add(entry.text);

            List<Entry> remaining = new ArrayList<>();
            List<Entry> moved = new ArrayList<>();
            int duplicates = 0;
            for (Entry entry : readEntries(source)) {
                if (!ids.contains(entry.id)) {
                    remaining.add(entry);
                } else if (targetTexts.add(entry.text)) {
                    moved.add(entry);
                } else {
                    remaining.add(entry);
                    duplicates++;
                }
            }
            if (moved.isEmpty()) return new MoveResult(true, 0, duplicates);

            targetEntries.addAll(0, moved);
            String sourceData = encodeEntries(remaining);
            String targetData = encodeEntries(targetEntries);
            if (sourceData == null || targetData == null) return new MoveResult(false, 0, 0);

            String sourceKey = source.name() + ".entries";
            String targetKey = target.name() + ".entries";
            String oldSource = readString(sourceKey, null);
            String oldTarget = readString(targetKey, null);
            boolean saved = preferences.edit().putString(sourceKey, sourceData)
                    .putString(targetKey, targetData).commit();
            if (!saved) {
                preferences.edit().putString(sourceKey, oldSource).putString(targetKey, oldTarget).apply();
                return new MoveResult(false, 0, 0);
            }
            return new MoveResult(true, moved.size(), duplicates);
        }
    }

    public String prompt(Category category) {
        synchronized (LOCK) {
            String custom = readString(category.name() + ".prompt", "");
            return readCustomSelection(category) && !custom.isEmpty() ? custom : category.defaultPrompt;
        }
    }

    public String customPrompt(Category category) {
        synchronized (LOCK) {
            return readString(category.name() + ".prompt", "");
        }
    }

    public boolean usesCustomPrompt(Category category) {
        synchronized (LOCK) {
            return readCustomSelection(category) && !readString(category.name() + ".prompt", "").isEmpty();
        }
    }

    public boolean savePrompt(Category category, boolean useCustom, String customText) {
        synchronized (LOCK) {
            String textKey = category.name() + ".prompt";
            String modeKey = category.name() + ".useCustom";
            String oldText = readString(textKey, null);
            boolean oldMode = readCustomSelection(category);
            String updatedText = customText == null ? oldText : cleanText(customText);
            if (useCustom && (updatedText == null || updatedText.isEmpty())) {
                return false;
            }
            boolean saved = preferences.edit().putString(textKey, updatedText).putBoolean(modeKey, useCustom).commit();
            if (!saved) {
                preferences.edit().putString(textKey, oldText).putBoolean(modeKey, oldMode).apply();
            }
            return saved;
        }
    }

    /** A null selection includes all uncarded entries in the category. */
    public Generation generate(Category category, Set<String> selectedIds) {
        synchronized (LOCK) {
            List<Entry> entries = readEntries(category);
            entries.removeIf(entry -> entry.carded
                    || (selectedIds != null && !selectedIds.contains(entry.id)));
            Set<String> entryIds = new HashSet<>();
            for (Entry entry : entries) entryIds.add(entry.id);
            return new Generation(formatGenerated(category, entries), entryIds);
        }
    }

    private String formatGenerated(Category category, List<Entry> entries) {
        if (entries.isEmpty()) return "";
        StringBuilder output = new StringBuilder(prompt(category));
        output.append("\n\n").append(category.label).append("待办（").append(entries.size()).append(" 条）");
        for (int i = 0; i < entries.size(); i++) {
            output.append("\n\n").append(i + 1).append(". ").append(entries.get(i).text);
        }
        return output.toString();
    }

    private boolean readCustomSelection(Category category) {
        try {
            return preferences.getBoolean(category.name() + ".useCustom", false);
        } catch (ClassCastException ignored) {
            return false;
        }
    }

    private String readString(String key, String fallback) {
        try {
            return preferences.getString(key, fallback);
        } catch (ClassCastException ignored) {
            return fallback;
        }
    }

    private List<Entry> readEntries(Category category) {
        List<Entry> entries = new ArrayList<>();
        JSONArray stored;
        try {
            stored = new JSONArray(readString(category.name() + ".entries", "[]"));
        } catch (JSONException ignored) {
            return entries;
        }
        for (int i = 0; i < stored.length(); i++) {
            JSONObject item = stored.optJSONObject(i);
            if (item == null) {
                continue;
            }
            Object id = item.opt("id");
            Object text = item.opt("text");
            if (id instanceof String && !((String) id).isEmpty()
                    && text instanceof String && !cleanText((String) text).isEmpty()) {
                entries.add(new Entry((String) id, (String) text, item.optLong("createdAt", 0),
                        item.optBoolean("carded", false), item.optBoolean("duplicate", false)));
            }
        }
        return entries;
    }

    private boolean writeEntries(Category category, List<Entry> entries) {
        String data = encodeEntries(entries);
        if (data == null) return false;
        String key = category.name() + ".entries";
        String previous = readString(key, null);
        boolean saved = preferences.edit().putString(key, data).commit();
        if (!saved) {
            preferences.edit().putString(key, previous).apply();
        }
        return saved;
    }

    private String encodeEntries(List<Entry> entries) {
        JSONArray array = new JSONArray();
        for (Entry entry : entries) {
            JSONObject item = new JSONObject();
            try {
                item.put("id", entry.id);
                item.put("text", entry.text);
                item.put("createdAt", entry.createdAt);
                if (entry.carded) item.put("carded", true);
                if (entry.duplicate) item.put("duplicate", true);
            } catch (JSONException ignored) {
                return null;
            }
            array.put(item);
        }
        return array.toString();
    }

    private static String cleanText(String text) {
        if (text == null) {
            return "";
        }
        int start = 0;
        int end = text.length();
        while (start < end && isWhitespace(text.charAt(start))) {
            start++;
        }
        while (end > start && isWhitespace(text.charAt(end - 1))) {
            end--;
        }
        return text.substring(start, end).replace("\r\n", "\n").replace('\r', '\n');
    }

    private static boolean isWhitespace(char character) {
        return Character.isWhitespace(character) || Character.isSpaceChar(character);
    }
}
