const fs = require('node:fs');
const path = require('node:path');

module.exports = async function () {
  const runId = process.env.LAB10_RUN_ID;
  if (!/^[a-zA-Z0-9_-]+$/.test(runId || '')) throw new Error('Missing test run identity');
  const directory = path.join(__dirname, '..', 'runs', runId, 'databases');
  for (const name of fs.readdirSync(directory).filter(name => name.endsWith('-server.json'))) {
    const info = JSON.parse(fs.readFileSync(path.join(directory, name), 'utf8'));
    if (info.runId !== runId || !Number.isSafeInteger(info.pid) || info.pid <= 0 || info.port < 3100 || info.port > 3104) throw new Error('Unexpected test server identity');
    try {
      const response = await fetch('http://localhost:' + info.port + '/__lab10/server-info', { signal: AbortSignal.timeout(2000) });
      const live = await response.json();
      if (live.pid !== info.pid || live.runId !== runId || live.database !== info.database) throw new Error('Test server identity mismatch');
      // Native direct termination avoids Windows taskkill /T hanging in restricted sessions.
      process.kill(info.pid);
    } catch (error) {
      if (error.message === 'Test server identity mismatch') throw error;
      console.warn('Test server shutdown: ' + error.message);
    }
  }
};
