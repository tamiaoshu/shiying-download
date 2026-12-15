'use strict';
const $=id=>document.getElementById(id),api=window.shiying;
let state={rows:[],history:[],preferences:{}},addMode='links';
let seriesPreview=null,lookupRevision=0,lookupTimer;
let collectionPreview=null,collectionRevision=0,collectionTimer;
let openedSeries=null,queueScroll=0,searchOpen=false;
let titleSearchRevision=0;
const icon=name=>{const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),use=document.createElementNS('http://www.w3.org/2000/svg','use');use.setAttribute('href','#icon-'+name);svg.append(use);return svg;};
function button(symbol,label,action){const b=document.createElement('button');b.className='icon';b.title=label;b.setAttribute('aria-label',label);b.append(icon(symbol));b.onclick=action;return b;}
const call=(type,value)=>api.action(type,value).then(render);
function bytes(value){if(!value)return '0 B';const units=['B','KB','MB','GB'];const n=Math.min(3,Math.floor(Math.log(value)/Math.log(1000)));return (value/1000**n).toFixed(n>0?1:0)+' '+units[n];}
function filename(path){return (path||'').split(/[\\/]/).pop();}
function detail(file){return [file.width&&file.height?file.width+' × '+file.height:'',file.duration?Math.floor(file.duration/60)+':'+String(Math.floor(file.duration%60)).padStart(2,'0'):'',bytes(file.bytes),file.audio===false?'无音轨':''].filter(Boolean).join(' · ');}
function source(row){if(row.url?.startsWith('hongguo://')){const url=new URL(row.url);return '红果剧集 '+url.pathname.slice(1)+' · '+(url.searchParams.get('episode')?'第 '+url.searchParams.get('episode')+' 集':'全部剧集');}return row.url||row.date?.slice(0,10)||'';}
function item(row,isHistory=false,episodeView=false){
 const node=$('task-template').content.firstElementChild.cloneNode(true),file=isHistory?row:row.files?.[0];
 const episode=episodeView?groupedWork(row):null;
 const title=episode&&row.collectionKey
  ? (file?filename(file.path):'作品 '+episode.number)
  : (episode?'第 '+episode.number+' 集':file?filename(file.path):row.platform+'视频');
 node.querySelector('strong').textContent=title;node.querySelector('.platform').textContent=row.platform;
 node.querySelector('.source').textContent=source(row);node.querySelector('.detail').textContent=isHistory||file&&!row.failed?detail(file)+(row.files?.length>1?' · '+row.files.length+' 个文件':''):row.state;
 if(row.active&&row.bytes)node.querySelector('.detail').textContent='正在下载 · '+bytes(row.bytes)+(row.speed?' · '+bytes(row.speed)+'/秒':'');
 node.querySelector('.detail').classList.toggle('failed',!!row.failed);
 if(row.failed)node.querySelector('.detail').title=row.state;
 node.querySelector('.progress').hidden=!row.active;node.querySelector('.success').hidden=isHistory||!row.finished||row.failed||row.cancelled;
 if(file?.thumbnail){const img=document.createElement('img');img.alt='视频预览';node.querySelector('.preview').append(img);img.src=new URL('file:///'+file.thumbnail.replace(/\\/g,'/')).href;img.hidden=false;node.querySelector('.preview>svg').remove();img.onerror=()=>{img.hidden=true;};}
 const actions=node.querySelector('.task-actions');
 if(file){actions.append(button('play','播放视频',()=>call('play',file.path)),button('folder','显示文件',()=>call('reveal',file.path)));}
 if(!isHistory){
  if(!row.finished||row.active)actions.append(button('close','停止此任务',()=>call('stop',row.id)));
  else if(row.failed||row.cancelled)actions.append(button('retry',state.paused&&shortDramaEpisode(row)?'仅重试本集，其他任务保持暂停':'重试下载',()=>call('retry',row.id)));
 }
 return node;
}
function seriesItem(entry){
 const row=document.createElement('div');
 row.setAttribute('role','listitem');
 const open=document.createElement('button');
 open.className='series-item';
 const folder=icon('folder'),chevron=icon('next');
 folder.classList.add('series-icon');
 folder.setAttribute('aria-hidden','true');
 chevron.setAttribute('aria-hidden','true');
 const label=document.createElement('span'),title=document.createElement('strong'),status=document.createElement('small');
 title.textContent=entry.title;
 status.textContent=seriesCount(entry.episodes)+' · '+seriesStatus(entry.episodes);
 label.append(title,status);
 open.append(folder,label,chevron);
 open.onclick=()=>{
  queueScroll=$('dropzone').scrollTop;
  openedSeries={key:entry.key,title:entry.title};
  render(state);
  $('dropzone').scrollTop=0;
  $('series-back').focus();
 };
 row.append(open);
 return row;
}
function renderRows(){
 const query=$('search').value.trim().toLowerCase();
 $('searchbar').hidden=!searchOpen||!!openedSeries;
 $('series-header').hidden=!openedSeries;
 $('find').disabled=!!openedSeries;
 let shown;
 if(openedSeries){
  const episodes=orderedEpisodes(state.rows,openedSeries.key);
  $('opened-series-title').textContent=openedSeries.title;
  $('opened-series-count').textContent=seriesCount(episodes);
  $('retry-series-failed').textContent=episodes[0]?.collectionKey?'重试失败作品':'重试失败分集';
  $('retry-series-failed').hidden=!episodes.some(row=>row.failed&&!row.active);
  shown=episodes.map(row=>item(row,false,true));
 }else{
  const matches=row=>[row.url,row.platform,row.seriesTitle,...(row.files||[]).map(file=>filename(file.path))]
   .some(text=>text?.toLowerCase().includes(query));
  shown=groupDownloadRows(state.rows).filter(entry=>!query||(entry.row?matches(entry.row):
   entry.title.toLowerCase().includes(query)||entry.episodes.some(matches)))
   .map(entry=>entry.row?item(entry.row):seriesItem(entry));
 }
 $('empty').hidden=!!openedSeries||state.rows.length>0;
 $('no-match').hidden=shown.length>0||!openedSeries&&!state.rows.length;
 $('no-match').textContent=openedSeries?'没有下载任务':'没有找到匹配的下载任务';
 $('rows').replaceChildren(...shown);
}
function render(next){
 state=next;renderRows();
 const pending=state.rows.filter(r=>!r.finished).length,completed=state.rows.filter(r=>r.finished&&!r.failed&&!r.cancelled).length,failed=state.rows.filter(r=>r.failed).length,current=state.rows.filter(r=>r.active);
 const downloading=current.length>1?current[0].platform+' · '+current.length+' 集下载中':current[0]?.platform+'下载中';
 $('status').textContent=state.notice||(state.resolving?'正在添加链接…':current.length?downloading+(state.paused?' · 完成后暂停队列':''):state.paused&&pending?'队列已暂停 · '+pending+' 项等待':!state.rows.length?'没有下载':completed+' 项完成'+(failed?' · '+failed+' 项未完成':''));
 $('status').classList.toggle('error',!!state.notice);$('pause').replaceChildren(icon(state.paused?'play':'pause'));$('pause').disabled=!state.busy&&!pending;
 $('pause').title=state.paused?'继续队列':'当前下载完成后暂停队列';$('pause').setAttribute('aria-label',$('pause').title);$('clear').disabled=!state.rows.some(r=>r.finished&&!r.active);
 $('output').textContent=state.preferences.outputDirectory;$('choose-folder').disabled=state.busy;$('use-browser').checked=state.preferences.useBrowser;
 $('cookie-status').textContent=state.preferences.cookieFile?'已导入本机文件':'';$('clear-cookie').disabled=!state.preferences.cookieFile;$('version').textContent='黑喵下崽 '+state.version+' · Windows 版';
 $('browser-sync-status').textContent=state.browserSyncStatus||'';
 $('sync-browser').value=state.preferences.syncBrowser||'default';
 updateAddButton();if($('history-dialog').open)renderHistory();
}
function renderHistory(){const q=$('history-search').value.toLowerCase(),files=state.history.filter(f=>(filename(f.path)+' '+f.platform).toLowerCase().includes(q));$('history-rows').replaceChildren(...files.map(f=>item(f,true)));if(!files.length){const p=document.createElement('p');p.className='muted';p.textContent=q?'没有匹配的历史文件':'已保存的视频会在这里显示。';$('history-rows').append(p);}}
function showAdd(){
 if(document.querySelector('dialog[open]'))return;
 $('add-error').hidden=true;
 $('add-dialog').showModal();
 focusAddField();
}
function focusAddField(){
 $({links:'link-text',hongguo:'series',tiktok:'tiktok-link',collection:'collection-link'}[addMode]).focus();
}
$('add').onclick=showAdd;api.onAdd(showAdd);$('paste').onclick=()=>call('paste');$('pause').onclick=()=>call('pause');$('folder').onclick=()=>call('folder');$('clear').onclick=()=>call('clear');
$('find').onclick=()=>{searchOpen=!searchOpen;if(!searchOpen)$('search').value='';renderRows();if(searchOpen)$('search').focus();};
$('search').oninput=renderRows;
$('close-search').onclick=()=>{searchOpen=false;$('search').value='';renderRows();$('find').focus();};
$('series-back').onclick=()=>{
 openedSeries=null;
 renderRows();
 $('dropzone').scrollTop=queueScroll;
 $('dropzone').focus();
};
$('retry-series-failed').onclick=()=>{if(openedSeries)call('retrySeriesFailed',openedSeries.key);};
$('history').onclick=()=>{renderHistory();$('history-dialog').showModal();};$('history-search').oninput=renderHistory;$('settings').onclick=()=>$('settings-dialog').showModal();
for(const b of document.querySelectorAll('[data-close]'))b.onclick=()=>$(b.dataset.close).close();
$('choose-folder').onclick=()=>call('chooseFolder');$('use-browser').onchange=()=>call('useBrowser',$('use-browser').checked);$('import-cookie').onclick=()=>call('importCookie');$('clear-cookie').onclick=()=>call('clearCookie');
$('login-douyin').onclick=()=>call('openSiteLogin','douyin.com');
$('login-tiktok').onclick=()=>call('openSiteLogin','tiktok.com');
function showManagerAddress(browser){
 $('manager-chrome').hidden=browser==='edge';
 $('manager-edge').hidden=browser==='chrome';
}
$('sync-browser').onchange=()=>{
 $('extension-setup-status').textContent='';
 showManagerAddress($('sync-browser').value);
 call('selectSyncBrowser',$('sync-browser').value);
};
function syncSite(domain){
 $('extension-help').open=false;
 return call('beginBrowserSync',domain);
}
$('sync-douyin').onclick=()=>syncSite('douyin.com');
$('sync-tiktok').onclick=()=>syncSite('tiktok.com');
$('install-extension').onclick=async()=>{
 const button=$('install-extension'),status=$('extension-setup-status'),folder=$('extension-path');
 if(button.disabled)return;
 button.disabled=$('sync-browser').disabled=true;
 $('extension-help').open=true;
 $('extension-folder-status').textContent='';
 folder.hidden=true;
 status.textContent='正在准备扩展文件夹…';
 $('external-login').scrollIntoView({block:'start'});
 try{
  const result=await api.action('prepareBrowserExtension');
  if(!result?.folder){
   status.textContent=result?.error||'未能准备扩展，请检查软件是否完整解压。';
   return;
  }
  folder.textContent=result.folder;folder.hidden=false;
  showManagerAddress(result.browser);
  const copied=result.copied?'文件夹路径已复制。':'自动复制失败，请复制下方路径。';
  const name=result.browser==='chrome'?'Google Chrome':'Microsoft Edge';
  status.textContent=copied+(!result.browser?'请选择 Chrome 或 Edge，再点「安装浏览器扩展」。':
   result.launched?'请在 '+name+' 中完成安装确认。':'未能启动 '+name+'，请手动打开扩展管理页。');
 }catch{status.textContent='未能启动安装助手，请按下方步骤操作。';}
 finally{button.disabled=$('sync-browser').disabled=false;}
};
async function extensionFolder(action){
 const status=$('extension-folder-status');
 try{
  const result=await api.action(action);
  status.textContent=typeof result==='string'?result:'扩展文件夹操作失败，请检查程序是否已完整解压。';
 }catch{status.textContent='未能访问扩展文件夹，请检查程序是否已完整解压。';}
}
$('browser-extension').onclick=()=>extensionFolder('openBrowserExtension');
$('copy-extension-path').onclick=()=>extensionFolder('copyBrowserExtensionPath');
$('forget-browser-sync').onclick=()=>call('forgetBrowserSync');
function updateAddButton(){
 const button=$('submit');
 const links=selectedSeriesLinks(seriesPreview,$('netshort-range').value);
 const selectable=addMode==='tiktok'&&supportsEpisodeRange(seriesPreview);
 $('netshort-selection').hidden=!selectable;
 $('netshort-range-error').hidden=!selectable||!!links;
 if(selectable&&!links)$('netshort-range-error').textContent='请输入 1 到 '+seriesPreview.total+' 之间的集号或连续范围。';
 button.disabled=(addMode==='tiktok'&&!links)||(addMode==='collection'&&!collectionPreview);
 const verb=state.paused?'加入 ':'下载 ';
 if(addMode==='collection'){
  button.textContent=collectionPreview?verb+collectionPreview.count+' 个作品':'下载合集';
  return;
 }
 button.textContent=addMode==='tiktok'
  ? (links?verb+links.length+' 集':'下载分集')
  : (state.paused?'加入队列':'添加并下载');
}
function reportTikTokLookup(message,error=false){
 const status=$('tiktok-status');
 status.textContent=message;
 status.classList.toggle('error',error);
 $('tiktok-retry').hidden=!error;
}
function resetTitleSearch(){
 titleSearchRevision++;
 $('tiktok-find-title').disabled=!$('tiktok-title').value.trim();
 $('tiktok-title-status').hidden=true;
 $('tiktok-matches').replaceChildren();
 $('tiktok-matches').hidden=true;
 $('tiktok-open-search').hidden=true;
}
async function searchTikTokTitles(){
 const title=$('tiktok-title').value.trim();
 if(!title)return;
 resetTitleSearch();
 const revision=titleSearchRevision;
 $('tiktok-link').value='';
 scheduleTikTokLookup();
 const status=$('tiktok-title-status');
 status.textContent='正在搜索短剧…';
 status.hidden=false;
 $('tiktok-find-title').disabled=true;
 const fallback='剧名搜索未完成，请重试。';
 const response=await api.action('tiktokTitleSearch',title).catch(()=>({error:fallback}));
 if(revision!==titleSearchRevision||addMode!=='tiktok'||!$('add-dialog').open)return;
 $('tiktok-find-title').disabled=false;
 const results=response?.results||[];
 if(results.length){
  const buttons=results.map(match=>{
   const select=document.createElement('button');
   select.type='button';
   const label=document.createElement('span');
   label.textContent=match.title;
   const detail=document.createElement('small');
   detail.textContent=(match.total?'目录 '+match.total+' 集':match.local?'本机记录':'在线目录')+
                        (results.filter(other=>other.title===match.title).length>1?' · '+match.id:'');
   select.append(label,detail);
   select.onclick=()=>{
    resetTitleSearch();
    $('tiktok-link').value=match.url;
    scheduleTikTokLookup();
   };
   return select;
  });
  $('tiktok-matches').replaceChildren(...buttons);
  $('tiktok-matches').hidden=false;
  status.textContent=response.notice||'';
  status.hidden=!response.notice;
  return;
 }
 status.textContent=response?.error||response?.notice||'没有找到匹配的 TikTok 短剧，可换个剧名或关键词。';
 $('tiktok-open-search').hidden=false;
}
function scheduleTikTokLookup(){
 clearTimeout(lookupTimer);
 $('netshort-range').value='';
 const revision=++lookupRevision;
 const text=$('tiktok-link').value.trim();
 seriesPreview=null;
 updateAddButton();
 if(addMode!=='tiktok'||!text){reportTikTokLookup('');return;}
 reportTikTokLookup('正在识别剧集…');
 lookupTimer=setTimeout(async()=>{
  const fallback='短剧识别未完成，请重试。';
  const result=await api.action('tiktokSeries',text).catch(()=>({error:fallback}));
  if(revision!==lookupRevision||!$('add-dialog').open)return;
  seriesPreview=result?.series||null;
  if(supportsEpisodeRange(seriesPreview)){
   const {title,total,source,official_count}=seriesPreview;
   const opened=Number.isInteger(official_count)?'官网开放 '+official_count+' 集。':'';
   const player=source==='ShortMax'?'通过第三方片源 DramaFren 匹配视频。':'缺少视频时尝试第三方片源 DramaFren。';
   reportTikTokLookup(title+' · 共 '+total+' 集 · '+source+' · '+opened+player);
  }
  else if(seriesPreview)reportTikTokLookup(seriesPreview.title+' · 共 '+seriesPreview.total+' 集'+
    (seriesPreview.source?' · '+seriesPreview.source+' 公开片源 · 可下载 '+seriesPreview.links.length+' 集':''));
  else reportTikTokLookup(result?.error||fallback,true);
  updateAddButton();
 },400);
}
function reportCollectionLookup(message,error=false){
 const status=$('collection-status');
 status.textContent=message;
 status.classList.toggle('error',error);
 $('collection-retry').hidden=!error;
}
function scheduleCollectionLookup(){
 clearTimeout(collectionTimer);
 const revision=++collectionRevision;
 const text=$('collection-link').value.trim();
 collectionPreview=null;
 updateAddButton();
 if(addMode!=='collection'||!text){reportCollectionLookup('');return;}
 reportCollectionLookup('正在识别作品合集…');
 collectionTimer=setTimeout(async()=>{
  const fallback='合集识别未完成，请重试。';
  const result=await api.action('previewCollection',text).catch(()=>({error:fallback}));
  if(revision!==collectionRevision||!$('add-dialog').open)return;
  collectionPreview=result?.collection||null;
  if(collectionPreview)reportCollectionLookup(collectionPreview.title+' · '+collectionPreview.count+' 个作品');
  else reportCollectionLookup(result?.error||fallback,true);
  updateAddButton();
 },400);
}
const addModes=['links','collection','tiktok','hongguo'];
for(const mode of addModes){
 $(mode+'-tab').onclick=()=>{
  if(addMode===mode)return;
  addMode=mode;
  for(const name of addModes){
   $(name+'-fields').hidden=name!==mode;
   $(name+'-tab').setAttribute('aria-selected',String(name===mode));
  }
  $('add-error').hidden=true;
  resetTitleSearch();
  scheduleTikTokLookup();
  scheduleCollectionLookup();
  focusAddField();
 };
}
$('collection-link').oninput=scheduleCollectionLookup;
$('collection-retry').onclick=scheduleCollectionLookup;
$('tiktok-link').oninput=scheduleTikTokLookup;
$('netshort-range').oninput=updateAddButton;
$('tiktok-retry').onclick=scheduleTikTokLookup;
$('tiktok-title').oninput=resetTitleSearch;
$('tiktok-find-title').onclick=searchTikTokTitles;
$('tiktok-title').onkeydown=event=>{
 if(event.key==='Enter'){
  event.preventDefault();
  if(!$('tiktok-find-title').disabled)searchTikTokTitles();
 }
};
$('tiktok-open-search').onclick=()=>call('openTikTokSearch',$('tiktok-title').value.trim());
$('add-dialog').onclose=()=>{
 $('tiktok-link').value='';
 $('tiktok-title').value='';
 $('collection-link').value='';
 resetTitleSearch();
 scheduleTikTokLookup();
 scheduleCollectionLookup();
};
$('all').onchange=()=>$('episode').disabled=$('all').checked;
$('submit').onclick=()=>{
 if(addMode==='collection'){
  if(!collectionPreview)return;
  const {token}=collectionPreview;
  $('add-dialog').close();
  call('addCollection',token);
  return;
 }
 let text=$('link-text').value.trim();
 const batch=addMode==='tiktok'?seriesPreview:null;
 if(addMode==='tiktok'){
  const links=selectedSeriesLinks(batch,$('netshort-range').value);
  if(!links)return;
  text=links.join('\n');
 }else if(addMode==='hongguo'){
  const series=$('series').value.trim(),episode=Number($('episode').value);
  if(!/^\d{6,30}$/.test(series)||(!$('all').checked&&(!Number.isInteger(episode)||episode<1||episode>9999))){
   $('add-error').textContent='请输入有效的剧集编号与集号。';$('add-error').hidden=false;return;
  }
  text='hongguo://series/'+series+($('all').checked?'':'?episode='+episode);
 }
 if(!text){$('add-error').textContent='请先粘贴视频链接。';$('add-error').hidden=false;return;}
 $('add-dialog').close();
 $('link-text').value='';
 if(batch)call('addTikTokSeries',{text,title:batch.title});
 else call('add',text);
};
document.addEventListener('paste',event=>{if(document.querySelector('dialog[open]')||['INPUT','TEXTAREA'].includes(document.activeElement.tagName))return;const text=event.clipboardData?.getData('text/plain');if(text){event.preventDefault();call('add',text);}});
$('dropzone').addEventListener('dragover',event=>{event.preventDefault();$('dropzone').classList.add('dragging');});$('dropzone').addEventListener('dragleave',()=>$('dropzone').classList.remove('dragging'));
$('dropzone').addEventListener('drop',event=>{event.preventDefault();$('dropzone').classList.remove('dragging');const text=event.dataTransfer.getData('text/uri-list').split('\n').filter(s=>!s.startsWith('#')).join('\n')||event.dataTransfer.getData('text/plain');if(text)call('add',text);});
api.onState(render);api.state().then(render);
