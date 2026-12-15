'use strict';

const {execFile}=require('node:child_process');
const {randomBytes,timingSafeEqual}=require('node:crypto');
const fs=require('node:fs');
const http=require('node:http');
const path=require('node:path');
const {promisify}=require('node:util');

const run=promisify(execFile);
const hostName='com.shiying.download.browser';
const sites={'douyin.com':'抖音','tiktok.com':'TikTok'};
const maxBody=128*1024;
const ticketLifetime=5*60*1000;
const sessionLifetime=12*60*60*1000;

function browserExecutable(browser,env=process.env){
 const parts=browser==='chrome'?['Google','Chrome','Application','chrome.exe']:
  browser==='edge'?['Microsoft','Edge','Application','msedge.exe']:null;
 if(!parts)return;
 for(const base of [env.ProgramFiles,env['ProgramFiles(x86)'],env.LOCALAPPDATA]){
  if(!base||!path.isAbsolute(base))continue;
  const exe=path.join(base,...parts);
  if(fs.statSync(exe,{throwIfNoEntry:false})?.isFile())return exe;
 }
}

// 用户点安装指引时才准备静态文件。免安装版移动后，浏览器仍可从固定位置加载。
function extensionFolder(source,support){
 const manifest=JSON.parse(fs.readFileSync(path.join(source,'manifest.json'),'utf8'));
 if(!/^\d+(?:\.\d+){0,3}$/.test(manifest.version))throw Error('扩展版本无效');
 const folder=path.join(support,'BrowserExtension-'+manifest.version);
 fs.mkdirSync(folder,{recursive:true});
 if(!fs.lstatSync(folder).isDirectory())throw Error('扩展目录无效');
 for(const name of ['manifest.json','popup.html','popup.js','popup.css','icon16.png','icon32.png','icon48.png','icon128.png']){
  const src=path.join(source,name),dest=path.join(folder,name);
  const existing=fs.lstatSync(dest,{throwIfNoEntry:false});
  if(!existing)fs.copyFileSync(src,dest,fs.constants.COPYFILE_EXCL);
  else if(!existing.isFile()||existing.size!==fs.statSync(src).size||
          !fs.readFileSync(dest).equals(fs.readFileSync(src)))throw Error('扩展文件已改变');
 }
 return folder;
}

async function registerBrowserHost(manifest){
 if(!fs.existsSync(manifest))throw Error('找不到浏览器同步组件');
 const keys=['Google\\Chrome','Microsoft\\Edge'];
 await Promise.all(keys.map(browser=>run('reg.exe',[
  'add','HKCU\\Software\\'+browser+'\\NativeMessagingHosts\\'+hostName,
  '/ve','/t','REG_SZ','/d',manifest,'/f',
 ],{windowsHide:true})));
}

function acceptedCookies(domain,cookies){
 if(!Array.isArray(cookies)||cookies.length>200)return [];
 const accepted=[];
 const now=Date.now()/1000;
 for(const cookie of cookies){
  if(!cookie||typeof cookie.domain!=='string'||typeof cookie.name!=='string'||typeof cookie.value!=='string')continue;
  const host=cookie.domain.replace(/^\./,'');
  if(host!==domain&&host!=='www.'+domain)continue;
  if(!/^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$/.test(cookie.name)||/[\r\n;]/.test(cookie.value))continue;
  if(typeof cookie.path!=='string'||!cookie.path.startsWith('/')||cookie.path.startsWith('//'))continue;
  const expiry=cookie.expirationDate;
  if(expiry!==undefined&&(!Number.isFinite(expiry)||expiry<=now))continue;
  accepted.push({domain:cookie.domain,name:cookie.name,value:cookie.value,path:cookie.path,secure:cookie.secure===true,expirationDate:expiry});
 }
 return accepted.some(cookie=>cookie.value&&/^(sessionid(?:_ss)?|sid_tt|sid_guard)$/.test(cookie.name))?accepted:[];
}

