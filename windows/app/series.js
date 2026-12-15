'use strict';

function shortDramaEpisode(row) {
 if (row.dramaKey && Number.isInteger(Number(row.dramaNumber)) && Number(row.dramaNumber) > 0)
  return { key: row.dramaKey, number: Number(row.dramaNumber) };
 const native = row.platform === 'TikTok短剧' &&
  /^https:\/\/www\.tiktok\.com\/shortdrama\/episode\/(\d+)\/([1-9]\d*)\/?$/.exec(row.url);
 if (native) return { key: 'TikTok-' + native[1], number: Number(native[2]) };
 const netshort = row.platform === 'NetShort 短剧' &&
  /^https:\/\/netshort\.com\/episode\/x-(\d{15,20})-ep-([1-9]\d{0,3})$/.exec(row.url);
 if (netshort) return { key: 'NetShort-' + netshort[1], number: Number(netshort[2]) };
 const publicEpisode = row.platform === 'DramaGo 短剧' &&
  /^https:\/\/dramago\.watch\/drama\/(\d+)\/ep-([1-9]\d*)\/?$/.exec(row.url);
 return publicEpisode ? { key: 'DramaGo-' + publicEpisode[1], number: Number(publicEpisode[2]) } : null;
}

function supportsEpisodeRange(series) {
 return ['NetShort','DramaBox','GoodShort','ShortMax'].includes(series?.source);
}

function selectedSeriesLinks(series, range) {
 if (!series) return null;
 if (!supportsEpisodeRange(series) || !range.trim()) return series.links;
 const match = /^(\d+)(?:\s*[-–—至－]\s*(\d+))?$/.exec(range.trim());
 if (!match) return null;
 const first = Number(match[1]), last = Number(match[2] || match[1]);
 if (first < 1 || last < first || last > series.links.length) return null;
 return series.links.slice(first - 1, last);
}

function seriesTitle(rows, key) {
 return rows.find(row => row.seriesTitle)?.seriesTitle || key;
}

function groupedWork(row) {
 return row.collectionKey ? { key: row.collectionKey, number: row.collectionPosition ?? Number.MAX_SAFE_INTEGER } : shortDramaEpisode(row);
}

function seriesUnit(rows) {
 return rows[0]?.collectionKey ? '个作品' : '集';
}

// 旧版允许重复加入同一集。保留每次记录，集数只按分集编号统计。
function seriesCount(rows) {
 if (rows[0]?.collectionKey) return rows.length + ' 个作品';
 const count = new Set(rows.map(row => shortDramaEpisode(row)?.number)).size;
 return count + ' 集' + (count < rows.length ? '（' + rows.length + ' 条记录）' : '');
}

function groupDownloadRows(rows) {
 const groups = new Map();
 for (const row of rows) {
  const episode = groupedWork(row);
  if (!episode) continue;
  const group = groups.get(episode.key) || [];
  group.push(row);
  groups.set(episode.key, group);
 }
 const shown = new Set();
 const entries = [];
 for (const row of rows) {
  const key = groupedWork(row)?.key;
  const episodes = groups.get(key);
  if (!episodes || (episodes.length < 2 && !row.collectionKey)) {
   entries.push({ row });
  } else if (!shown.has(key)) {
   shown.add(key);
   entries.push({ key, episodes, title: seriesTitle(episodes, key) });
  }
 }
 return entries;
}

function orderedEpisodes(rows, key) {
 return rows.map(row => ({ row, episode: groupedWork(row) }))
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
 return counts.flatMap((count, index) => count ? [count + ' ' + seriesUnit(rows) + labels[index]] : []).join(' · ');
}

if (typeof module !== 'undefined') module.exports = { shortDramaEpisode, groupedWork, groupDownloadRows, orderedEpisodes, seriesStatus, seriesCount, selectedSeriesLinks };
