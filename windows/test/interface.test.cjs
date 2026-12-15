const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../app/index.html'),'utf8');
const {groupDownloadRows,orderedEpisodes,seriesStatus}=require('../app/series.js');
test('NetShort 由一集扩展到整剧，长编号不丢精度，补集范围不越界',()=>{
 const {selectedSeriesLinks,shortDramaEpisode}=require('../app/series.js');
 const id='2115297708412678145';
 const links=Array.from({length:35},(_,i)=>'https://netshort.com/episode/x-'+id+'-ep-'+(i+1));
 const series={source:'NetShort',links};
 assert.deepEqual(selectedSeriesLinks(series,''),links);
 assert.deepEqual(selectedSeriesLinks(series,'14-35'),links.slice(13));
 assert.deepEqual(selectedSeriesLinks(series,'14'),[links[13]]);
 for(const bad of ['0','14-36','14-','14-13','-1','1 2'])assert.equal(selectedSeriesLinks(series,bad),null);
 const rows=[35,2,14].map(n=>({platform:'NetShort 短剧',url:links[n-1]}));
 const [group]=groupDownloadRows(rows);
 assert.equal(group.key,'NetShort-'+id);
 assert.deepEqual(orderedEpisodes(rows,group.key).map(r=>shortDramaEpisode(r).number),[2,14,35]);
 assert.equal(shortDramaEpisode({...rows[0],platform:'TikTok短剧'}),null);
 assert.ok(html.includes('id="netshort-range"'));
});
test('免扩展登录与已有扩展入口都能直接使用，安装指引可单独展开',()=>{
 const settings=html.split('<dialog id="settings-dialog">')[1].split('</dialog>')[0];
 const visible=settings.replace(/<details[^>]*>[\s\S]*?<\/details>/g,'');
 for(const id of ['install-extension','login-tiktok','login-douyin','sync-tiktok','sync-douyin']){
  assert(visible.includes('id="'+id+'"'),id);
 }
 assert(visible.indexOf('id="sync-tiktok"')<visible.indexOf('id="login-tiktok"'));
 assert.match(visible,/id="sync-browser".*Google Chrome.*Microsoft Edge/);
 assert.match(visible,/无需扩展/);assert.match(visible,/不会自动弹出/);
 assert.match(settings,/chrome:\/\/extensions/);assert.match(settings,/edge:\/\/extensions/);
 assert.match(settings,/id="copy-extension-path"/);
 assert.match(settings,/自动复制文件夹路径/);
 assert.match(settings,/Ctrl\+V/);
 const guide=fs.readFileSync(path.join(__dirname,'../app/extension-setup.html'),'utf8');
 assert.match(guide,/chrome:\/\/extensions/);assert.match(guide,/edge:\/\/extensions/);
 assert.doesNotMatch(guide,/<script|https?:\/\//i);
});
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
test('作品合集按目录顺序显示，与同地址的普通视频各自保留',()=>{
 const collectionKey='Douyin-Mix-7704965877925414921';
 const first={platform:'抖音',url:'https://www.douyin.com/video/10',collectionKey,collectionPosition:1,seriesTitle:'示例合集'};
 const second={...first,url:'https://www.douyin.com/video/20',collectionPosition:2,finished:true};
 const single={platform:first.platform,url:first.url};
 const rows=[second,single,first];
 const entries=groupDownloadRows(rows);
 assert.equal(entries.length,2);
 assert.equal(entries[0].title,'示例合集');
 assert.equal(entries[1].row,single);
 assert.deepEqual(orderedEpisodes(rows,collectionKey),[first,second]);
 assert.equal(seriesStatus(entries[0].episodes),'1 个作品已完成 · 1 个作品等待');
 assert.equal(groupDownloadRows([first])[0].key,collectionKey);
});

test('旧版重复加入的分集保留全部记录，集数按编号去重',()=>{
 const {seriesCount}=require('../app/series.js');
 const rows=Array.from({length:56},(_,i)=>({platform:'TikTok短剧',url:'https://www.tiktok.com/shortdrama/episode/123/'+(i+1)}));
 const repeated=rows.slice(0,12).map(row=>({...row,finished:true,failed:true})).concat(rows);
 assert.equal(seriesCount(rows),'56 集');
 assert.equal(seriesCount(repeated),'56 集（68 条记录）');
 assert.equal(orderedEpisodes(repeated,'TikTok-123').length,68);
 assert.equal(seriesCount([{collectionKey:'sample'},{collectionKey:'sample'}]),'2 个作品');
});

test('新平台按目录集号分组和选集，配音版本与同名剧分开',()=>{
 const {selectedSeriesLinks,shortDramaEpisode}=require('../app/series.js');
 const rows=[];
 for(const source of ['DramaBox','GoodShort','ShortMax']){
  const links=Array.from({length:61},(_,i)=>'https://example.org/episode/'+(i+2)+'-'+(i+100));
  const preview={source,links};
  assert.deepEqual(selectedSeriesLinks(preview,''),links);
  assert.deepEqual(selectedSeriesLinks(preview,'60'),[links[59]]);
  assert.deepEqual(selectedSeriesLinks(preview,'60 至 61'),links.slice(59));
  for(const invalid of ['60-59','0','60-62','3.5'])assert.equal(selectedSeriesLinks(preview,invalid),null);
  for(const n of [60,2])rows.push({platform:source+' 短剧',url:links[n-1],dramaKey:source+'-123',dramaNumber:n});
 }
 rows.push({...rows[0],dramaKey:'DramaBox-456'});
 assert.equal(groupDownloadRows(rows).length,4);
 assert.deepEqual(orderedEpisodes(rows,'GoodShort-123').map(r=>shortDramaEpisode(r).number),[2,60]);
 assert.deepEqual(selectedSeriesLinks({source:'DramaGo',links:['a','b']},'1'),['a','b']);
});
test('只有 TikTok 目录请求选择 TikTok 会话',()=>{
 const vm=require('node:vm');
 const scope={module:{exports:{}},require:()=>({}),URL};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../app/site-session.cjs'),'utf8'),scope);
 const {siteForRequest}=scope.module.exports;
 for(const host of ['www.dramabox.com','www.dramaboxdb.com','www.goodshort.com','www.shortmax.com','www.shorttv.live','netshort.com']){
  for(const mode of ['tiktok_series','download']){
   assert.equal(siteForRequest({mode,text:'https://'+host+'/episode/abc'}),undefined);
  }
 }
 assert.equal(siteForRequest({mode:'tiktok_series',text:'短剧 https://www.tiktok.com/shortdrama/episode/123/1'}),'tiktok.com');
});
