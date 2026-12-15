'use strict';

const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const test=require('node:test');
const vm=require('node:vm');
const {BrowserSync,browserExecutable,extensionFolder}=require('../app/browser-sync.cjs');
const extension=require('../browser-extension/manifest.json');
const host=require('../browser-host/host.json');

test('只查选中的浏览器，找不到 Chrome 时不擅自改用 Edge',t=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'shiying-app-'));
 t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
 const chrome=path.join(dir,'Google','Chrome','Application','chrome.exe');
 const edge=path.join(dir,'Microsoft','Edge','Application','msedge.exe');
 for(const file of [chrome,edge])fs.mkdirSync(path.dirname(file),{recursive:true});
 fs.writeFileSync(edge,'');
 assert.equal(browserExecutable('chrome',{ProgramFiles:dir}),undefined);
 assert.equal(browserExecutable('edge',{'ProgramFiles(x86)':dir}),edge);
 fs.writeFileSync(chrome,'');
 assert.equal(browserExecutable('chrome',{LOCALAPPDATA:dir}),chrome);
 assert.equal(browserExecutable('other',{ProgramFiles:dir}),undefined);
});

test('移动免安装版后仍使用同一扩展目录，目录只含扩展文件且不覆盖本地修改',t=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'shiying-extension-'));
 t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
 const src=path.join(dir,'v1'),newSrc=path.join(dir,'v2'),data=path.join(dir,'settings');
 fs.cpSync(path.join(__dirname,'../browser-extension'),src,{recursive:true});
 fs.writeFileSync(path.join(src,'unrelated.txt'),'ignored');
 const folder=extensionFolder(src,data);
 assert.deepEqual(fs.readdirSync(folder).sort(),['icon128.png','icon16.png','icon32.png','icon48.png','manifest.json','popup.css','popup.html','popup.js']);
 fs.renameSync(src,newSrc);
 assert.equal(extensionFolder(newSrc,data),folder);
 const file=path.join(folder,'popup.html');
 fs.writeFileSync(file,'test');
 assert.throws(()=>extensionFolder(newSrc,data),/扩展文件已改变/);
 assert.equal(fs.readFileSync(file,'utf8'),'test');
});

test('本机组件只接受随软件发布的扩展',()=>{
 const id=createHash('sha256').update(Buffer.from(extension.key,'base64')).digest('hex').slice(0,32)
  .replace(/[0-9a-f]/g,digit=>'abcdefghijklmnop'[parseInt(digit,16)]);
 assert.deepEqual(host.allowed_origins,['chrome-extension://'+id+'/']);
 assert.deepEqual(extension.optional_host_permissions,['https://*.douyin.com/*','https://*.tiktok.com/*']);
 assert.equal(extension.incognito,'not_allowed');
});

test('一次同步只接收已发起的站点，成功后撤销票据',async t=>{
 const folder=fs.mkdtempSync(path.join(os.tmpdir(),'shiying-browser-test-'));
 const messages=[];
 const bridge=new BrowserSync(folder,status=>messages.push(status));
 t.after(()=>{bridge.forget();fs.rmSync(folder,{recursive:true,force:true});});
 await bridge.begin('douyin.com');
 const ticket=JSON.parse(fs.readFileSync(path.join(folder,'browser-sync.json')));
 const address='http://127.0.0.1:'+ticket.port+'/sync';
 const cookie={domain:'.douyin.com',name:'sessionid',value:'fixture',path:'/',secure:true};
 const good={action:'sync',domain:'douyin.com',token:ticket.token,cookies:[cookie]};
 async function send(body,headers={}){
  return fetch(address,{method:'POST',headers:{
   authorization:'Bearer '+ticket.token,'content-type':'application/json',...headers,
  },body:JSON.stringify(body)});
 }
 assert.equal((await send(good,{origin:'https://example.org'})).status,403);
 assert.equal((await send(good,{authorization:'Bearer invalid'})).status,403);
 assert.equal((await send({...good,domain:'tiktok.com'})).status,409);
 assert.equal((await send({...good,cookies:[{...cookie,domain:'.tiktok.com'}]})).status,400);
 assert.deepEqual(bridge.get('douyin.com'),[]);
 const mixed={...good,cookies:[cookie,{...cookie,domain:'.tiktok.com'},{...cookie,name:'expired',expirationDate:1}]};
 assert.deepEqual(await (await send(mixed)).json(),{ok:true});
 assert.deepEqual(bridge.get('douyin.com').map(({domain,name})=>({domain,name})),[{domain:'.douyin.com',name:'sessionid'}]);
 assert.deepEqual(bridge.get('tiktok.com'),[]);
 assert.equal(fs.existsSync(path.join(folder,'browser-sync.json')),false);
 assert.match(messages.at(-1),/已同步/);
 bridge.forget();
 assert.deepEqual(bridge.get('douyin.com'),[]);
});

test('扩展只在点击授权后读取当前网页配置的 Cookie',async()=>{
 const button={},status={},calls=[];
 const context={URL,document:{getElementById:id=>id==='sync'?button:status},chrome:{
  tabs:{query:async()=>[{id:7,url:'https://www.tiktok.com/shortdrama/episode/42/1'}]},
  runtime:{sendNativeMessage:async(_host,request)=>{
   calls.push(request.action);
   return request.action==='prepare'?{ok:true,domain:'tiktok.com',token:'fixture'}:{ok:true};
  }},
  permissions:{
   request:async({origins})=>{calls.push(origins[0]);return true;},
   remove:async()=>{calls.push('remove');},
  },
  cookies:{
   getAllCookieStores:async()=>[{id:'other',tabIds:[3]},{id:'profile',tabIds:[7]}],
   getAll:async options=>{calls.push(options.storeId,options.url);return [];},
  },
 }};
 await vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../browser-extension/popup.js'),'utf8'),context);
 assert.deepEqual(calls,['prepare']);
 await button.onclick();
 assert.deepEqual(calls,['prepare','https://*.tiktok.com/*','profile','https://www.tiktok.com/','sync','remove']);
 assert.match(status.textContent,/同步成功/);
});

test('扩展给出可区分的本机组件错误，保持授权按钮禁用',async()=>{
 const source=fs.readFileSync(path.join(__dirname,'../browser-extension/popup.js'),'utf8');
 const examples=[
  ['Specified native messaging host not found.',/找不到黑喵组件/],
  ['Access to the specified native messaging host is forbidden.',/浏览器拒绝连接/],
  ['Native host has exited.',/黑喵组件未能响应/],
 ];
 for(const [error,expected] of examples){
  const status={},button={disabled:true};
  await vm.runInNewContext(source,{
   URL,document:{getElementById:id=>id==='sync'?button:status},
   chrome:{
    tabs:{query:async()=>[{id:7,url:'https://www.douyin.com/'}]},
    runtime:{sendNativeMessage:async()=>{throw Error(error);}},
   },
  });
  assert.match(status.textContent,expected);
  assert.equal(button.disabled,true);
 }
});
