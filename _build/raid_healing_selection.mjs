import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import { restorations } from './raid_healing_inputs.mjs';

export function selectedHealingJobs(raw,plan) {
  const selection=JSON.parse(raw);
  assert.equal(selection.parentPlan,plan.signature,'The selection belongs to another native plan.');
  assert.match(selection.signature,/^[0-9a-f]{64}$/);
  // The Python runner persists sorted, compact JSON. Removing the top-level
  // signature preserves its exact UTF-8/number encoding, even for floating-point anchors.
  const field='"signature":"'+selection.signature+'"';
  const text=raw.trim();
  assert.equal(text.split(field).length,2,'Invalid signed native selection');
  const unsigned=text.includes(','+field) ? text.replace(','+field,'') : text.replace(field+',','');
  assert.equal(crypto.createHash('sha256').update(unsigned).digest('hex'),selection.signature);
  const ids=new Set(selection.jobs);
  assert.equal(ids.size,selection.jobs.length,'Duplicate selected job IDs');
  assert([...ids].every(id=>Number.isSafeInteger(id) && plan.jobs[id]?.id===id),'Unknown selected job ID');
  const jobs=plan.jobs.filter(j=>ids.has(j.id) && restorations.includes(j.profile) && !j.mob && j.kind!=='baseline');
  return {selection,jobs};
}
