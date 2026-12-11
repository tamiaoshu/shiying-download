// SPDX-License-Identifier: GPL-3.0-only
// 拾影适配：官方 App 元数据、匿名播放设备、指定分集下载及 MP4 解密。
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const dns = require('node:dns');
const { pipeline } = require('node:stream/promises');
const axios = require('axios');
const app = require('./app-source');
const native = require('./hongguo');
const { webMediaRequestOptions, isPublicAddress } = require('./web-media-guard');

const send = (event, values={}) => process.stdout.write(JSON.stringify({event,...values})+'\n');
const mediaDomains=['qznovelvod.com','fqnovelvod.com','douyinvod.com'];
const allowedMedia=host=>mediaDomains.some(d=>host===d||host.endsWith('.'+d));
const mediaDns=new Map();
async function realMediaAddress(host) {
  if(!allowedMedia(host))throw new Error('不支持的媒体域名');
  const cached=mediaDns.get(host);
  if(cached&&cached.expires>Date.now())return cached.addresses;
  const addresses=await Promise.any(['https://1.1.1.1/dns-query','https://223.5.5.5/resolve'].map(async origin=>{
    const response=await fetch(origin+'?name='+encodeURIComponent(host)+'&type=A',{headers:{Accept:'application/dns-json'},signal:AbortSignal.timeout(4000)});
    if(!response.ok)throw new Error('媒体 DNS 失败');
    const data=await response.json();const answer=(data.Answer||[]).filter(x=>x.type===1);
    if(data.Status!==0||!answer.length||answer.some(x=>!isPublicAddress(x.data)))throw new Error('媒体 DNS 未返回公网地址');
    return answer.map(x=>({address:x.data,family:4}));
  }));
  mediaDns.set(host,{addresses,expires:Date.now()+60000});return addresses;
}
function mediaRequestOptions(url) {
  const guarded=webMediaRequestOptions(url);
  const original=guarded.lookup;
  return {...guarded,lookup(host,options,callback){
    if(!allowedMedia(host))return original(host,options,callback);
    const settings=typeof options==='number'?{family:options}:options||{};
    const finish=rows=>settings.all?callback(null,rows):callback(null,rows[0].address,rows[0].family);
    dns.lookup(host,{...settings,all:true},(error,rows)=>{
      if(error)return callback(error);
      if(rows.length&&rows.every(row=>isPublicAddress(row.address)))return finish(rows);
      // 仅替换官方媒体域名的纯 Fake-IP 解析，其他私网结果仍拒绝。
      if(rows.length&&rows.every(row=>isPublicAddress(row.address)||row.family===4&&/^198\.(18|19)\./.test(row.address)))return realMediaAddress(host).then(finish,callback);
      callback(new Error('媒体域名没有有效公网地址'));
    });
  }};
}
function allowedPage(host) { return ['fqnovel.com','fanqienovel.com','snssdk.com','hongguoduanju.com'].some(domain=>host===domain||host.endsWith('.'+domain)); }
function safeName(value) {
  let name='';
  for (const ch of String(value).replace(/[\x00-\x1f<>:"/\\|?*]/g,' ').trim()) {
    if(Buffer.byteLength(name+ch)>150)break;
    name+=ch;
  }
  return name||'红果短剧';
}
function parseEpisode(u) {
  const value = u.searchParams.get('episode') || u.searchParams.get('episode_index') || u.searchParams.get('vid_index');
  if(value!==null&&!/^[1-9]\d{0,3}$/.test(value))throw new Error('指定集号无效');
  return value ? Number(value) : null;
}
async function resolve(raw) {
  if(typeof raw!=='string'||raw.length>8192)throw new Error('红果链接无效');
  if(/^\d{6,30}$/.test(raw))return {sid:raw,episode:null,vid:null};
  let u=new URL(raw);
  // 应用内部任务地址只携带用户明确输入的剧集号，不发起协议地址网络请求。
  if(u.protocol==='hongguo:') {
    const match=u.pathname.match(/^\/(\d{6,30})\/?$/);
    if(u.hostname!=='series'||!match||u.username||u.password||u.port||u.hash||
       [...u.searchParams.keys()].some(key=>key!=='episode')||u.searchParams.getAll('episode').length>1)
      throw new Error('红果内部任务地址无效');
    if(u.searchParams.has('episode')&&!/^[1-9]\d{0,3}$/.test(u.searchParams.get('episode')))
      throw new Error('指定集号无效');
    return {sid:match[1],episode:parseEpisode(u),vid:null};
  }
  if(!['http:','https:'].includes(u.protocol)||u.username||u.password||!allowedPage(u.hostname)||u.port)throw new Error('不支持的红果分享地址');
  const episode=parseEpisode(u);
  const vid=u.searchParams.get('vid')||u.pathname.match(/^\/player\/\d+\/(\d+)\/?$/)?.[1]||null;
  if(vid&&!/^\d{1,30}$/.test(vid))throw new Error('红果单集编号无效');
  // 上游解析器只接收已检查的红果分享入口，获取剧集号时不发送账号信息。
  const sid=await native.resolveSeriesId(u.href);
  return {sid,episode,vid};
}
async function download(info, episode, request, work) {
  send('stage',{message:`正在获取红果第 ${episode.index} 集…`});
  const media=await app.fetchAppPlayUrl(episode.vid,{quality:request.quality||'auto'});
  const variants=media.variants?.length?media.variants:[media];
  let lastError;
  for(const variant of variants.slice(0,2)) {
    const parsed=new URL(variant.url);
    if(parsed.protocol!=='https:'||!allowedMedia(parsed.hostname))throw new Error('红果返回了不支持的媒体地址');
    const encoded=path.join(work,episode.vid+'.media');
    try {
      const response=await axios.get(variant.url,{
        ...mediaRequestOptions(variant.url),
        headers:{'User-Agent':variant.userAgent||native.UA,'Referer':native.VIDEO_REFERER},
        responseType:'stream',timeout:30000,maxRedirects:0,
        maxContentLength:2*1024*1024*1024,
        signal:AbortSignal.timeout(240000),
      });
      let bytes=0,lastBytes=0,last=Date.now();
      response.data.on('data',chunk=>{
        bytes+=chunk.length;
        if(bytes>512*1024*1024){response.data.destroy(new Error('单集文件超过处理上限'));return;}
        const now=Date.now();
        if(now-last>=400){send('progress',{downloaded:bytes,speed:(bytes-lastBytes)*1000/(now-last)});last=now;lastBytes=bytes;}
      });
      await pipeline(response.data,fs.createWriteStream(encoded,{mode:0o600,flags:'w'}));
      if(!bytes)throw new Error('媒体文件为空');
      send('stage',{message:`正在整理红果第 ${episode.index} 集…`});
      let name=safeName(info.title)+` 第${episode.index}集 [${episode.vid}].mp4`;
      let destination=path.join(request.output,name),suffix=2;
      while(fs.existsSync(destination))destination=path.join(request.output,name.replace(/\.mp4$/,` (${suffix++}).mp4`));
      const completed=path.join(work,'completed-'+episode.vid+'.mp4');
      if(variant.contentKey)native.decryptMp4File(encoded,completed,Buffer.from(variant.contentKey,'hex'));
      else fs.copyFileSync(encoded,completed);
      try { fs.renameSync(completed,destination); }
      catch(error) {
        if(error.code!=='EXDEV')throw error;
        fs.copyFileSync(completed,destination,fs.constants.COPYFILE_EXCL);
        fs.unlinkSync(completed);
      }
      return destination;
    } catch(error) { lastError=error; }
    finally {if(fs.existsSync(encoded))fs.unlinkSync(encoded);}
  }
  throw lastError||new Error('媒体下载失败');
}
async function main(request) {
  const target=await resolve(request.url);
  send('stage',{message:'正在获取红果剧集与分集信息…'});
  const info=await app.fetchAppEpisodes(target.sid);
  let episodes=info.episodes;
  if(request.episode!==undefined) {
    if(!Number.isInteger(request.episode)||request.episode<1||request.episode>2000)throw new Error('指定集号无效');
    episodes=episodes.filter(e=>e.index===request.episode);
  }
  if(target.episode)episodes=episodes.filter(e=>e.index===target.episode);
  if(target.vid)episodes=episodes.filter(e=>e.vid===target.vid);
  if(!episodes.length)throw new Error('未找到指定分集');
  if(request.mode==='metadata'){send('metadata',{title:info.title,series_id:info.series_id,episodes});return;}
  fs.mkdirSync(request.output,{recursive:true,mode:0o700});
  const work=fs.mkdtempSync(path.join(os.tmpdir(),'shiying-hongguo-'));
  const files=[];
  try {
    for(const [index,episode] of episodes.entries()) {
      send('stage',{message:`红果 ${info.title}：第 ${episode.index} 集（${index+1}/${episodes.length}）`});
      files.push(await download(info,episode,request,work));
      send('file',{path:files[files.length-1],episode:episode.index});
    }
    send('done',{files,title:info.title,total:episodes.length});
  } finally {fs.rmSync(work,{recursive:true,force:true});}
}
if(require.main===module) {
  let body='';process.stdin.setEncoding('utf8');process.stdin.on('data',chunk=>{body+=chunk;if(body.length>100000)process.exit(2)});
  process.stdin.on('end',()=>main(JSON.parse(body)).catch(error=>{
    const code=String(error.code||'');
    let message=code==='DEVICE_REGISTRATION_FAILED'?'红果匿名播放设备注册失败，请稍后重试。':
      ['BUSINESS_REJECTED','MISSING_MODEL','NO_COMPATIBLE_SOURCE','QUALITY_UNAVAILABLE'].includes(code)?'红果未提供所选分集的可下载视频，请确认该集当前可播放。':
      ['ETIMEDOUT','ECONNABORTED'].includes(code)?'红果网络请求超时，请稍后重试。':
      code==='EMPTY_RESPONSE'?'红果接口返回空响应，当前版本暂不能取得该集。':
      '红果解析或下载未完成，请检查分享链接、分集及网络。';
    send('error',{message,code:code||'HONGGUO_FAILED'});process.exitCode=1;
  }));
}
module.exports={resolve,main,safeName};
