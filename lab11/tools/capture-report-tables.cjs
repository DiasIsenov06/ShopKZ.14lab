const fs=require('fs'),path=require('path');const {pathToFileURL}=require('url');const {chromium}=require('@playwright/test');
const lab=path.resolve(__dirname,'..'),summary=JSON.parse(fs.readFileSync(path.join(lab,'summary.json'),'utf8'));
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
  const page=await browser.newPage({viewport:{width:1000,height:1100},deviceScaleFactor:2});
  const manifestPath=path.join(lab,'screenshots','manifest.json'),manifest=JSON.parse(fs.readFileSync(manifestPath,'utf8'));
  for(const id of ['load100','spike']){
    const run=summary.runs.find(x=>x.id===id);await page.goto(pathToFileURL(path.join(lab,run.directory,'locust.html')).href,{waitUntil:'load'});
    const file=`03-locust-${id}-full-statistics.png`;await page.locator('table').first().screenshot({path:path.join(lab,'screenshots',file)});
    const item=manifest.find(x=>x.path.includes(`02-locust-${id}.png`));if(item){item.path='screenshots/'+file;item.caption=`Locust 2.47.0 құралының ${id} нақты іске қосылуынан алынған толық HTTP статистика кестесі. Мәндер ramp-up және setup кіретін бүкіл іске қосуға қатысты; негізгі есептің бөлек тұрақты терезесімен араластырылмайды.`;}
  }
  fs.writeFileSync(manifestPath,JSON.stringify(manifest,null,2));console.log('Actual Locust request tables captured.');
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
