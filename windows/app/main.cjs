'use strict';
const {app,BrowserWindow,ipcMain,dialog,shell,clipboard,Menu}=require('electron');
const {spawn}=require('node:child_process');
const fs=require('node:fs');
const path=require('node:path');
const {randomUUID}=require('node:crypto');
const {pathToFileURL}=require('node:url');
const {shortDramaEpisode,groupedWork}=require('./series.js');
const {playlistFromVideo}=require('./collection-page.cjs');
const {siteForRequest,openSiteLogin,readSiteCookies}=require('./site-session.cjs');
const {BrowserSync,registerBrowserHost,browserExecutable,extensionFolder}=require('./browser-sync.cjs');
app.setName('黑喵下崽');
// 保留旧版应用目录、单实例锁和浏览器分区，改名不迁移个人数据。
const support=process.env.SHIYING_DATA||path.join(app.getPath('appData'),'拾影下载');
fs.mkdirSync(support,{recursive:true});
if(process.platform==='win32'&&!app.commandLine.hasSwitch('user-data-dir')){
 app.setPath('userData',support);
 app.setPath('sessionData',support);
}
if(!app.requestSingleInstanceLock())app.quit();
const runtime=path.join(app.isPackaged?process.resourcesPath:__dirname+'/..','runtime');
const configFile=path.join(support,'preferences.json'),queueFile=path.join(support,'queue-windows.json');
function read(file,fallback){try{return JSON.parse(fs.readFileSync(file,'utf8'));}catch{return fallback;}}
let preferences={outputDirectory:path.join(app.getPath('downloads'),'黑喵下崽'),useBrowser:false,cookieFile:'',...read(configFile,{})};
let rows=read(queueFile,[]).map(r=>({...r,active:false,state:r.finished?r.state:'等待下载'}));
// 旧版本没有保存暂停状态。升级时遇到失败和待下载并存的短剧，先等用户恢复。
const failedDramaIDs=new Set(rows.filter(r=>r.failed).map(tiktokSeriesID).filter(Boolean));
const interruptedDrama=rows.some(r=>!r.finished&&failedDramaIDs.has(tiktokSeriesID(r)));
let paused=(preferences.queuePaused??interruptedDrama)&&rows.some(r=>!r.finished);
let win,resolving=0,notice='',closing=false;
const tiktokParallelLimit=3;
let verifiedDrama=null;
const active=new Map();
const workers=new Set();
const collectionPreviews=new Map();
let browserSyncStatus='',loginRevision=0;
const browserSync=new BrowserSync(support,message=>{browserSyncStatus=message;update();});
const browserFiles=path.join(__dirname,'..','browser-link');
function atomic(file,value){const tmp=file+'.tmp';fs.writeFileSync(tmp,JSON.stringify(value,null,2),{mode:0o600});fs.renameSync(tmp,file);}
function save(){preferences.queuePaused=paused;atomic(configFile,preferences);atomic(queueFile,rows);}
function history(){
 const folder=path.join(support,'History');let result=[];
 try{for(const name of fs.readdirSync(folder).filter(n=>n.endsWith('.json')).sort().reverse().slice(0,300)){
  const record=read(path.join(folder,name),{});
  for(const item of record.results||[])for(const file of item.files||[])result.push({...file,platform:item.platform,date:record.created_at});
 }}catch{}
 return [...new Map(result.map(f=>[f.path,f])).values()].slice(0,300);
}
function snapshot(){return {rows,history:history(),paused,busy:active.size>0,resolving,notice,preferences,browserSyncStatus,version:app.getVersion()};}
function update(){if(win&&!win.isDestroyed())win.webContents.send('state',snapshot());}
function worker(request,onEvent){
 const cancel=path.join(support,'.cancel-'+randomUUID());
 const env={...process.env,PYTHONDONTWRITEBYTECODE:'1',PYTHONUTF8:'1',PYTHONIOENCODING:'utf-8',
  SHIYING_TOOLS:path.join(runtime,'tools'),SHIYING_SUPPORT:support,SHIYING_NODE:process.execPath,
  SHIYING_TIKTOK:path.join(runtime,'tools','tiktok_crawler.exe'),SHIYING_CHANNELS:path.join(runtime,'tools','Channels'),
  SHIYING_USE_BROWSER:preferences.useBrowser?'1':'0',SHIYING_CANCEL_FILE:cancel,ELECTRON_RUN_AS_NODE:'1',
  PATH:path.join(runtime,'tools')+path.delimiter+process.env.PATH};
 if(preferences.cookieFile)env.SHIYING_COOKIE_FILE=preferences.cookieFile;
 const child=spawn(path.join(runtime,'python','python.exe'),['-u',path.join(runtime,'backend','WindowsRunner.py')],{env,windowsHide:true,stdio:['pipe','pipe','ignore']});
 const item={child,cancel,cancelled:false};workers.add(item);
 let sessionSource='';
 let pending='';child.stdout.setEncoding('utf8');child.stdout.on('data',data=>{pending+=data;let end;while((end=pending.indexOf('\n'))>=0){const line=pending.slice(0,end);pending=pending.slice(end+1);try{
   const event=JSON.parse(line);
   if(event.event==='result'&&event.result?.platform==='TikTok短剧'&&event.result.status==='failed'&&sessionSource){
    event.result.error='【'+sessionSource+'】'+(event.result.error||'下载未完成');
   }
   onEvent(event);
  }catch{}}});
 child.stdin.on('error',()=>{});
 const domain=siteForRequest(request),useBrowser=preferences.useBrowser||!!preferences.cookieFile;
 const externalCookies=browserSync.get(domain);
 const cookiesForTask=externalCookies.length?Promise.resolve(externalCookies):readSiteCookies(domain);
 void cookiesForTask.catch(()=>[]).then(cookies=>{
  if(domain==='tiktok.com'&&request.mode==='download'){
   sessionSource=externalCookies.length?'扩展同步':cookies.length?'应用内登录':
    preferences.cookieFile?'导入文件':preferences.useBrowser?'浏览器模式':'未同步';
  }
  child.stdin.end(JSON.stringify({...request,site_session:cookies.length?{domain,cookies}:undefined,
   use_browser:(useBrowser||cookies.length>0)?'true':'false'})+'\n');
 });
 const done=new Promise(resolve=>{let settled=false;function finish(code){if(settled)return;settled=true;workers.delete(item);try{fs.unlinkSync(cancel);}catch{}resolve(code);}
 child.on('error',()=>finish(1));child.on('close',code=>finish(code));});
 return {...item,done,stop(){item.cancelled=true;fs.writeFileSync(cancel,'stop',{mode:0o600});}};
}
async function enqueue(text,seriesTitle){
 if(typeof text!=='string'||!text.trim())return;
 if(text.length>(typeof seriesTitle==='string'?2000000:100000)){
  notice='链接过长，请分批添加。';update();return;
 }
 resolving++;notice='';update();let links=[],warning='';
 const job=worker({mode:'resolve',text},event=>{
  if(event.event==='resolved'){links=event.links||[];warning=event.message||'';}
 });await job.done;
 resolving--;if(closing)return;
 if(!links.length){notice=warning||'没有找到作品链接，请检查后重新粘贴。';update();return;}
 const queued=new Set(rows.filter(r=>!r.finished).map(r=>r.url));
 let added=0;for(const item of links){if(queued.has(item.url))continue;
 queued.add(item.url);
 const catalogItem=item.platform==='NetShort 短剧'||!!item.dramaKey;
 const episodeMetadata=item.dramaKey?{dramaKey:item.dramaKey,dramaNumber:Number(item.dramaNumber)}:{};
 if(typeof seriesTitle==='string'&&(item.platform==='TikTok短剧'||catalogItem)){
  const previous=rows.findLast(r=>r.url===item.url&&r.platform===item.platform&&!r.collectionKey);
  if(catalogItem&&previous?.finished&&!previous.active){
   if(!previous.failed&&!previous.cancelled&&previous.files?.length&&previous.files.every(file=>{
    const relative=path.relative(preferences.outputDirectory,file.path);
    return !path.isAbsolute(relative)&&!relative.startsWith('..')&&fs.existsSync(file.path);
   }))continue;
   Object.assign(previous,episodeMetadata,{seriesTitle});resetForRetry(previous);added++;continue;
  }
  if(previous&&(previous.failed||previous.cancelled)&&!previous.active){
   previous.seriesTitle=seriesTitle;resetForRetry(previous);added++;continue;
  }
 }
 rows.push({id:randomUUID(),platform:item.platform,url:item.url,state:'等待下载',active:false,finished:false,failed:false,cancelled:false,files:[],
  ...episodeMetadata,seriesTitle:shortDramaEpisode(item)?seriesTitle:undefined});added++;}
 notice=warning||(added?'':'链接已完成或已在队列中。');save();update();runNext();
}
async function queryTikTokSeries(mode,text){
 const searching=mode==='tiktok_series_search';
 if(typeof text!=='string'||!text.trim()||text.length>(searching?160:100000))
  return {error:searching?'请输入 160 字以内的短剧名称或关键词。':'请粘贴一个 TikTok 短剧单集链接或分享文本。'};
 let result={error:searching?'剧名搜索未完成，请重试。':'短剧识别未完成，请重试。'};
 const request={mode,text};
 if(searching){
  const known=new Map();
  for(const row of rows){
   const id=tiktokSeriesID(row);
   if(id&&row.seriesTitle&&!known.has(id))known.set(id,{id,title:row.seriesTitle});
  }
  request.known=[...known.values()];
 }
 const job=worker(request,event=>{
  if(event.event==='tiktok_series')result={series:{title:event.title,total:event.total,links:event.links,source:event.source,official_count:event.official_count}};
  if(event.event==='tiktok_series_search')result={results:event.results,notice:event.notice};
  if(event.event==='error')result={error:event.message};
 });
 await job.done;
 return result;
}
async function requestCollection(text,browserPlaylist){
 let response={error:'合集识别未完成，请重试或粘贴合集页链接。'};
 const job=worker({mode:'video_collection',text,browser_playlist:browserPlaylist},event=>{
  if(event.event==='video_collection')response=event;
  if(event.event==='error')response={error:event.message};
 });
 await job.done;
 return response;
}
async function previewCollection(text){
 if(typeof text!=='string'||!text.trim()||text.length>100000)return {error:'请粘贴一条作品链接或合集页链接。'};
 let response=await requestCollection(text);
 if(response.browser_video&&!closing){
  const playlist=await playlistFromVideo(response.browser_video);
  if(playlist==='')return {error:'这条 TikTok 作品没有公开的创作者合集。'};
  if(!playlist||closing)return {error:'TikTok 没有返回合集信息，可直接粘贴合集页链接。'};
  response=await requestCollection(response.browser_video,playlist);
 }
 if(!response.collection?.links?.length)return {error:response.error||'合集识别未完成，请重试。'};
 const {title,links}=response.collection;
 const token=randomUUID();
 if(collectionPreviews.size>=8)collectionPreviews.delete(collectionPreviews.keys().next().value);
 collectionPreviews.set(token,response.collection);
 return {collection:{token,title,count:links.length}};
}
function enqueueCollection(token){
 const collection=collectionPreviews.get(token);
 if(closing)return;
 if(!collection){notice='合集预览已失效，请重新识别。';update();return;}
 collectionPreviews.delete(token);
 const destination=path.resolve(preferences.outputDirectory);
 const seen=new Set();
 for(const [index,url] of collection.links.entries()){
  if(seen.has(url))continue;
  seen.add(url);
  const row=rows.findLast(item=>item.collectionKey===collection.key&&item.url===url);
  const metadata={collectionKey:collection.key,collectionPosition:index+1,seriesTitle:collection.title};
  if(row){
   Object.assign(row,metadata);
   if(!row.finished||row.active)continue;
   if(!row.failed&&!row.cancelled&&row.files?.length&&row.files.every(file=>{
    const relative=path.relative(destination,path.resolve(file.path));
    return relative&&!path.isAbsolute(relative)&&relative.split(path.sep)[0]!=='..'&&fs.existsSync(file.path);
   }))continue;
   resetForRetry(row);
  }else{
   rows.push({id:randomUUID(),platform:collection.platform,url,...metadata,active:false,finished:false,failed:false,cancelled:false,files:[],state:'等待下载'});
  }
 }
 notice='';save();update();runNext();
}
function tiktokSeriesID(row){
 if(row.platform!=='TikTok短剧')return null;
 return /^https:\/\/www\.tiktok\.com\/shortdrama\/episode\/(\d+)\/[1-9]\d*\/?$/.exec(row.url)?.[1]??null;
}
function shortDramaSeriesKey(row){return shortDramaEpisode(row)?.key??null;}
function seriesOutputTitle(seriesID){
 if(!seriesID)return undefined;
 const episodes=rows.filter(row=>shortDramaSeriesKey(row)===seriesID);
 return episodes.find(row=>typeof row.seriesTitle==='string')?.seriesTitle??(episodes.length>1?'':undefined);
}
function runNext(){
 if(paused||closing)return;
 while(active.size<tiktokParallelLimit){
  const row=rows.find(row=>!row.finished&&!row.active);
  if(!row)return;
  const seriesID=shortDramaSeriesKey(row), current=active.values().next().value;
  if(current&&(!seriesID||current.seriesID!==seriesID||current.seriesTitle===undefined))return;
  // 新剧先实际下载一集；本地复用成功不能证明播放请求可用。
  if(current&&tiktokSeriesID(row)&&verifiedDrama!==seriesID)return;
  const seriesTitle=row.collectionKey?row.seriesTitle:current?current.seriesTitle:seriesOutputTitle(seriesID);
  startDownload(row,seriesID,seriesTitle);
 }
}
async function startDownload(row,seriesID,seriesTitle){
 row.active=true;row.state='正在获取视频信息…';notice='';
 const job=worker({mode:'download',text:row.url,output:preferences.outputDirectory,
  series_title:seriesTitle,collection_key:row.collectionKey,drama_key:row.dramaKey,drama_number:row.dramaNumber},event=>{
  if(closing)return;
  if(row.finished&&(event.event!=='result'||event.result?.status!=='success'))return;
  if(event.event==='stage')row.state=event.message;
  if(event.event==='progress'){row.bytes=event.downloaded;row.speed=event.speed;row.state='正在下载';}
  if(event.event==='result'){
   row.files=event.result.files||[];row.cancelled=event.result.status==='cancelled';row.failed=event.result.status!=='success'&&!row.cancelled;row.finished=true;row.state=row.cancelled?'已停止':row.failed?(event.result.error||'下载未完成，可重试'):event.result.reused?'已复用本地文件':'下载完成';
   if(tiktokSeriesID(row)&&!event.result.reused){
    verifiedDrama=event.result.status==='success'?seriesID:null;
   }
   if(row.failed&&event.result.error_code==='rate_limited'){paused=true;notice='片源限流，队列已暂停。';}
   if(row.failed&&seriesID&&['session_required','tiktok_blocked'].includes(event.result.error_code)
      &&rows.some(r=>!r.active&&!r.finished&&shortDramaSeriesKey(r)===seriesID)){
    // 只标记实际失败的分集。未开始的任务保留等待状态，避免整剧重复报错。
    paused=true;
    notice='队列已暂停 · 解决提示的问题后，可先单独重试一集。';
   }
   save();
  }
  if(event.event==='error'||event.event==='cancelled'){row.finished=true;row.failed=event.event==='error';row.cancelled=event.event==='cancelled';row.state=event.message;}
  update();
 });
 active.set(row.id,{job,seriesID,seriesTitle});save();update();await job.done;
 active.delete(row.id);
 if(closing)return;
 if(!row.finished){row.failed=true;row.finished=true;row.state='下载组件意外结束，请重试。';}
 row.active=false;
 if(paused&&!active.size&&!rows.some(r=>!r.finished)){paused=false;notice='';}
 save();update();runNext();
}
function checkedRow(id){return rows.find(r=>r.id===id);}
function resetForRetry(row){
 Object.assign(row,{finished:false,failed:false,cancelled:false,state:'等待下载',files:[],bytes:0,speed:0});
}
function knownFile(file){return history().concat(rows.flatMap(r=>r.files||[])).find(f=>f.path===file);}
function launchBrowser(executable,urls){
 return new Promise((resolve,reject)=>{
  const child=spawn(executable,urls,{stdio:'ignore',detached:true});
  child.once('error',reject);
  child.once('spawn',()=>{child.unref();resolve();});
 });
}
async function setupBrowser(choice){
 if(choice==='chrome'||choice==='edge')return choice;
 // 查询系统 HTTPS 关联，不访问网页，也不读取任何浏览器个人资料。
 try{
  const handler=await app.getApplicationInfoForProtocol('https://');
  const exe=path.win32.basename(handler.path||'').toLowerCase();
  if(exe==='chrome.exe')return 'chrome';
  if(exe==='msedge.exe')return 'edge';
 }catch{}
 return '';
}
async function prepareExtension(){
 const choice=preferences.syncBrowser;
 let folder;
 try{folder=extensionFolder(path.join(browserFiles,'extension'),support);}
 catch{return {error:'无法准备扩展文件。请完整解压黑喵下崽，检查原有扩展文件是否被修改后重试。'};}
 let copied=false;
 try{clipboard.writeText(folder);copied=true;}catch{}
 const browser=await setupBrowser(choice);
 const result={folder,copied,browser,launched:false};
 if(!browser)return result;
 try{
  const executable=browserExecutable(browser);
  if(!executable)return result;
  // 部分浏览器会忽略内部地址。先给出本地指引，避免只打开空白标签。
  const guide=pathToFileURL(path.join(__dirname,'extension-setup.html'));
  guide.hash=browser;
  await launchBrowser(executable,[guide.href,browser==='chrome'?'chrome://extensions/':'edge://extensions/']);
  result.launched=true;
 }catch{}
 return result;
}
async function action(type,value){
 switch(type){
 case 'add':await enqueue(value);break;
 case 'addTikTokSeries':if(typeof value?.title==='string')await enqueue(value.text,value.title.slice(0,256));break;
 case 'tiktokSeries':return queryTikTokSeries('tiktok_series',value);
 case 'tiktokTitleSearch':return queryTikTokSeries('tiktok_series_search',value);
 case 'previewCollection':return previewCollection(value);
 case 'addCollection':enqueueCollection(value);break;
 case 'openTikTokSearch':if(typeof value==='string'&&value.trim()&&value.length<=160){
  const url=new URL('https://www.tiktok.com/search');url.searchParams.set('q',value);await shell.openExternal(url.href);
 }break;
 case 'openSiteLogin':if(value==='douyin.com'||value==='tiktok.com'){
  const revision=++loginRevision,site=value==='tiktok.com'?'TikTok':'抖音';
  // 切换登录方式只取消等待，不让旧请求的超时提示覆盖新结果。
  browserSync.close();
  browserSyncStatus='请在黑喵窗口登录'+site+'，完成后关闭登录窗口。无需操作浏览器扩展。';
  update();
  const failedEpisode=value==='tiktok.com'?rows.find(row=>row.failed&&row.platform==='TikTok短剧'):null;
  try{
   const result=await openSiteLogin(value,win,failedEpisode?.url);
   if(revision!==loginRevision||closing)break;
   const signedIn=(await readSiteCookies(value)).length>0;
   if(revision!==loginRevision||closing)break;
   if(signedIn){
    // 仅在确认登录后切换本站来源，取消或未登录时保留原来的同步。
    browserSync.forget(value);
    if(value==='tiktok.com')verifiedDrama=null;
    browserSyncStatus='已识别'+site+' 应用内登录。'+(value==='tiktok.com'?
     (paused?'请先重试一集，其他任务保持暂停。':'请先重试一集，确认能下载。'):'请重试下载。');
   }else{
    browserSyncStatus=result.loadFailed?site+' 登录页面加载失败。请检查应用网络，或改用浏览器扩展。'
     :'尚未识别到'+site+' 应用内登录。请在黑喵窗口完成登录后再关闭，或改用浏览器扩展。';
   }
  }catch{
   if(revision===loginRevision)browserSyncStatus=site+' 应用内登录未完成，请重新打开登录窗口。';
  }
  update();
 }break;
 case 'selectSyncBrowser':if(['default','chrome','edge'].includes(value)){
  preferences.syncBrowser=value;atomic(configFile,preferences);update();
 }break;
 case 'beginBrowserSync':if(value==='douyin.com'||value==='tiktok.com'){
  const revision=++loginRevision;
  const browser=preferences.syncBrowser;
  browserSync.close();
  try{
   if(value==='tiktok.com')verifiedDrama=null;
   await registerBrowserHost(path.join(browserFiles,'host','host.json'));
   if(revision!==loginRevision)break;
   await browserSync.begin(value);
   if(revision!==loginRevision)break;
   const episode=value==='tiktok.com'?rows.findLast(row=>row.failed&&row.platform==='TikTok短剧'):null;
   const target=episode&&/^https:\/\/www\.tiktok\.com\/shortdrama\/episode\/\d+\/[1-9]\d*\/?$/.test(episode.url)
    ?episode.url:'https://www.'+value+'/';
   // 只启动用户指定的浏览器和上面校验过的站点，不切换系统默认浏览器。
   try{
    if(browser==='chrome'||browser==='edge'){
     const executable=browserExecutable(browser);
     if(!executable)throw Error('找不到选中的浏览器');
     await launchBrowser(executable,[target]);
    }else await shell.openExternal(target);
   }catch{
    // 浏览器无法自动打开时，用户仍可从打开的网页手动确认。
    if(revision!==loginRevision||!browserSync.pending)break;
    const browserName=browser==='chrome'?'Google Chrome':browser==='edge'?'Microsoft Edge':'默认浏览器';
    browserSyncStatus='未能自动打开 '+browserName+'。同步仍在等待，请手动打开已登录的'+
     (value==='tiktok.com'?' TikTok ':'抖音')+'网页，点拼图 → 黑喵下崽 → 授权并同步。';
    update();
   }
  }catch{
   if(revision!==loginRevision)break;
   browserSync.close();
   browserSyncStatus='浏览器同步组件未启动。请完整解压黑喵下崽后重试，或使用下方的应用内登录。';
   update();
  }
 }break;
 case 'prepareBrowserExtension':return prepareExtension();
 case 'openBrowserExtension':case 'copyBrowserExtensionPath':{
  let folder;
  try{folder=extensionFolder(path.join(browserFiles,'extension'),support);}
  catch{return '无法准备扩展文件夹。请检查黑喵是否完整解压，或使用独立扩展包。';}
  if(type==='copyBrowserExtensionPath'){
   clipboard.writeText(folder);
   return '路径已复制。请在浏览器选择扩展文件夹时粘贴。';
  }
  return await shell.openPath(folder)?'无法打开文件夹，请复制路径后手动选择。':'请选择已打开的整个文件夹。';
 }
 case 'forgetBrowserSync':
  loginRevision++;verifiedDrama=null;browserSync.forget();browserSyncStatus='本次扩展同步已清除。应用内登录不受影响。';update();break;
 case 'paste':await enqueue(clipboard.readText());break;
 case 'pause':paused=!paused;notice='';save();update();runNext();break;
 case 'stop':{const row=checkedRow(value);if(!row||row.finished)return;row.cancelled=true;row.finished=true;row.state='已停止';active.get(row.id)?.job.stop();save();update();runNext();break;}
 case 'retry':{
  const row=checkedRow(value);
  if(!row||row.active||!(row.failed||row.cancelled))break;
  if(paused&&shortDramaSeriesKey(row)){
   if(active.size){notice='请等当前任务结束后再单独重试。';update();break;}
   const key=shortDramaSeriesKey(row);
   resetForRetry(row);
   // 仅运行用户点选的分集，保持其余队列暂停。
   void startDownload(row,key,seriesOutputTitle(key));
   break;
  }
  resetForRetry(row);save();update();runNext();break;
 }
 case 'retrySeriesFailed':{
  if(typeof value!=='string')break;
  const queued=new Set(rows.filter(row=>(!row.finished||row.active)&&groupedWork(row)?.key===value).map(row=>row.url));
  for(const row of rows){
   if(row.failed&&!row.active&&groupedWork(row)?.key===value&&!queued.has(row.url)){
    resetForRetry(row);queued.add(row.url);
   }
  }
  if(paused)notice='已加入重试队列，点击左下角继续按钮开始下载。';
  save();update();runNext();break;
 }
 case 'remove':active.get(value)?.job.stop();rows=rows.filter(r=>r.id!==value);save();update();runNext();break;
 case 'clear':rows=rows.filter(r=>!r.finished||r.active);save();update();break;
 case 'folder':fs.mkdirSync(preferences.outputDirectory,{recursive:true});await shell.openPath(preferences.outputDirectory);break;
 case 'play':case 'reveal':{const file=knownFile(value);if(!file||!fs.existsSync(file.path)){notice='文件已被移动或删除。';update();break;}if(type==='play')await shell.openPath(file.path);else shell.showItemInFolder(file.path);break;}
 case 'chooseFolder':{if(active.size)break;const pick=await dialog.showOpenDialog(win,{title:'选择统一下载目录',defaultPath:preferences.outputDirectory,properties:['openDirectory','createDirectory']});if(!pick.canceled){preferences.outputDirectory=pick.filePaths[0];save();update();}break;}
 case 'useBrowser':preferences.useBrowser=value===true;save();update();break;
 case 'importCookie':{const pick=await dialog.showOpenDialog(win,{title:'导入本机 Netscape 格式 Cookie 文件',properties:['openFile'],filters:[{name:'Cookie文本文件',extensions:['txt']}]});
 if(!pick.canceled){const content=fs.readFileSync(pick.filePaths[0],'utf8');if(content.length>2*1024*1024||!content.includes('Netscape HTTP Cookie File')){notice='请选择 Netscape 格式的 Cookie 文本文件。';update();break;}
 const dest=path.join(support,'cookies.txt');fs.writeFileSync(dest,content,{mode:0o600});preferences.cookieFile=dest;save();update();}break;}
 case 'clearCookie':preferences.cookieFile='';try{fs.unlinkSync(path.join(support,'cookies.txt'));}catch{}save();update();break;
 }
 return snapshot();
}
app.whenReady().then(()=>{
 win=new BrowserWindow({width:960,height:650,minWidth:800,minHeight:520,title:'黑喵下崽',icon:path.join(__dirname,'icon.png'),backgroundColor:'#292929',webPreferences:{preload:path.join(__dirname,'preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true}});
 win.webContents.on('will-navigate',event=>event.preventDefault());win.webContents.setWindowOpenHandler(()=>({action:'deny'}));
 win.webContents.session.setPermissionRequestHandler((contents,permission,callback)=>callback(false));
 const page=pathToFileURL(path.join(__dirname,'index.html')).href;
 ipcMain.handle('state',(event)=>{if(event.senderFrame.url!==page)throw Error('页面无效');return snapshot();});
 ipcMain.handle('action',async(event,type,value)=>{if(event.senderFrame.url!==page)throw Error('页面无效');try{return await action(type,value);}catch{notice='操作未完成，请检查保存目录和组件后重试。';update();return snapshot();}});
 Menu.setApplicationMenu(Menu.buildFromTemplate([{label:'文件',submenu:[{label:'添加链接…',accelerator:'CmdOrCtrl+N',click:()=>win.webContents.send('show-add')},{label:'粘贴链接并下载',accelerator:'CmdOrCtrl+Shift+V',click:()=>enqueue(clipboard.readText())},{type:'separator'},{role:'quit',label:'退出'}]},{label:'编辑',submenu:[{role:'undo',label:'撤销'},{role:'redo',label:'重做'},{type:'separator'},{role:'cut',label:'剪切'},{role:'copy',label:'复制'},{role:'paste',label:'粘贴'},{role:'selectAll',label:'全选'}]},{label:'查看',submenu:[{role:'resetZoom',label:'实际大小'},{role:'zoomIn',label:'放大'},{role:'zoomOut',label:'缩小'}]}]));
 win.loadFile(path.join(__dirname,'index.html'));win.on('closed',()=>{win=null;app.quit();});runNext();
});
app.on('second-instance',()=>{if(win){if(win.isMinimized())win.restore();win.focus();}});
app.on('will-quit',()=>browserSync.forget());
app.on('before-quit',event=>{if(workers.size&&!closing){event.preventDefault();closing=true;paused=true;for(const item of workers)fs.writeFileSync(item.cancel,'stop');Promise.allSettled([...workers].map(w=>new Promise(r=>w.child.once('close',r)))).then(()=>app.quit());setTimeout(()=>{for(const w of workers){spawn('taskkill.exe',['/PID',String(w.child.pid),'/T','/F'],{windowsHide:true,stdio:'ignore'});}app.exit();},20000).unref();}});
