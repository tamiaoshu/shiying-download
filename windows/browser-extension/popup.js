'use strict';

const host = 'com.shiying.download.browser';
const sites = {'douyin.com': '抖音', 'tiktok.com': 'TikTok'};
const status = document.getElementById('status');
const sync = document.getElementById('sync');

async function contact(request) {
 try {
  return await chrome.runtime.sendNativeMessage(host, request);
 } catch (error) {
  const message = String(error?.message || '').toLowerCase();
  if (message.includes('not found') || message.includes('not registered')) {
   status.textContent = '浏览器找不到拾影组件。请打开 Windows 版拾影下载（2.1.9 或更新版本），在设置点对应站点的「同步」，再回到此网页。';
  } else if (message.includes('forbidden') || message.includes('blocked') || message.includes('denied')) {
   status.textContent = '浏览器拒绝连接拾影组件。请在浏览器扩展管理页查看「拾影下载」的错误详情。';
  } else {
   status.textContent = '拾影组件未能响应。请关闭并重新打开拾影下载，在设置重新发起同步。';
  }
  return null;
 }
}

async function initialize() {
 const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
 const url = tab?.url ? new URL(tab.url) : null;
 const domain = url?.protocol === 'https:' && Object.keys(sites).find(site =>
  url.hostname === site || url.hostname.endsWith('.' + site));
 if (!domain || tab.incognito) {
  status.textContent = '请在普通窗口打开抖音或 TikTok 后再点击扩展。';
  return;
 }
 const pending = await contact({action: 'prepare'});
 if (!pending) return;
 if (!pending.ok) {
  status.textContent = '请先在拾影下载设置中点击「同步' + sites[domain] + '」，再回到此网页。';
  return;
 }
 if (pending.domain !== domain) {
  status.textContent = '拾影当前等待同步' + sites[pending.domain] + '。请回到对应站点的网页，或在软件设置中重新发起。';
  return;
 }
 const origin = 'https://*.' + domain + '/*';
 status.textContent = '将当前浏览器中的' + sites[domain] + '登录同步给本机拾影下载。';
 sync.disabled = false;
 sync.onclick = async () => {
  sync.disabled = true;
  let granted = false;
  try {
   granted = await chrome.permissions.request({origins: [origin]});
   if (!granted) {
    status.textContent = '浏览器未授予网站权限。';
    return;
   }
   const stores = await chrome.cookies.getAllCookieStores();
   const store = stores.find(entry => entry.tabIds.includes(tab.id));
   if (!store) {
    status.textContent = '当前网页已关闭，请回到站点重新同步。';
    return;
   }
   const cookies = await chrome.cookies.getAll({storeId: store.id, url: 'https://www.' + domain + '/'});
   const scoped = cookies.filter(cookie => !cookie.partitionKey)
    .map(({name, value, domain, path, secure, expirationDate}) => ({name, value, domain, path, secure, expirationDate}));
   const result = await contact({action: 'sync', domain, token: pending.token, cookies: scoped});
   if (!result) return;
   status.textContent = result.ok ? '同步成功。回到拾影下载，重试合集或失败分集。' :
    result.reason === 'login' ? '当前网页没有有效登录。请在此浏览器登录后重试。' :
    '同步请求已失效，请回到拾影下载重新发起。';
  } catch {
   status.textContent = '同步失败，请回到拾影下载重新发起。';
  } finally {
   if (granted) await chrome.permissions.remove({origins: [origin]}).catch(() => {});
   sync.disabled = false;
  }
 };
}

initialize().catch(() => {
 status.textContent = '无法读取当前标签页。请在已登录的 Chrome 或 Edge 普通窗口打开对应网站后重试。';
});
