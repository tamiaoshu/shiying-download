'use strict';
const {packager}=require('@electron/packager');
const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),dist=path.join(root,'dist'),stage=path.join(root,'.stage');
(async()=>{
 fs.rmSync(stage,{recursive:true,force:true});
 fs.mkdirSync(stage,{recursive:true});fs.cpSync(path.join(root,'app'),path.join(stage,'app'),{recursive:true});fs.copyFileSync(path.join(root,'icon.png'),path.join(stage,'app','icon.png'));
 const browserLink=path.join(stage,'browser-link'),hostDir=path.join(browserLink,'host');
 fs.mkdirSync(hostDir,{recursive:true});
 fs.cpSync(path.join(root,'browser-extension'),path.join(browserLink,'extension'),{recursive:true});
 fs.copyFileSync(path.join(root,'browser-host','host.json'),path.join(hostDir,'host.json'));
 execFileSync('go',['build','-trimpath','-ldflags=-s -w -H=windowsgui','-o',path.join(hostDir,'ShiyingBrowserLink.exe'),path.join(root,'browser-host','main.go')],{
  env:{...process.env,GOOS:'windows',GOARCH:'amd64',CGO_ENABLED:'0'},stdio:'inherit',
 });
 const pkg=JSON.parse(fs.readFileSync(path.join(root,'package.json')));delete pkg.devDependencies;delete pkg.scripts;fs.writeFileSync(path.join(stage,'package.json'),JSON.stringify(pkg));
 fs.copyFileSync(path.join(root,'.cache','electron.zip'),path.join(root,'.cache','electron-v45.2.1-win32-x64.zip'));
 const outputs=await packager({dir:stage,name:'ShiyingDownload',platform:'win32',arch:'x64',electronVersion:'45.2.1',electronZipDir:path.join(root,'.cache'),out:dist,overwrite:true,asar:false,prune:false,appVersion:pkg.version,icon:path.join(root,'icon.ico'),win32metadata:{ProductName:'拾影下载',FileDescription:'拾影下载 Windows 桌面版',CompanyName:'Shiying',OriginalFilename:'ShiyingDownload.exe'}});
 const target=outputs[0];fs.cpSync(path.join(root,'runtime'),path.join(target,'resources','runtime'),{recursive:true});
 fs.copyFileSync(path.join(root,'README.md'),path.join(target,'使用说明.md'));
 fs.copyFileSync(path.join(root,'LICENSE'),path.join(target,'LICENSE'));
 fs.copyFileSync(path.join(root,'sources.lock.json'),path.join(target,'组件来源.json'));
 const licenseDir=path.join(target,'源码与许可');fs.mkdirSync(licenseDir,{recursive:true});
 fs.cpSync(path.join(root,'runtime/backend'),path.join(licenseDir,'backend'),{recursive:true,filter:p=>!p.includes(path.sep+'vendor')});
 fs.cpSync(path.join(root,'app'),path.join(licenseDir,'app'),{recursive:true});
 fs.cpSync(path.join(root,'browser-host'),path.join(licenseDir,'browser-host'),{recursive:true});
 fs.cpSync(path.join(root,'browser-extension'),path.join(licenseDir,'browser-extension'),{recursive:true});
 fs.copyFileSync(path.join(root,'scripts/installer.nsi'),path.join(licenseDir,'installer.nsi'));
 console.log('Windows目录包:',target);
 const owned=[];const dirs=[];function inventory(folder){for(const e of fs.readdirSync(folder,{withFileTypes:true})){const p=path.join(folder,e.name);if(e.isDirectory()){inventory(p);dirs.push(p);}else owned.push(p);}}inventory(target);
 const quote=p=>p.replaceAll('$',()=> '$$').replaceAll('\"','$\\\"');
 const manifest=owned.map(p=>'Delete \"$INSTDIR\\'+quote(path.relative(target,p).replaceAll(path.sep,'\\'))+'\"').concat(['Delete \"$INSTDIR\\Uninstall.exe\"'],dirs.map(p=>'RMDir \"$INSTDIR\\'+quote(path.relative(target,p).replaceAll(path.sep,'\\'))+'\"'),['RMDir \"$INSTDIR\"']).join('\n');
 fs.writeFileSync(path.join(root,'.stage','uninstall.nsh'),manifest);
 execFileSync('makensis',['-DVERSION='+pkg.version,'-DICONFILE='+path.join(root,'icon.ico'),'-DUNINSTALLFILES='+path.join(root,'.stage','uninstall.nsh'),'-DAPPDIR='+target,'-DOUTFILE='+path.join(dist,`拾影下载-${pkg.version}-Windows-x64-安装.exe`),path.join(root,'scripts/installer.nsi')],{stdio:'inherit'});
 execFileSync(process.env.SHIYING_PYTHON||'python3',[path.join(root,'scripts/archive.py'),target,path.join(dist,`拾影下载-${pkg.version}-Windows-x64.zip`)],{stdio:'inherit'});
})().catch(error=>{console.error(error);process.exitCode=1;});
