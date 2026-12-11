const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../app/index.html'),'utf8');
test('图标引用与操作控件不共享编号',()=>{
 const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
 assert.equal(new Set(ids).size,ids.length,'重复编号会使任务列表或按钮指向SVG图标');
 for(const ref of html.matchAll(/href="#([^"]+)"/g))assert(ids.includes(ref[1]),ref[1]);
 for(const control of ['search','paste','pause','folder','settings'])assert(html.includes('id="'+control+'"'));
});