function finish(response,code,details){
 response.writeHead(code,{'Content-Type':'application/json','Cache-Control':'no-store'});
 response.end(JSON.stringify(details));
}

class BrowserSync {
 constructor(directory,onStatus){
  this.ticketPath=path.join(directory,'browser-sync.json');
  this.onStatus=onStatus;
  this.sessions=new Map();
 }

 get(domain){
  const saved=this.sessions.get(domain);
  if(!saved)return [];
  const cookies=saved.expires>Date.now()?acceptedCookies(domain,saved.cookies):[];
  if(!cookies.length)this.sessions.delete(domain);
  return cookies;
 }

 forget(domain){
  if(domain===undefined)this.sessions.clear();
  else this.sessions.delete(domain);
  if(domain===undefined||this.pending?.domain===domain)this.close();
 }

 close(){
  const pending=this.pending;
  if(!pending)return;
  this.pending=null;
  clearTimeout(pending.timeout);
  if(pending.server.listening)pending.server.close();
  try{fs.unlinkSync(this.ticketPath);}catch{}
 }

 async begin(domain){
  if(!Object.hasOwn(sites,domain))return;
  this.close();
  const token=randomBytes(32).toString('hex');
  const expires=Date.now()+ticketLifetime;
  const server=http.createServer((request,response)=>this.receive(pending,request,response));
  server.requestTimeout=8000;
  server.headersTimeout=8000;
  const pending={domain,token,expires,server};
  this.pending=pending;
  try{
   await new Promise((resolve,reject)=>{
    server.once('error',reject);
    server.listen(0,'127.0.0.1',resolve);
   });
   if(this.pending!==pending){server.close();return;}
   const {port}=server.address();
   fs.writeFileSync(this.ticketPath,JSON.stringify({domain,token,port,expires}),{mode:0o600});
   pending.timeout=setTimeout(()=>{
    this.close();
    this.onStatus('同步已过期，请重新发起。');
   },ticketLifetime);
   pending.timeout.unref();
   this.onStatus('请在 5 分钟内到'+sites[domain]+' 网页点拼图 → 黑喵下崽 → 授权并同步。拼图里没有黑喵时，请点「安装浏览器扩展」。');
  }catch(error){
   if(this.pending===pending)this.close();
   throw error;
  }
 }

 async receive(pending,request,response){
  const address=pending.server.address();
  const expected=Buffer.from('Bearer '+pending.token);
  const auth=Buffer.from(request.headers.authorization||'');
  if(this.pending!==pending||pending.expires<=Date.now()||request.method!=='POST'||request.url!=='/sync'||
     !address||request.headers.host!=='127.0.0.1:'+address.port||request.headers.origin||
     auth.length!==expected.length||!timingSafeEqual(auth,expected)){
   finish(response,403,{ok:false,reason:'inactive'});
   return;
  }
  const chunks=[];
  let length=0;
  try{
   for await(const chunk of request){
    length+=chunk.length;
    if(length>maxBody){finish(response,413,{ok:false,reason:'invalid'});return;}
    chunks.push(chunk);
   }
   const body=JSON.parse(Buffer.concat(chunks).toString('utf8'));
   if(this.pending!==pending||pending.expires<=Date.now()||
      body?.action!=='sync'||body.domain!==pending.domain||body.token!==pending.token){
    finish(response,409,{ok:false,reason:'inactive'});
    return;
   }
   const cookies=acceptedCookies(pending.domain,body.cookies);
   if(!cookies.length){finish(response,400,{ok:false,reason:'login'});return;}
   this.sessions.set(pending.domain,{expires:Date.now()+sessionLifetime,cookies});
   finish(response,200,{ok:true});
   this.close();
   this.onStatus(pending.domain==='tiktok.com'
    ?'TikTok 登录已同步。尚未验证分集下载，请先重试一集。'
    :sites[pending.domain]+'已同步，可以重试。');
  }catch{
   if(!response.headersSent)finish(response,400,{ok:false,reason:'invalid'});
  }
 }
}

module.exports={BrowserSync,registerBrowserHost,browserExecutable,extensionFolder};
