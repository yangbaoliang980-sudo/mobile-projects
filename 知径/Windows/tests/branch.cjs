'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');
const path = require('node:path');

for (const file of [path.join(__dirname, '../知径-电脑离线版-恢复版.html'), process.env.ZHIJING_ANDROID_HTML].filter(Boolean)) {
  const page = fs.readFileSync(file, 'utf8');
  const scripts = [...page.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(m => m[1]);
  const ctx = vm.createContext({ZhijingINPIndex:{project: markdown => ({markdown}), fieldsOf: () => ({})}});
  for (const marker of ['\nfunction searchDocuments(documents,options)', 'function insertBranch(']) {
    vm.runInContext(scripts.find(s => s.includes(marker)), ctx);
  }
  function insert(content, index, group = null, body = '内容') {
    const doc = {content, id:'test'};
    const parent = ctx.MuluEngine.parseMarkdown(content, doc.id)[index];
    return ctx.ZhijingSections.insertBranch(doc, parent, group, '新增', body, ctx.MuluEngine);
  }
  test(path.basename(file) + ' · 同名父标题、嵌套分支、围栏与换行', () => {
    for (const nl of ['\n', '\r\n','\r']) {
      const start = ['### 同名','原文','### 同名','#### 旧标题','##### 子项','~~~','### 示例','~~~','正文',''].join(nl);
      const tail = '## 下一章' + nl + '保留';
      const result = insert(start + tail, 1);
      assert.equal(result.content, start + ['', '#### 新增','','内容','',''].join(nl) + tail);
      assert.equal(result.leaf.level,4);
    }
  });
  test(path.basename(file) + ' · 分组、文件末尾与层级限制', () => {
    const result = insert('### 甲\n#### 乙', 0, '分组');
    assert.equal(result.content, '### 甲\n#### 乙\n\n#### 分组\n\n##### 新增\n\n内容');
    assert.deepEqual([...result.leaf.path], ['甲','分组','新增']);
    assert.equal(insert('##### 甲\n',0).leaf.level,6);
    assert.throws(() => insert('###### 甲',0));
    assert.throws(() => insert('##### 甲',0,'分组'));
    assert.throws(() => insert('### 甲\n### 乙',0,null,'### 越界'));
    assert.throws(() => insert('### 甲\n### 乙',0,null,'~~~'));
    assert.throws(() => insert('### 甲\n~~~',0));
    assert.equal(insert('主标题\n===\n\n正文',0).leaf.level,2);
  });
}
