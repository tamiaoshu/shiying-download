'use strict';
const test=require('node:test'), assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path'), os=require('node:os');
const {EventEmitter}=require('node:events');
const {createRequire}=require('node:module');
const vm=require('node:vm');
const source=path.resolve(__dirname,'../app/main.cjs');
const localRequire=createRequire(source);
const episode=n=>({id:String(n),platform:'TikTok短剧',seriesTitle:'示例剧',
 url:'https://www.tiktok.com/shortdrama/episode/123/'+n,finished:false,active:false,files:[]});

// 在独立目录运行主进程的真实队列逻辑。窗口、下载子进程和登录均使用测试对象。
function harness(t,rows,overrides={}){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'shiying-queue-'));
 t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
 fs.writeFileSync(path.join(dir,'queue-windows.json'),JSON.stringify(rows));
 const jobs=[];
 function spawn(){
  const child=new EventEmitter();
  child.stdout=new EventEmitter();child.stdout.setEncoding=()=>{};
  child.stdin=new EventEmitter();
  child.stdin.end=data=>jobs.push({request:JSON.parse(data),finish(result){
   child.stdout.emit('data',JSON.stringify({event:'result',result:{platform:'TikTok短剧',...result}})+'\n');
   child.emit('close',result.status==='success'?0:1);
  }});
  return child;
 }
 const app={setName(){},requestSingleInstanceLock:()=>true,getPath:()=>dir,on(){},whenReady:()=>({then(){}}),getVersion:()=>'test'};
 const modules={
  'electron':{app},'node:child_process':{spawn},
  './site-session.cjs':{siteForRequest:()=>'tiktok.com',readSiteCookies:async()=>[]},
  './browser-sync.cjs':{BrowserSync:class {get(){return [{name:'fixture'}];}}},
  ...overrides,
 };
 if(overrides.electron)modules.electron={...overrides.electron,app:{...app,...overrides.electron.app}};
 const scope={__dirname:path.dirname(source),process:{env:{SHIYING_DATA:dir,PATH:''}},
  require:id=>modules[id]||localRequire(id)};
 vm.runInNewContext(fs.readFileSync(source,'utf8')+'\nthis.queue={action,snapshot,runNext};',scope);
 return {...scope.queue,jobs,dir,tick:()=>new Promise(resolve=>setImmediate(resolve))};
}

test('一键准备扩展只复制固定目录并打开管理页和离线指引，不注册授权或启动队列',async t=>{
 const calls=[],folder=path.join(os.tmpdir(),'拾影 测试','BrowserExtension-1.0.2');
 let chosen='chrome',missing=false,copyFailed=false,damaged=false,handler='msedge.exe';
 const q=harness(t,[{...episode(13),finished:true,failed:true},episode(14)],{
  electron:{
   app:{getApplicationInfoForProtocol:async()=>({path:'C:\\Browser\\'+handler})},
   clipboard:{writeText:data=>{if(copyFailed)throw Error('busy');calls.push(['copy',data]);}},
  },
  'node:child_process':{spawn:(exe,urls)=>{
   calls.push(['open',exe,...urls]);
   const child=new EventEmitter();child.unref=()=>{};
   process.nextTick(()=>child.emit('spawn'));return child;
  }},
  './browser-sync.cjs':{
   BrowserSync:class {},
   extensionFolder:()=>{if(damaged)throw Error('invalid data');return folder;},
   browserExecutable:browser=>!missing&&browser===chosen?browser+'.exe':undefined,
   registerBrowserHost:()=>calls.push(['unexpected sync']),
  },
 });
 // 安装入口只接受本机选择的浏览器，忽略来自界面的外部地址。
 for(const [choice,name] of [['default','edge'],['chrome','chrome'],['edge','edge']]){
  chosen=name;
  await q.action('selectSyncBrowser',choice);
  const result=await q.action('prepareBrowserExtension','https://example.org/');
  assert.equal(result.browser,name);assert(result.copied&&result.launched);
  assert.deepEqual(calls.shift(),['copy',folder]);
  const [kind,exe,guide,manager]=calls.shift();
  assert.equal(kind,'open');assert.equal(exe,name+'.exe');
  assert.equal(guide,require('node:url').pathToFileURL(path.resolve(__dirname,'../app/extension-setup.html')).href+'#'+name);
  assert.equal(manager,name+'://extensions/');
 }
 missing=true;copyFailed=true;
 const manual=await q.action('prepareBrowserExtension');
 assert.equal(manual.folder,folder);assert(!manual.copied&&!manual.launched);
 handler='unrelated.exe';
 await q.action('selectSyncBrowser','default');
 assert.equal((await q.action('prepareBrowserExtension')).browser,'');
 damaged=true;copyFailed=false;
 assert.match((await q.action('prepareBrowserExtension')).error,/无法准备/);
 assert.deepEqual(calls,[]);assert(q.snapshot().paused);assert.equal(q.jobs.length,0);
});

