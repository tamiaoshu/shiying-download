const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('shiying',{
 state:()=>ipcRenderer.invoke('state'),
 action:(type,value)=>ipcRenderer.invoke('action',type,value),
 onState:callback=>{ipcRenderer.on('state',(_event,data)=>callback(data));},
 onAdd:callback=>{ipcRenderer.on('show-add',()=>callback());}
});
