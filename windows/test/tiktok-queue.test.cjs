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
function harness(t,rows){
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
 };
 const scope={__dirname:path.dirname(source),process:{env:{SHIYING_DATA:dir,PATH:''}},
  require:id=>modules[id]||localRequire(id)};
 vm.runInNewContext(fs.readFileSync(source,'utf8')+'\nthis.queue={action,snapshot,runNext};',scope);
 return {...scope.queue,jobs,dir,tick:()=>new Promise(resolve=>setImmediate(resolve))};
}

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
