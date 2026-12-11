const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../app/index.html'),'utf8');
const {groupDownloadRows,orderedEpisodes,seriesStatus}=require('../app/series.js');
test('图标引用与操作控件不共享编号',()=>{
 const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
 assert.equal(new Set(ids).size,ids.length,'重复编号会使任务列表或按钮指向SVG图标');
 for(const ref of html.matchAll(/href="#([^"]+)"/g))assert(ids.includes(ref[1]),ref[1]);
 for(const control of ['search','paste','pause','folder','settings'])assert(html.includes('id="'+control+'"'));
});
test('同剧归成一行，点开按集号排序并保留已有任务状态',()=>{
 const native=(number,state={})=>({
  url:'https://www.tiktok.com/shortdrama/episode/123/'+number,
  platform:'TikTok短剧',seriesTitle:'示例剧名',...state
 });
 const failed=native(10,{finished:true,failed:true});
 const completed=native(2,{finished:true});
 const unrelated={platform:'抖音',url:'https://www.douyin.com/video/1'};
 const publicEpisode={platform:'DramaGo 短剧',url:'https://dramago.watch/drama/123/ep-2'};
 const rows=[failed,unrelated,completed,publicEpisode];
 const entries=groupDownloadRows(rows);
 assert.equal(entries.length,3);
 assert.equal(entries[0].title,'示例剧名');
 assert.equal(entries[1].row,unrelated);
 assert.equal(entries[2].row,publicEpisode);
 assert.deepEqual(orderedEpisodes(rows,entries[0].key),[completed,failed]);
 assert.equal(seriesStatus(entries[0].episodes),'1 集已完成 · 1 集失败');
});