test('指定 Chrome 时只打开对应网页，找不到浏览器仍能手动确认，不自动下载',async t=>{
 const {BrowserSync}=localRequire('./browser-sync.cjs');
 const opens=[];
 let bridge,installed=false;
 const q=harness(t,[{...episode(13),finished:true,failed:true},episode(14)],{
  'node:child_process':{spawn:(path,args)=>{
   opens.push([path,...args]);
   const child=new EventEmitter();child.unref=()=>{};
   process.nextTick(()=>child.emit('spawn'));return child;
  }},
  './browser-sync.cjs':{
   BrowserSync:class extends BrowserSync{constructor(...args){super(...args);bridge=this;}},
   registerBrowserHost:async()=>{},
   browserExecutable:browser=>installed&&browser==='chrome'?'chrome.exe':undefined,
  },
 });
 t.after(()=>bridge.forget());
 await q.action('selectSyncBrowser','chrome');
 await q.action('selectSyncBrowser','invalid.exe');
 assert.equal(q.snapshot().preferences.syncBrowser,'chrome');
 await q.action('beginBrowserSync','tiktok.com');
 assert.match(q.snapshot().browserSyncStatus,/未能自动打开 Google Chrome.*手动打开/);
 assert.equal(bridge.pending.domain,'tiktok.com');assert.equal(opens.length,0);
 installed=true;
 await q.action('beginBrowserSync','tiktok.com');
 assert.deepEqual(opens,[['chrome.exe',episode(13).url]]);
 assert.match(q.snapshot().browserSyncStatus,/授权并同步/);
 assert(q.snapshot().paused);
});

