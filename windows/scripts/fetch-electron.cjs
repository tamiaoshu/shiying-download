const {downloadArtifact}=require('@electron/get');
downloadArtifact({version:'45.2.1',platform:'win32',arch:'x64',artifactName:'electron'}).then(p=>console.log(p)).catch(e=>{console.error(e.message);process.exitCode=1});
