'use strict';

const { setTimeout: wait } = require('node:timers/promises');

const videoPattern = /^https:\/\/www\.tiktok\.com\/@[A-Za-z0-9_.-]{1,128}\/(?:video|photo)\/([0-9]{10,25})\/?(?:[?#].*)?$/;
let currentPage;

async function playlistFromVideo(url) {
 const id = typeof url === 'string' && videoPattern.exec(url)?.[1];
 if (!id) return null;

 const { BrowserWindow, session } = require('electron');
 if (currentPage && !currentPage.isDestroyed()) currentPage.destroy();
 const isolated = session.fromPartition('shiying-collection-page', { cache: false });
 isolated.setPermissionRequestHandler((_contents, _permission, reply) => reply(false));
 isolated.setPermissionCheckHandler(() => false);
 const denyDownload = event => event.preventDefault();
 isolated.on('will-download', denyDownload);
 const page = new BrowserWindow({
  show: false, width: 900, height: 700,
  webPreferences: { session: isolated, sandbox: true, contextIsolation: true, nodeIntegration: false },
 });
 currentPage = page;

 try {
  const contents = page.webContents;
  contents.setAudioMuted(true);
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
  contents.on('will-navigate', event => event.preventDefault());
  contents.on('will-redirect', event => {
   if (event.isMainFrame && videoPattern.exec(event.url)?.[1] !== id) event.preventDefault();
  });
  void page.loadURL(url).catch(() => {});
  for (let attempt = 0; attempt < 24; attempt++) {
   await wait(650);
   if (page.isDestroyed()) return null;
   if (contents.isLoadingMainFrame() || videoPattern.exec(contents.getURL())?.[1] !== id) continue;
   const item = await contents.executeJavaScript(`
    (() => {
     const source = document.getElementById('__UNIVERSAL_DATA_FOR_REHYDRATION__');
     if (!source) return null;
     const item = JSON.parse(source.textContent).__DEFAULT_SCOPE__?.['webapp.video-detail']?.itemInfo?.itemStruct;
     if (!item) return null;
     return { id: String(item.id), playlist: String(item.playlistId || item.mixInfo?.mixId || '') };
    })()
   `).catch(() => null);
   if (item?.id === id && (item.playlist === '' || /^[0-9]{10,25}$/.test(item.playlist))) return item.playlist;
  }
  return null;
 } finally {
  if (!page.isDestroyed()) page.destroy();
  if (currentPage === page) currentPage = undefined;
  isolated.removeListener('will-download', denyDownload);
 }
}

module.exports = { playlistFromVideo };
