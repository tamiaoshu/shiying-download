'use strict';

function shortDramaEpisode(row) {
 const native = row.platform === 'TikTok短剧' &&
  /^https:\/\/www\.tiktok\.com\/shortdrama\/episode\/(\d+)\/([1-9]\d*)\/?$/.exec(row.url);
 if (native) return { key: 'TikTok-' + native[1], number: Number(native[2]) };
 const publicEpisode = row.platform === 'DramaGo 短剧' &&
  /^https:\/\/dramago\.watch\/drama\/(\d+)\/ep-([1-9]\d*)\/?$/.exec(row.url);
 return publicEpisode ? { key: 'DramaGo-' + publicEpisode[1], number: Number(publicEpisode[2]) } : null;
}

function seriesTitle(rows, key) {
 return rows.find(row => row.seriesTitle)?.seriesTitle || key;
}

function groupDownloadRows(rows) {
 const groups = new Map();
 for (const row of rows) {
  const episode = shortDramaEpisode(row);
  if (!episode) continue;
  const group = groups.get(episode.key) || [];
  group.push(row);
  groups.set(episode.key, group);
 }
 const shown = new Set();
 const entries = [];
 for (const row of rows) {
  const key = shortDramaEpisode(row)?.key;
  const episodes = groups.get(key);
  if (!episodes || episodes.length < 2) {
   entries.push({ row });
  } else if (!shown.has(key)) {
   shown.add(key);
   entries.push({ key, episodes, title: seriesTitle(episodes, key) });
  }
 }
 return entries;
}

function orderedEpisodes(rows, key) {
 return rows.map(row => ({ row, episode: shortDramaEpisode(row) }))
  .filter(({ episode }) => episode?.key === key)
  .sort((a, b) => a.episode.number - b.episode.number)
  .map(({ row }) => row);
}

function seriesStatus(rows) {
 const counts = [0, 0, 0, 0, 0];
 for (const row of rows) {
  const index = row.active ? 1 : row.failed ? 3 : row.cancelled ? 4 : row.finished ? 0 : 2;
  counts[index]++;
 }
 const labels = ['已完成', '下载中', '等待', '失败', '已停止'];
 return counts.flatMap((count, index) => count ? [count + ' 集' + labels[index]] : []).join(' · ');
}

if (typeof module !== 'undefined') module.exports = { shortDramaEpisode, groupDownloadRows, orderedEpisodes, seriesStatus };
