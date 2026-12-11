import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import test from 'node:test';
import { selectedHealingJobs } from '../raid_healing_selection.mjs';

test('only signed selected Restoration jobs run; historical extras and creature variants stay out',()=>{
  const plan={signature:'parent',jobs:[
    {id:0,profile:'DRUID-3-a',kind:'baseline',mob:0},
    {id:1,profile:'SHAMAN-3-a',kind:'launch',mob:0},
    {id:2,profile:'SHAMAN-3-a',kind:'launch',mob:8},
    {id:3,profile:'DRUID-3-h',kind:'control',mob:0},
    {id:4,profile:'WARRIOR-2-a',kind:'launch',mob:0},
    {id:5,profile:'DRUID-3-h',kind:'launch',mob:0}]};
  const contents={extraCompleted:[5],jobs:[0,1,2,3,4],parentPlan:'parent'};
  const signature=crypto.createHash('sha256').update(JSON.stringify(contents)).digest('hex');
  const file=JSON.stringify({...contents,signature});
  assert.deepEqual(selectedHealingJobs(file,plan).jobs.map(j=>j.id),[1,3]);
  assert.throws(()=>selectedHealingJobs(file.replace('[0,1,2,3,4]','[0,1,2,3,4,5]'),plan));
  assert.throws(()=>selectedHealingJobs(file,{...plan,signature:'other'}),/another native plan/);
});
