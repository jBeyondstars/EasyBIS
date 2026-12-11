import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import test from 'node:test';
import { saveJson } from '../raid_healing_files.mjs';

test('a concurrent Windows reader cannot interrupt an atomic checkpoint',t=>{
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'swing-checkpoint-'));
  t.after(()=>fs.rmSync(dir,{recursive:true}));
  const file=path.join(dir,'status.json');
  saveJson(file,{count:3});
  const rename=fs.renameSync;
  let attempts=0;
  t.mock.method(fs,'renameSync',(...args)=>{
    attempts++;
    if(attempts===1) {
      assert.deepEqual(JSON.parse(fs.readFileSync(file)),{count:3});
      throw Object.assign(new Error('File is open in another process'),{code:'EPERM'});
    }
    return rename(...args);
  });
  saveJson(file,{count:4});
  assert.equal(attempts,2);
  assert.deepEqual(JSON.parse(fs.readFileSync(file)),{count:4});
});
