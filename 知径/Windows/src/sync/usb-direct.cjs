'use strict';

const http = require('node:http');
const { execFile } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const { promisify } = require('node:util');
const { privateIPv4 } = require('./protocol.js');

const exec = promisify(execFile);

function create(handlePhone) {
  const portable = path.resolve(__dirname, '../../PlatformTools/adb.exe');
  const adbPath = process.env.ZHIJING_ADB_EXE || (fs.existsSync(portable) ? portable : 'adb.exe');
  let bridge, phonePort, connecting;

  async function adb(...args) {
    try {
      const { stdout } = await exec(adbPath, ['-d', ...args], { timeout: 4000, windowsHide: true });
      return stdout.trim();
    } catch (error) {
      if (error.code === 'ENOENT') throw Error('找不到 Android Platform Tools。请按使用手册配置 adb.exe。');
      throw Error('USB 调试通道不可用。请保持数据线连接、解锁手机并授权这台电脑的 USB 调试。');
    }
  }

  async function connect() {
    const addresses = await adb('shell', 'ip', '-o', '-4', 'addr', 'show', 'scope', 'global');
    const candidates = [...addresses.matchAll(/^\d+:\s+(\S+)\s+inet\s+([\d.]+)\//gm)];
    const host = [/^(rndis|usb|ncm)\d+$/, /^wlan\d+$/]
      .map(pattern => candidates.find(([, name, address]) => pattern.test(name) && privateIPv4(address)))
      .find(Boolean)?.[2];
    if (!host) throw Error('手机缺少可用于配对的本机地址。请让手机连接 Wi-Fi 或打开 USB 网络共享。');

    if (!bridge) {
      const listener = http.createServer((request, response) => {
        if (request.method !== 'POST' || request.url !== '/v1/phone') {
          response.writeHead(404).end();
          return;
        }
        void handlePhone(request, response);
      });
      listener.requestTimeout = 20000;
      listener.headersTimeout = 8000;
      await new Promise((resolve, reject) => {
        listener.once('error', reject);
        listener.listen(0, '127.0.0.1', resolve);
      });
      bridge = listener;
    }

    const localPort = bridge.address().port;
    const routes = (await adb('reverse', '--list')).split(/\r?\n/).map(line => line.trim().split(/\s+/));
    if (!phonePort || !routes.some(fields => fields.at(-2) === `tcp:${phonePort}` && fields.at(-1) === `tcp:${localPort}`)) {
      const allocated = await adb('reverse', '--no-rebind', 'tcp:0', `tcp:${localPort}`);
      phonePort = Number(allocated);
      if (!/^\d+$/.test(allocated) || phonePort < 1 || phonePort > 65535) {
        phonePort = undefined;
        throw Error('手机未分配 USB 直连端口，请重新插拔数据线。');
      }
    }
    return { host, port: phonePort };
  }

  return {
    connect() {
      connecting ??= connect().finally(() => { connecting = undefined; });
      return connecting;
    },
    close() {
      if (!bridge) return;
      const localPort = bridge.address().port;
      bridge.close();
      if (phonePort) {
        void adb('reverse', '--list').then(routes => {
          if (routes.split(/\r?\n/).some(line => line.trim().endsWith(`tcp:${phonePort} tcp:${localPort}`))) {
            return adb('reverse', '--remove', `tcp:${phonePort}`);
          }
        }).catch(() => {});
      }
    },
  };
}

exports.create = create;
