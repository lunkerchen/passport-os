// Switching a stored photo between color and monochrome must not need a new upload.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('main/apps/home/phone_setup.html','utf8');
const algorithm=html.slice(html.indexOf('function portraitLocalContrast('),html.indexOf('async function imageFile('));
const save=html.slice(html.indexOf('async function save(){'),html.indexOf("$('save').onclick="));
assert.ok(html.indexOf('id="portraitModeMono"')<html.indexOf('id="photoTools"'),'mode must be available without choosing a photo');
const elements=new Map(),posts=[];
const $=id=>{if(!elements.has(id))elements.set(id,{value:'',getContext:()=>({createImageData:()=>({data:new Uint8ClampedArray(96*138*4)}),putImageData(){}})});return elements.get(id)};
const PT37=8+96*138*17/8;
let stored=new Uint8Array(PT37).fill(255);stored.set([80,84,51,55,0,100,0,0]);stored.set([0x00,0xf8],8);
const original=new Uint8Array(stored);let readFailure=false,gate=null,failUpload=false;
const context=vm.createContext({$,PORTRAIT:{w:96,h:138},portrait:null,storedPortrait:null,portraitMono:0,portraitModeDirty:false,portraitStyle:0,portraitStyles:[],portraitStyleInputs:[],portraitPreparedCache:null,portraitPalette:[0,1,2,255],portraitSubjectPalette:[30,90,170,255],window:{__T:42},AbortController,setTimeout,clearTimeout,
 say(id,text){$(id).textContent=text},imageLoading:0,cardBusy:false,verified:false,hasSaved:true,cards:[],loadedProfile:{},step(){},renderCards(){},pendingMuseConfig:()=>false,saveCards:async()=>{},bytes:s=>Buffer.byteLength(s||''),selectedCityProfile:()=>({}),
 fetch:async()=>{if(gate)await gate;if(readFailure)throw Error('offline');return {ok:true,arrayBuffer:async()=>stored.slice().buffer}},
 api:async(path,body)=>{if(path==='/api/avatar'){posts.push(body);if(failUpload)throw Error('upload failed');stored=new Uint8Array(body)}return {ok:true}}
});
vm.runInContext(algorithm+'\n'+save,context);
const choose=mono=>$(mono?'portraitModeMono':'portraitModeColor').onchange();
(async()=>{
 await context.loadStoredPortrait(true);
 assert.equal($('portraitModeRow').hidden,false);assert.equal($('portraitModeColor').checked,true);
 await context.save();assert.equal(posts.length,0,'an untouched portrait is not uploaded again');
 assert.equal(context.portraitColor(context.portraitPacked(),0),0xff0000);
 choose(1);assert.equal(posts.length,0,'switching only previews until save');
 assert.equal(context.portraitColor(context.portraitPacked(),0),90,'red is level 1, as on the device');
 await context.save();assert.equal(stored[4],1);assert.deepEqual(stored.slice(5),original.slice(5),'colors are kept');
 await context.loadStoredPortrait(true);assert.equal($('portraitModeMono').checked,true);
 choose(0);failUpload=true;await context.save();assert.equal(context.portraitModeDirty,true,'a failed save keeps the choice');
 failUpload=false;await context.save();assert.deepEqual(stored,original);
 const writes=posts.length;readFailure=true;await context.loadStoredPortrait(true);
 assert.equal($('portraitModeRow').hidden,true);await context.save();assert.equal(posts.length,writes,'a read failure must not replace the portrait');
 readFailure=false;stored=new Uint8Array(6664);stored.set([80,84,51,54,1]);await context.loadStoredPortrait(true);
 assert.equal($('portraitModeRow').hidden,true,'theme styles have no original colors to switch back to');
 stored=original;let release;gate=new Promise(resolve=>{release=resolve});
 const pending=context.loadStoredPortrait(true);context.portrait={};release();await pending;
 assert.equal(context.storedPortrait,null,'a late response cannot replace a newly selected photo');
 console.log('Phone portrait modes: no-reupload save, restore, color preservation, failures and late response PASS');
})().catch(error=>{console.error(error);process.exitCode=1});
