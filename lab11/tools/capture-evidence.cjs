'use strict';
// Capture actual browser screens after load has stopped; never generate screenshots from invented data.
const fs=require('fs');const path=require('path');const {pathToFileURL}=require('url');const {spawn,spawnSync}=require('child_process');const {chromium}=require('@playwright/test');
const lab=path.resolve(__dirname,'..');const root=path.dirname(lab);
const summaryArgument=process.argv.indexOf('--summary');
const summaryPath=summaryArgument>=0?path.resolve(process.argv[summaryArgument+1]):path.join(lab,'summary.json');
const summary=JSON.parse(fs.readFileSync(summaryPath,'utf8'));
const screenshotDir=path.join(lab,'screenshots');fs.mkdirSync(screenshotDir,{recursive:true});
const runtime=path.join(lab,'runtime','screenshots-'+Date.now());fs.mkdirSync(runtime,{recursive:true});
const port=3112;const env={...process.env,SHOPKZ_DB_PATH:path.join(runtime,'test.sqlite'),LAB11_FIXTURE:path.join(runtime,'fixture.json'),PORT:String(port),LAB11_ACCESS_LOG:path.join(lab,'logs','screenshot-server-access.jsonl'),SESSION_SECRET:'lab11-screenshot-only'};
const seed=spawnSync(process.execPath,[path.join(lab,'seed.cjs')],{cwd:root,env,encoding:'utf8',windowsHide:true});
fs.writeFileSync(path.join(lab,'logs','screenshot-seed.log'),seed.stdout+'\n'+seed.stderr);
if(seed.status!==0)throw new Error('Screenshot seed failed');
const stdout=fs.openSync(path.join(lab,'logs','screenshot-server-stdout.log'),'w');const stderr=fs.openSync(path.join(lab,'logs','screenshot-server-stderr.log'),'w');
const server=spawn(process.execPath,[path.join(lab,'test-server.cjs')],{cwd:root,env,stdio:['pipe',stdout,stderr],windowsHide:true});
let browser;const shots=[];
const wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
  try{
    for(let i=0;i<60;i++){try{const response=await fetch('http://127.0.0.1:'+port+'/api/products');if(response.ok)break;}catch{}await wait(200);}
    browser=await chromium.launch({channel:'msedge',headless:true});
    const page=await browser.newPage({viewport:{width:1000,height:760},deviceScaleFactor:2,locale:'ru-RU'});
    await page.goto('http://127.0.0.1:'+port,{waitUntil:'networkidle'});
    await page.screenshot({path:path.join(screenshotDir,'01-shopkz-test-instance.png')});
    shots.push({path:'screenshots/01-shopkz-test-instance.png',caption:'ShopKZ дүкенінің жеке тест данасы 127.0.0.1:3112 портында ашылды. Скриншот жүктеме өлшемі аяқталғаннан кейін алынды.'});
    for(const id of ['load50','load100','spike','smoke']){
      const run=summary.runs.find(r=>r.id===id);if(!run)continue;
      const html=path.join(lab,run.directory,'locust.html');if(!fs.existsSync(html))continue;
      await page.goto(pathToFileURL(html).href,{waitUntil:'load'});await page.waitForTimeout(1500);
      const name=`02-locust-${id}.png`;await page.screenshot({path:path.join(screenshotDir,name)});
      shots.push({path:'screenshots/'+name,caption:`Locust ${summary.environment.locust} құралының ${id} нақты іске қосылуы үшін жасаған HTML есебі. Бұл экранның жинақталған мәндері негізгі есептегі бөлек тұрақты өлшеу терезесінен өзгеше болуы мүмкін.`});
    }
    fs.writeFileSync(path.join(lab,'screenshots','manifest.json'),JSON.stringify(shots,null,2));
    console.log(JSON.stringify({screenshots:shots,serverPid:server.pid,port}));
  }finally{
    if(browser)await browser.close();
    server.stdin.write('stop\n');server.stdin.end();
    await Promise.race([new Promise(r=>server.once('exit',r)),wait(6000)]);
    if(server.exitCode===null)server.kill();
    fs.closeSync(stdout);fs.closeSync(stderr);
    fs.writeFileSync(path.join(lab,'logs','screenshot-cleanup.json'),JSON.stringify({pid:server.pid,exitCode:server.exitCode,onlyOwnedServer:true}));
  }
})().catch(error=>{fs.writeFileSync(path.join(lab,'logs','screenshot-error.log'),error.stack);console.error(error);process.exitCode=1;});
