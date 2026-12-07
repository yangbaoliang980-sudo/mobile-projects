package com.ankicollector.app.v14;

public enum Category {
    WORD("单词", "输入或粘贴单词",
            "请将下方待办单词整理成适合导入 Anki 的词汇卡。每个条目生成一张卡。\n" +
            "正面写单词原文。背面写常用词性、中文释义和一个自然例句，附例句的中文翻译。" +
            "有多个词义时优先选常用义。\n" +
            "输出两列 TSV，正面和背面用真实制表符分隔，每张卡占一行。" +
            "卡内换行用 <br>，省略表头和额外说明。"),
    GRAMMAR("语法", "输入或粘贴语法结构",
            "请将下方待办内容整理成适合导入 Anki 的语法卡。每个条目生成一张卡。\n" +
            "正面用一个简短问题或填空引出语法结构。背面用中文说明结构、用法和适用场景，" +
            "再给一个自然例句及其中文翻译。\n" +
            "输出两列 TSV，正面和背面用真实制表符分隔，每张卡占一行。" +
            "卡内换行用 <br>，省略表头和额外说明。"),
    PHRASE("短句", "输入或粘贴短语或短句",
            "请将下方待办短语和短句整理成适合导入 Anki 的表达卡。每个条目生成一张卡。\n" +
            "正面保留原表达。背面给自然的中文释义、适用语境或语气，再给一个使用该表达的例句及中文翻译。\n" +
            "输出两列 TSV，正面和背面用真实制表符分隔，每张卡占一行。" +
            "卡内换行用 <br>，省略表头和额外说明。"),
    SENTENCE("整句", "输入或粘贴完整句子",
            "请将下方待办原句整理成适合导入 Anki 的语境卡。每个条目生成一张卡。\n" +
            "正面保留完整原句。背面给通顺的中文翻译，简要解释一到两个值得记忆的词组或句型，" +
            "并保留原句的语气。\n" +
            "输出两列 TSV，正面和背面用真实制表符分隔，每张卡占一行。" +
            "卡内换行用 <br>，省略表头和额外说明。");

    public final String label;
    public final String placeholder;
    public final String defaultPrompt;

    Category(String label, String placeholder, String defaultPrompt) {
        this.label = label;
        this.placeholder = placeholder;
        this.defaultPrompt = defaultPrompt;
    }
}
