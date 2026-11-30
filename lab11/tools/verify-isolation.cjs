'use strict';
// Verify the safeguards before any real load. Negative cases must fail before opening a user DB.
const {spawnSync}=require('child_process');const fs=require('fs');const path=require('path');const crypto=require('crypto');
const lab=path.resolve(__dirname,'..'),root=path.dirname(lab);const protectedFiles=['shopkz.db','shopkz.db-wal','shopkz.db-shm'].map(n=>path.join(root,n)).filter(fs.existsSync);
const hashes=()=>Object.fromEntries(protectedFiles.map(p=>[path.basename(p),crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex')]));
const before=hashes();const cases=[];
for(const [label,script,value] of [['seed refuses missing path','seed.cjs',null],['seed refuses user DB','seed.cjs',path.join(root,'shopkz.db')],['server refuses user DB','test-server.cjs',path.join(root,'shopkz.db')]]){
  const env={...process.env};delete env.SHOPKZ_DB_PATH;if(value)env.SHOPKZ_DB_PATH=value;
  const result=spawnSync(process.execPath,[path.join(lab,script)],{cwd:root,env,encoding:'utf8',windowsHide:true});
  cases.push({label,exitCode:result.status,passed:result.status!==0,stderr:result.stderr});
}
const after=hashes();const evidence={at:new Date().toISOString(),cases,protectedBefore:before,protectedAfter:after,userDatabaseUnchanged:JSON.stringify(before)===JSON.stringify(after)};
fs.writeFileSync(path.join(lab,'logs','isolation-verification.json'),JSON.stringify(evidence,null,2));
console.log(JSON.stringify({cases:cases.map(({label,passed})=>({label,passed})),userDatabaseUnchanged:evidence.userDatabaseUnchanged}));
if(cases.some(c=>!c.passed)||!evidence.userDatabaseUnchanged)process.exitCode=1;
