// Only the isolated test process exposes lifecycle identity; the real app does not.
const fs = require('node:fs');
const path = require('node:path');
const app = require('../../server');
const info = {
  pid: process.pid, port: Number(process.env.PORT), runId: process.env.LAB10_RUN_ID,
  database: process.env.SHOPKZ_DB_PATH
};
const identityPath = path.join(path.dirname(info.database), path.basename(info.database, '.db') + '-server.json');
app.get('/__lab10/server-info', (_req, res) => res.json(info));
app.listen(info.port, () => {
  fs.writeFileSync(identityPath, JSON.stringify(info));
  console.log('Isolated Lab 10 server: ' + info.port + ', pid=' + info.pid);
});
