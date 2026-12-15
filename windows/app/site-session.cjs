'use strict';

const {BrowserWindow,session}=require('electron');

const sites={
 'douyin.com':{name:'抖音',url:'https://www.douyin.com/'},
 'tiktok.com':{name:'TikTok',url:'https://www.tiktok.com/'},
};
const windows=new Map();

function belongs(host,domain){
 return host===domain||host.endsWith('.'+domain);
}

function officialURL(raw,domain){
 try{
  const url=new URL(raw);
  return url.protocol==='https:'&&!url.username&&!url.password&&!url.port&&belongs(url.hostname,domain);
 }catch{return false;}
}

function siteForRequest(request){
 if(!['tiktok_series','video_collection','download'].includes(request.mode))return undefined;
 if(typeof request.text!=='string')return undefined;
 const links=request.text.match(/https:\/\/[^\s<>"]+/g)||[];
 if(request.mode==='tiktok_series')return links.length&&links.every(url=>officialURL(url,'tiktok.com'))?'tiktok.com':undefined;
 const domains=Object.keys(sites).filter(domain=>links.some(url=>officialURL(url,domain)||
  (domain==='douyin.com'&&officialURL(url,'iesdouyin.com'))));
 return domains.length===1?domains[0]:undefined;
}

function siteSession(domain){
 return session.fromPartition('persist:shiying-site-'+domain);
}

function openSiteLogin(domain,parent,target){
 if(!Object.hasOwn(sites,domain))return;
 const old=windows.get(domain);
 if(old&&!old.page.isDestroyed()){old.page.focus();return old.closed;}
 const site=sites[domain],profile=siteSession(domain);
 profile.setPermissionCheckHandler(()=>false);
 profile.setPermissionRequestHandler((_contents,_permission,done)=>done(false));
 const blockDownload=event=>event.preventDefault();
 profile.on('will-download',blockDownload);
 const page=new BrowserWindow({
  title:'黑喵下崽 · 登录'+site.name,parent,width:1000,height:760,
  webPreferences:{session:profile,sandbox:true,contextIsolation:true,nodeIntegration:false},
 });
 // 只回传窗口是否正常加载。关窗后由主进程核对当前站点的登录状态。
 let loadFailed=false;
 const closed=new Promise(resolve=>page.once('closed',()=>{
  profile.removeListener('will-download',blockDownload);
  windows.delete(domain);
  resolve({loadFailed});
 }));
 windows.set(domain,{page,closed});
 page.webContents.on('did-fail-load',(_event,code,_message,_url,mainFrame)=>{
  if(mainFrame&&code!==-3)loadFailed=true;
 });
 page.webContents.on('did-finish-load',()=>{loadFailed=false;});
 const restrict=event=>{if(!officialURL(event.url,domain))event.preventDefault();};
 page.webContents.on('will-navigate',restrict);
 page.webContents.on('will-redirect',restrict);
 page.webContents.setWindowOpenHandler(({url})=>{
  if(officialURL(url,domain))void page.loadURL(url).catch(()=>{});
  return {action:'deny'};
 });
 void page.loadURL(officialURL(target,domain)?target:site.url).catch(()=>{});
 return closed;
}

async function readSiteCookies(domain){
 if(!domain)return [];
 const all=await siteSession(domain).cookies.get({url:sites[domain].url});
 const cookies=all.filter(cookie=>belongs((cookie.domain||'').replace(/^\./,''),domain));
 // 保留用户主动登录后建立的独立会话。匿名浏览产生的 Cookie 不覆盖已有登录来源。
 if(!cookies.some(cookie=>cookie.value&&/^(sessionid(?:_ss)?|sid_tt|sid_guard)$/.test(cookie.name)))return [];
 return cookies.map(({name,value,domain,path,secure,expirationDate})=>({name,value,domain,path,secure,expirationDate}));
}

module.exports={siteForRequest,openSiteLogin,readSiteCookies};
