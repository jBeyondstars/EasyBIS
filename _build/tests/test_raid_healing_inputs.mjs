import assert from 'node:assert/strict';
import test from 'node:test';
import { healingJobs, insightIssue, restorations, throughputEnchant, weaponEnchant } from '../raid_healing_inputs.mjs';

test('one verified weapon enchant and an explicit reservation for the Spirit proc',()=>{
  const gear=Array.from({length:17},()=>({}));
  gear[14]={id:812,enchant:8212};
  assert.deepEqual(weaponEnchant(gear),{native:8212,applied:[{slot:'main_hand',id:throughputEnchant.id}],issues:[]});
  assert.deepEqual(throughputEnchant.stats,{healingPower:100});
  gear[14]={id:13360,enchant:8216};
  assert.deepEqual(weaponEnchant(gear),{native:8216,applied:[],issues:[insightIssue]});
  gear[14]={id:13360};
  assert.deepEqual(weaponEnchant(gear),{native:0,applied:[],issues:[]});
  gear[13]={id:1,enchant:8212};
  assert.throws(()=>weaponEnchant(gear),/slot/);
});

test('each faction receives its own new items and comparators in matching positions',()=>{
  const profiles=Object.fromEntries(restorations.map(key=>[key,{role:'healer'}]));
  const jobs=restorations.flatMap((profile,i)=>[
    {profile,pos:5,item:101+i,kind:'launch',mob:0},
    {profile,pos:5,item:9,kind:'control',mob:0},
    {profile,pos:4,item:8,kind:'control',mob:0},
    {profile,pos:5,item:7,kind:'control',mob:8},
    {profile,pos:-1,item:0,kind:'baseline',mob:0}]);
  const plan={profiles,jobs,targets:[101,102,103,104]};
  assert.equal(healingJobs(plan,false).length,8);
  assert.deepEqual(healingJobs(plan,true).map(j=>j.item),plan.targets);
  assert.throws(()=>healingJobs({...plan,targets:[101,102,103]},false),/No comparisons/);
});
