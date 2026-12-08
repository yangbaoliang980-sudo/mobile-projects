'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const windows = path.join(__dirname, '../知径-电脑离线版-恢复版.html');
const pages = [windows, process.env.ZHIJING_ANDROID_HTML].filter(Boolean);

for (const file of pages) {
  test(`${path.basename(file)} merges copied search sections and preserves distinct notes`, () => {
    const page = fs.readFileSync(file, 'utf8');
    const scripts = [...page.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(match => match[1]);
    const context = vm.createContext({
      ZhijingINPIndex: { project: markdown => ({ markdown, has: false }), fieldsOf: () => ({}) },
    });
    for (const marker of ['\nfunction searchDocuments(documents,options)', '\n  function searchTopics(results, documents, engine, options)']) {
      const script = scripts.find(source => source.includes(marker));
      assert.ok(script, `missing search module ${marker.trim()}`);
      vm.runInContext(script, context);
    }
    const { MuluEngine: engine, ZhijingSections: sections } = context;
    const title = '像素当量标定示例';
    const body = '使用统一的标定板测量，记录标定前后的偏差。';
    const sameChapter = `## 调试经验\n\n### 视觉\n\n#### ${title}\n\n${body}\n`;
    const short = { id: 'short', name: '短目录.md', content: sameChapter };
    const deep = { id: 'deep', name: '完整目录.md', content: `# 设备运行笔记\n\n${sameChapter}` };

    function search(docs, options = {}) {
      const filters = { query: title, level: 'all', includeChildren: true, scope: 'all', field: 'heading', ...options };
      return Array.from(sections.searchTopics(engine.searchDocuments(docs, filters), docs, engine, filters));
    }
    for (const options of [{}, { field: 'all' }, { scope: 'title', includeChildren: false }, { level: 4 }]) {
      for (const docs of [[short, deep], [deep, short]]) {
        const rows = search(docs, options);
        assert.equal(rows.length, 1);
        assert.equal(rows[0].documentId, deep.id);
        assert.equal(rows[0].path.join(' › '), `设备运行笔记 › 调试经验 › 视觉 › ${title}`);
      }
    }
    assert.equal(search([short, deep], { documentId: short.id })[0].documentId, short.id);

    const edited = { ...deep, content: deep.content.replace(body, '使用单独的校准点测量。') };
    assert.equal(search([short, edited]).length, 2, 'same title with different content');
    const unrelated = { ...deep, content: deep.content.replace('调试经验', '验收数据') };
    assert.equal(search([short, unrelated]).length, 2, 'independent directory hierarchies');
    const image = '\n![标定图](图片.png)\n';
    assert.equal(search([
      { ...short, content: short.content + image },
      { ...deep, content: deep.content + image },
    ]).length, 2, 'relative images may be different in the two notes');
  });
}