test('从扩展等待切换为应用内登录，关窗验证，保留暂停队列与另一站的同步',async t=>{
 const {BrowserSync}=localRequire('./browser-sync.cjs');
 let bridge,finishLogin,signedIn=false;
 const q=harness(t,[{...episode(13),finished:true,failed:true},episode(14)],{
  './site-session.cjs':{
   siteForRequest:()=>'tiktok.com',
   openSiteLogin:()=>new Promise(resolve=>{finishLogin=resolve;}),
   readSiteCookies:async()=>signedIn?[{name:'fixture-login'}]:[],
  },
  './browser-sync.cjs':{
   BrowserSync:class extends BrowserSync{constructor(...args){super(...args);bridge=this;}},
   registerBrowserHost:async()=>{},
  }
 });
 t.after(()=>bridge.forget());
 for(const domain of ['tiktok.com','douyin.com']){
  bridge.sessions.set(domain,{expires:Date.now()+60000,cookies:[{name:'sessionid',value:'fixture',domain,path:'/'}]});
 }
 await bridge.begin('tiktok.com');
 assert.match(q.snapshot().browserSyncStatus,/拼图/);
 const first=q.action('openSiteLogin','tiktok.com');
 assert.equal(bridge.pending,null);
 assert(!fs.existsSync(path.join(q.dir,'browser-sync.json')));
 assert.match(q.snapshot().browserSyncStatus,/关闭登录窗口/);
 finishLogin({loadFailed:false});await first;
 assert.match(q.snapshot().browserSyncStatus,/尚未识别/);
 assert.equal(bridge.get('tiktok.com').length,1);
 const failed=q.action('openSiteLogin','tiktok.com');
 finishLogin({loadFailed:true});await failed;
 assert.match(q.snapshot().browserSyncStatus,/加载失败/);
 const success=q.action('openSiteLogin','tiktok.com');
 signedIn=true;finishLogin({loadFailed:false});await success;
 assert.match(q.snapshot().browserSyncStatus,/已识别.*应用内登录/);
 assert.equal(bridge.get('tiktok.com').length,0);
 assert.equal(bridge.get('douyin.com').length,1);
 assert(q.snapshot().paused);assert.equal(q.jobs.length,0);
 assert(!JSON.stringify(q.snapshot()).includes('fixture-login'));
 await q.action('retry','13');await q.tick();
 assert.equal(q.jobs.length,1);
 q.jobs[0].finish({status:'failed',error:'测试失败'});await q.tick();
 assert.match(q.snapshot().rows[0].state,/【应用内登录】/);
 assert(q.snapshot().paused);assert.equal(q.jobs.length,1);
 const stale=q.action('openSiteLogin','tiktok.com');
 await q.action('forgetBrowserSync');
 finishLogin({loadFailed:false});await stale;
 assert.match(q.snapshot().browserSyncStatus,/已清除/);
});

test('升级后单独重试第13集，保留其余33条等待任务及暂停状态',async t=>{
 const initial=[{...episode(13),finished:true,failed:true},...Array.from({length:33},(_,i)=>episode(i+14))];
 const q=harness(t,initial);
 q.runNext();await q.tick();
 assert(q.snapshot().paused);assert.equal(q.jobs.length,0);
 await q.action('retry','13');await q.tick();
 assert.equal(q.jobs.length,1);assert.equal(q.jobs[0].request.text,episode(13).url);
 q.jobs[0].finish({status:'failed',error_code:'session_required',error:'缺少网页会话'});
 await q.tick();
 assert.match(q.snapshot().rows[0].state,/扩展同步.*网页会话/);
 assert(!q.snapshot().rows[0].state.includes('fixture'));
 assert.equal(q.snapshot().rows.filter(r=>!r.finished).length,33);
 await q.action('retry','13');await q.tick();
 q.jobs[1].finish({status:'success',files:[{path:'sample.mp4'}]});await q.tick();
 assert.equal(q.jobs.length,2);assert(q.snapshot().paused);
 assert.equal(q.snapshot().rows.filter(r=>!r.finished).length,33);
 assert.equal(JSON.parse(fs.readFileSync(path.join(q.dir,'preferences.json'))).queuePaused,true);
 await q.action('pause');await q.tick();
 assert.equal(q.jobs.length,5);assert.equal(q.snapshot().paused,false);
});

test('新剧先试一集，命中本地缓存不证明远端可用，连接错误不污染剩余任务',async t=>{
 const q=harness(t,[1,2,3,4,5].map(episode));
 q.runNext();await q.tick();assert.equal(q.jobs.length,1);
 q.jobs[0].finish({status:'success',reused:true});await q.tick();
 assert.equal(q.jobs.length,2);
 q.jobs[1].finish({status:'failed',error_code:'tiktok_blocked',error:'连接中断'});await q.tick();
 assert.equal(q.jobs.length,2);assert(q.snapshot().paused);
 assert.equal(q.snapshot().rows.filter(r=>r.failed).length,1);
 assert.equal(q.snapshot().rows.filter(r=>!r.finished).length,3);
});
