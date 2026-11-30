// Creates disposable Lab 11 users in an explicitly selected, isolated SQLite DB.
// Never falls back to the application's user database.
'use strict';
const fs = require('fs');
const path = require('path');
const bcrypt = require('bcryptjs');

const runtime = path.resolve(__dirname, 'runtime');
fs.mkdirSync(runtime, { recursive: true });
const runtimeReal = fs.realpathSync(runtime);
const requested = process.env.SHOPKZ_DB_PATH;
if (!requested) throw new Error('SHOPKZ_DB_PATH is required; the user database must never be used.');
const dbPath = path.resolve(requested);
const relative = path.relative(runtime, dbPath);
if (!relative || relative.startsWith('..') || path.isAbsolute(relative) || path.basename(dbPath).toLowerCase() === 'shopkz.db') {
  throw new Error('Test database must be a named file inside lab11/runtime, other than shopkz.db.');
}
// Keep the historical default for run_suite.py, while allowing preparations to
// preserve that evidence by selecting their own output. Validate before opening
// SQLite or changing any seeded data, including physical junction/symlink paths.
const evidencePath = path.resolve(process.env.LAB11_SEED_EVIDENCE || path.join(runtime, 'seed-evidence.json'));
const evidenceRelative = path.relative(runtime, evidencePath);
if (!evidenceRelative || evidenceRelative.startsWith('..') || path.isAbsolute(evidenceRelative)) {
  throw new Error('Seed evidence must be a named file inside lab11/runtime.');
}
const evidenceParent = path.dirname(evidencePath);
let evidenceAncestor = evidenceParent;
while (!fs.existsSync(evidenceAncestor)) evidenceAncestor = path.dirname(evidenceAncestor);
const evidenceAncestorRelative = path.relative(runtimeReal, fs.realpathSync(evidenceAncestor));
if (evidenceAncestorRelative.startsWith('..') || path.isAbsolute(evidenceAncestorRelative)) {
  throw new Error('Seed evidence parent resolves outside physical lab11/runtime.');
}
fs.mkdirSync(evidenceParent, { recursive: true });
const evidenceParentRelative = path.relative(runtimeReal, fs.realpathSync(evidenceParent));
if (evidenceParentRelative.startsWith('..') || path.isAbsolute(evidenceParentRelative)) {
  throw new Error('Seed evidence parent resolves outside physical lab11/runtime.');
}
try {
  if (!fs.lstatSync(evidencePath).isFile()) throw new Error('Seed evidence target must be a regular file, never a symlink.');
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
}
if (evidencePath.toLowerCase() === dbPath.toLowerCase()) throw new Error('Seed evidence must not overwrite the test database.');
fs.mkdirSync(path.dirname(dbPath), { recursive: true });
const parentReal = fs.realpathSync(path.dirname(dbPath));
const realRelative = path.relative(runtimeReal, parentReal);
if (realRelative.startsWith('..') || path.isAbsolute(realRelative)) throw new Error('Database parent resolves outside lab11/runtime.');
if (fs.existsSync(dbPath) && !fs.lstatSync(dbPath).isFile()) throw new Error('Database target must be a regular file, never a symlink.');
process.env.SHOPKZ_DB_PATH = dbPath;
const db = require('../db');
const databases = db.pragma('database_list');
const main = databases.find(item => item.name === 'main');
if (!main || fs.realpathSync(main.file) !== fs.realpathSync(dbPath)) {
  db.close();
  throw new Error('SQLite PRAGMA database_list does not match the isolated test path.');
}

const count = Number(process.env.LAB11_ACCOUNT_COUNT || 200);
if (!Number.isSafeInteger(count) || count < 100 || count > 2000) throw new Error('Account count must be 100..2000.');
const password = 'Lab11Only-2026!'; // Public, disposable local fixture, not a production credential.
const hash = bcrypt.hashSync(password, 10); // Computed before any measured load.
const accounts = Array.from({ length: count }, (_, index) => ({
  email: `lab11-${String(index + 1).padStart(4, '0')}@load.local`,
  password,
}));
const insert = db.prepare(`INSERT INTO users (email,password,name,phone,address,role)
  VALUES (@email,@hash,@name,'','','customer')
  ON CONFLICT(email) DO UPDATE SET password=excluded.password,name=excluded.name,role='customer'`);
const clearCart = db.prepare('DELETE FROM carts WHERE user_email=?');
db.transaction(() => {
  for (const [index, account] of accounts.entries()) {
    insert.run({ email: account.email, hash, name: `Lab 11 VU ${index + 1}` });
    clearCart.run(account.email);
  }
})();
const product = db.prepare('SELECT id,name,price,stock FROM products WHERE id=?').get('p001');
if (!product || product.stock < 1 || !product.name.includes('AirBeat')) throw new Error('Expected seeded product p001 is unavailable.');
const fixture = {
  createdAt: new Date().toISOString(),
  dbPath,
  accounts,
  product,
  search: 'AirBeat',
  expectedProductCount: db.prepare('SELECT COUNT(*) count FROM products').get().count,
};
const fixturePath = path.resolve(process.env.LAB11_FIXTURE || path.join(runtime, 'fixture.json'));
const fixtureRelative = path.relative(runtime, fixturePath);
if (fixtureRelative.startsWith('..') || path.isAbsolute(fixtureRelative)) throw new Error('Fixture must be inside lab11/runtime.');
fs.mkdirSync(path.dirname(fixturePath), { recursive: true });
fs.writeFileSync(fixturePath, JSON.stringify(fixture, null, 2));
const evidence = {
  createdAt: fixture.createdAt,
  requestedPath: dbPath,
  actualDatabaseList: databases,
  databasePathVerified: true,
  journalMode: db.pragma('journal_mode', { simple: true }),
  usersCreated: count,
  products: fixture.expectedProductCount,
  product,
  orders: db.prepare('SELECT COUNT(*) count FROM orders').get().count,
  fixturePath,
  note: 'Only the isolated test database was opened; account hashes were prepared before load.',
};
fs.writeFileSync(evidencePath, JSON.stringify(evidence, null, 2));
db.close();
console.log(JSON.stringify(evidence, null, 2));
