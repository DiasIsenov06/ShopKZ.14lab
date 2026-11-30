'use strict';
// A separate loopback listener. The application and user's database are untouched.
const fs = require('fs');
const path = require('path');
const http = require('http');
const runtime = fs.realpathSync(path.join(__dirname, 'runtime'));
const requested = process.env.SHOPKZ_DB_PATH;
if (!requested) throw new Error('Explicit SHOPKZ_DB_PATH is required');
const database = fs.realpathSync(path.resolve(requested));
const relative = path.relative(runtime, database);
if (!relative || relative.startsWith('..') || path.isAbsolute(relative) || path.basename(database) === 'shopkz.db') throw new Error('Unsafe database path');
process.env.SHOPKZ_DB_PATH = database;
const app = require('../server');
const db = require('../db');
const actual = db.pragma('database_list');
if (fs.realpathSync(actual.find(x => x.name === 'main').file) !== database) throw new Error('Database path mismatch');
const access = fs.createWriteStream(process.env.LAB11_ACCESS_LOG, { flags: 'a' });
const server = http.createServer((req, res) => {
  const start = process.hrtime.bigint();
  res.on('finish', () => access.write(JSON.stringify({at:new Date().toISOString(),method:req.method,url:req.url,status:res.statusCode,ms:Number(process.hrtime.bigint()-start)/1e6})+'\n'));
  app(req,res);
});
server.listen(Number(process.env.PORT || 3111), '127.0.0.1', () => console.log(JSON.stringify({event:'ready',pid:process.pid,host:'127.0.0.1',port:server.address().port,databaseList:actual,users:db.prepare('SELECT count(*) n FROM users').get().n,products:db.prepare('SELECT count(*) n FROM products').get().n})));
let closing=false;
function stop(){if(closing)return;closing=true;server.close(()=>{db.close();access.end(()=>process.exit(0));});setTimeout(()=>process.exit(0),3000).unref();}
process.on('SIGTERM',stop);process.on('SIGINT',stop);process.on('SIGBREAK',stop);
process.stdin.setEncoding('utf8');process.stdin.on('data',data=>{if(data.includes('stop'))stop();});
