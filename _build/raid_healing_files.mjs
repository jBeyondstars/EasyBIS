import fs from 'node:fs';
import path from 'node:path';

// On Windows, a concurrent reader or virus scanner may briefly deny the replace.
// Always publish complete JSON. A failed replace leaves the last checkpoint intact.
export function saveJson(file, value) {
  fs.mkdirSync(path.dirname(file), {recursive:true});
  const tmp = file+'.'+process.pid+'.tmp';
  fs.writeFileSync(tmp,JSON.stringify(value));
  const delay = new Int32Array(new SharedArrayBuffer(4));
  for(let n=0;;n++) {
    try { fs.renameSync(tmp,file);return; }
    catch(error) {
      if(n===60 || !['EPERM','EACCES','EBUSY'].includes(error.code)) throw error;
      Atomics.wait(delay,0,0,Math.min(150,10*(1+n)));
    }
  }
}
