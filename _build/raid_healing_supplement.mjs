// Separate level-60 Restoration campaign. Run with Node; --fetch installs the pinned public assets.
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { gunzipSync } from 'node:zlib';
import { setTimeout as sleep } from 'node:timers/promises';
import { parseArgs } from 'node:util';
import { spawn } from 'node:child_process';
import { saveJson as save } from './raid_healing_files.mjs';
import { selectedHealingJobs } from './raid_healing_selection.mjs';
import { healingJobs, restorations as profiles, throughputEnchant, weaponEnchant } from './raid_healing_inputs.mjs';

const build = path.dirname(fileURLToPath(import.meta.url));
const historical = path.join(build, 'cache/raid-healing-swing-20261210');
const release = 'https://swingtimer.com/v/297f1d5be728/';
const assets = {
  'forever/forever_engine_bg.wasm': '08782b6cd5ca8146552d54a6fd52f5510adebdc424c69bc1f74dc292fcb819ee',
  'forever/forever_engine.js': '80eb71c92181fc97f3ac23f9ef20d8e5ae9ae7e7fcf1b3c6d3af44e841303cd4',
  'forever/items.json': '71b786237b8e3c6b3f2236f853f68ac619ff8a55a8fe3d25174b7afc4fc4d9e5',
  'forever/engine-items-extra.json': 'eef46741adfc3a9f76294d3b78f37a45f113092ac9d44ee77c7a038a88ff09a1',
  'forever/enchants.json': 'a2a9a8a7502af9f3564d033be153686507ea4abf996cc3816675be9b6f7771d0',
  'forever/forever-sets.json': 'c5e5576cf0e10f4ec56a1a65abd6fe1749db5aa1251fbd53c720e1b86f07597a',
  'js/data/heal-profiles.js': '98c68b5b1ee158bd44d41dd95e431c70d7f630b5582d720e4f7112218ca7b1b8',
  'js/data/forever-gen.js': '310dbbb8856beda3025192a80105249590a4919759ee8c9505984d8761ad44f5',
};
const sha = (data) => crypto.createHash('sha256').update(data).digest('hex');
const read = (file) => fs.readFileSync(path.join(vendor, file), 'utf8');
const pauseIfRequested = () => {
  if (owner) {
    try { process.kill(owner,0); } catch { process.exit(1); }
  }
  if (fs.existsSync(path.join(out,'PAUSE'))) {
    console.log('Paused. Completed comparisons remain available.');
    process.exit(0);
  }
};
const {values: options, positionals} = parseArgs({allowPositionals:true, options:{
  plan:{type:'string'}, out:{type:'string'}, vendor:{type:'string'}, workers:{type:'string'},
  'worker-index':{type:'string'}, 'owner-pid':{type:'string'}, 'reuse-references':{type:'string'},
  'reuse-from':{type:'string'}, selection:{type:'string'},
  'inspect-plan':{type:'boolean'}, fetch:{type:'boolean'}, pilot:{type:'boolean'}
}});
assert(positionals.length <= 1, 'Expected one optional iteration count.');
const iterations = Number(positionals[0] || 2000);
const workers = Number(options.workers || 1);
const worker = options['worker-index']===undefined ? null : Number(options['worker-index']);
const owner = Number(options['owner-pid'] || 0);
assert(Number.isInteger(workers) && workers>=1 && workers<=32);
assert(worker===null ? !owner : Number.isInteger(worker) && worker>=0 && worker<workers && owner===process.ppid);
assert(Number.isInteger(iterations) && iterations >= 2 && iterations <= 3000, 'Use 2 to 3000 paired trials.');
const planPath = options.plan ? path.resolve(options.plan) : path.join(build, 'cache/raid-phase1-20261210-362ce26a/plan.json.gz');
const planData = gunzipSync(fs.readFileSync(planPath));
const planSha256 = sha(planData);
const plan = JSON.parse(planData);
const focus = options.selection && selectedHealingJobs(fs.readFileSync(path.resolve(options.selection),'utf8'),plan);
const out = options.out ? path.resolve(options.out) : plan.auditDate
  ? path.join(build,'cache/raid-healing-swing-'+plan.auditDate.replaceAll('-','')+(focus?'-focused':'')) : historical;
const vendor = options.vendor ? path.resolve(options.vendor) : path.join(historical, 'vendor');
// The native plan stores separate creature-type variants. This healer uses the same measured
// incoming-damage profile for all changes, with one comparison per eligible position.
const allJobs = healingJobs(plan,false);
const jobs = focus ? focus.jobs : options.pilot ? healingJobs(plan,true) : allJobs;
assert(!focus || !options.pilot,'Use the preflight on the full plan or run the selected jobs.');
if (options['inspect-plan']) {
  const counts = Object.fromEntries(profiles.map(key=>{
    const cases=jobs.filter(j=>j.profile===key);
    return [key,{cases:cases.length,targets:[...new Set(cases.filter(j=>(plan.targets || plan.direct).includes(j.item)).map(j=>j.item))],
      blocked:cases.filter(j=>j.blocked).length,
      reference:plan.profiles[key].request.raid.parties[0].players[0].equipment.items.map(g=>g.id||0)}];
  }));
  console.log(JSON.stringify({nativeRevision:plan.revision, planSha256, profiles:counts},null,2));
  process.exit(0);
}
pauseIfRequested();
os.setPriority(0, os.constants.priority.PRIORITY_LOW);
fs.mkdirSync(vendor, { recursive: true });
fs.mkdirSync(out, { recursive: true });
fs.writeFileSync(path.join(out, '.gitignore'), '*\n');
for (const [asset, hash] of Object.entries(assets)) {
  const file = path.join(vendor, path.basename(asset).replace('forever_engine.js', 'forever_engine.mjs'));
  if (!fs.existsSync(file) && options.fetch) {
    const response = await fetch(release + asset, { headers: { 'User-Agent': 'Mozilla/5.0' } });
    assert(response.ok, 'Cannot retrieve ' + asset);
    const data = Buffer.from(await response.arrayBuffer());
    assert.equal(sha(data), hash);
    fs.writeFileSync(file, data);
  }
  assert.equal(sha(fs.readFileSync(file)), hash, 'Unexpected ' + asset);
}
const parseExport = (file, key) => {
  const match = read(file).match(new RegExp('^export const ' + key + ' = (\\{[\\s\\S]*?\\});$', 'm'));
  assert(match, key);
  return JSON.parse(match[1]);
};
const specs = parseExport('forever-gen.js', 'FOREVER_SPECS');
const scenario = parseExport('heal-profiles.js', 'HEAL_PROFILES').raid20;
const snapshotsRaw = fs.readFileSync(path.join(build, 'corrections/raid_launch.json'));
const snapshots = JSON.parse(snapshotsRaw).items;
const tierRaw = fs.readFileSync(path.join(build,'corrections/raid_tier_quests.json'));
const tiers = JSON.parse(tierRaw).rewards;
const catalog = JSON.parse(read('items.json'));
const index = new Map(catalog.items.map((row) => [row.id, row]));
const slots = ['Head', 'Neck', 'Shoulders', 'Back', 'Chest', 'Wrist', 'Hands', 'Waist', 'Legs', 'Feet',
  'Finger 1', 'Finger 2', 'Trinket 1', 'Trinket 2', 'Main Hand', 'Off Hand', 'Ranged / Relic'];
const missingSlots = {1:['Head','head'], 2:['Neck','neck'], 3:['Shoulder','shoulders'], 5:['Chest','chest'],
  6:['Waist','waist'], 7:['Legs','legs'], 8:['Feet','feet'],
  9:['Wrist','wrist'], 10:['Hands','hands'], 11:['Finger','finger1','finger2'],
  12:['Trinket','trinket1','trinket2'], 13:['One-Hand','main_hand','off_hand'], 14:['Off Hand','off_hand'],
  16:['Back','back'],17:['Two-Hand','main_hand'],20:['Chest','chest'],21:['Main Hand','main_hand'],
  22:['Off Hand','off_hand'],23:['Held In Off-hand','off_hand'],28:['Relic','relic']};
const subtypes = {'2.10':'Staff','2.15':'Dagger','4.1':'Cloth','4.2':'Leather','4.3':'Mail','4.4':'Plate'};
for (const id of new Set([...plan.direct, ...allJobs.filter(j=>tiers[j.item]).map(j=>j.item)])) {
  const snap = snapshots[id] || tiers[id], gear = snap.gear || snap;
  let row = index.get(id);
  if (!row) {
    assert(missingSlots[gear.inv], 'Missing Swing slot mapping for '+id);
    const [slot, ...equipSlots] = missingSlots[gear.inv];
    assert(gear.kind==='4.0' || subtypes[gear.kind], 'Missing Swing subtype for '+id);
    row = {id, name:snap.name, slot, equipSlots, subclass:subtypes[gear.kind], stats:{}};
    if (gear.weapon_hit) [row.weaponDamageMin,row.weaponDamageMax,row.weaponSpeed] = gear.weapon_hit;
    catalog.items.push(row);
    index.set(id, row);
  }
  // The directly observed raid tooltip takes precedence. Split damage-only and healing-only
  // portions explicitly because the engine normally adds spell power to healing.
  const stat = (id) => gear.stats[id] || 0;
  Object.assign(row.stats, {intellect:stat(5), spirit:stat(6), stamina:stat(7), mp5:stat(43),
    spellCrit:stat(32)/14, spellPower:stat(45)+stat(42), spellDamageOnly:stat(42), healingPower:stat(41)});
}
const controlId = 900000001;
assert(!index.has(controlId));
catalog.items.push({id:controlId,name:'Healing power control',stats:{healingPower:100}});
const wasm = await import(pathToFileURL(path.join(vendor, 'forever_engine.mjs')));
wasm.initSync({module:fs.readFileSync(path.join(vendor, 'forever_engine_bg.wasm'))});
const enchantCatalog = JSON.parse(read('enchants.json'));
enchantCatalog.slots.main_hand.push(throughputEnchant);
wasm.set_catalog(JSON.stringify(catalog), read('engine-items-extra.json'), JSON.stringify(enchantCatalog), read('forever-sets.json'));
const runnerSha = sha(fs.readFileSync(fileURLToPath(import.meta.url)));
const signatureFor = runner=>sha(JSON.stringify([runner, assets, sha(fs.readFileSync(path.join(build,'raid_healing_inputs.mjs'))),
  plan.signature, planSha256, sha(snapshotsRaw), sha(tierRaw), iterations, scenario, Boolean(options.pilot)]));
const signature = focus ? sha(JSON.stringify([signatureFor(runnerSha),focus.selection.signature])) : signatureFor(runnerSha);
let reuseFolder;
assert(!(options['reuse-from'] && options['reuse-references']),'Specify only one predecessor');
if(options['reuse-from'] || options['reuse-references']) {
  reuseFolder=path.resolve(options['reuse-from'] || options['reuse-references']);
  const prior=JSON.parse(fs.readFileSync(path.join(reuseFolder,'manifest.json')));
  // This exact predecessor used identical requests, catalogue hydration and sampling code.
  // Its scheduler slept after every batch. Recompute its full signature with today's inputs.
  const predecessors=['6ed2fd00d77a0312a5d2ded0ada50c5f4c8a36c6a69e8ccb0303bf0a4a12d311',
    '1f563305e90c8f9f0f2f6ea00055b2d8587d8f0ca6177925d6bb1e615018cda5',
    '77db75baa232a9d43639b0400d1a6547157f05bc356721ef8ff233ceb91542fb'];
  assert(predecessors.some(hash=>signatureFor(hash)===prior.signature),'Input mismatch on saved references');
}
const folder = path.join(out, options.pilot?'pilots':'runs', iterations+'-'+signature.slice(0,12));
fs.mkdirSync(folder,{recursive:true});
const lock = path.join(folder,'run.lock');
if(worker===null) {
  try { fs.writeFileSync(lock,String(process.pid),{flag:'wx'}); }
  catch (err) {
    if(err.code!=='EEXIST') throw err;
    throw new Error('Run locked by PID '+fs.readFileSync(lock,'utf8')+'. Check that PID before clearing '+lock);
  }
  process.on('exit',()=>{ if(fs.existsSync(lock) && fs.readFileSync(lock,'utf8')===String(process.pid)) fs.unlinkSync(lock); });
} else {
  assert.equal(fs.readFileSync(lock,'utf8'),String(owner),'The coordinator no longer owns this run.');
}
const manifestFile = path.join(folder, 'manifest.json');
if (fs.existsSync(manifestFile)) assert.equal(JSON.parse(fs.readFileSync(manifestFile)).signature, signature, 'Inputs changed; use a fresh output directory.');
if(worker===null) save(manifestFile, {signature, release, assets, nativePlan:plan.signature, nativeRevision:plan.revision,
  planSha256, iterations, scenario, profiles,
  targets:plan.targets, selection:focus?.selection.signature, pilot:Boolean(options.pilot), cases:jobs.length, runnerSha,
  enchantDefinitions:[throughputEnchant], duration:120, seed:19841210,
  talents:'Swing Timer Restoration builds', createdBy:'raid_healing_supplement.mjs'});
const mean = (v) => v.reduce((a,b)=>a+b,0)/v.length;
const metric = (v) => {
  const m = mean(v);
  return {mean:m, ci95HalfWidth:1.96*Math.sqrt(v.reduce((a,x)=>a+(x-m)**2,0)/(v.length-1)/v.length)};
};
const buffs = {graceOfAirTotem:'grace_of_air',leaderOfThePack:'leader_of_the_pack',markOfTheWild:'mark_of_the_wild',
  powerWordFortitude:'power_word_fortitude',strengthOfEarthTotem:'strength_of_earth',windfuryTotem:'windfury_totem'};
function request(key, equipment) {
  const profile = plan.profiles[key].request.raid;
  const player = profile.parties[0].players[0];
  const spec = key.split('-')[0].toLowerCase() + '-restoration';
  const gear = equipment.map(x=>x.id || 0);
  const enchant = weaponEnchant(equipment);
  for (const id of gear) assert(!id || index.has(id), 'Missing gear ' + id);
  if(enchant.native===8212) assert(index.get(gear[14]).slot==='Two-Hand' && !gear[15], 'Invalid +100 healing weapon');
  if(enchant.native===8216) assert(index.get(gear[14]).slot!=='Two-Hand', 'Unexpected weapon for the specified 1H Insight objective');
  return {spec, talents:specs[spec].talents, race:player.race.slice(4).replace('NightElf','Night Elf'),
    duration:120, duration_variance:0, iterations, seed:19841210, ...scenario.profile, gear,
    gear_slots:slots.map((slot,i)=>({slot,id:gear[i]})), racial_enabled:true,
    buffs:Object.keys(profile.buffs).filter(k=>profile.buffs[k]).map(k=>{assert(buffs[k],k);return buffs[k];}),
    debuffs:[], consumables:[], enchants:enchant.applied};
}
function simulateOne(req) {
  const r = JSON.parse(wasm.simulate_spec(JSON.stringify({...req,iterations:1})));
  if (r.error) throw new Error(r.error);
  assert.equal(r.spec.role,'healer'); assert.equal(r.party.model,'profile'); assert.equal(r.party.injured,scenario.profile.targets);
  const conf = r.configuration;
  assert.deepEqual(conf.enchants.map(({slot,id})=>({slot,id})),req.enchants);
  assert.deepEqual(conf.rejected_enchants,[]);
  return {hps:r.metrics.hps.mean, effects:conf.item_effects, sets:conf.set_bonuses,
    notes:conf.notes, gearStats:conf.gear_stats, enchants:conf.enchants,
    activeSpells:Object.keys(r.ability_damage).filter(k=>r.ability_damage[k]>0)};
}
async function sample(req) {
  const data = JSON.stringify(req), samples = [], sums = {}, overheal = [];
  for (let first=0; first<iterations; first+=16) {
    pauseIfRequested();
    const end = Math.min(first+16,iterations);
    const rows = JSON.parse(wasm.run_spec_iterations(data,first,end));
    if (!Array.isArray(rows)) throw new Error(rows.error || 'Invalid iteration data');
    assert.equal(rows.length,end-first);
    for (const row of rows) {
      const bySpell = Object.entries(row.rows).filter(([,s])=>s.damage>0);
      assert(Number.isFinite(row.effective_healing) && row.effective_healing>0);
      assert(Math.abs(bySpell.reduce((a,[,s])=>a+s.damage,0)-row.effective_healing)<1e-5);
      samples.push(row.effective_healing/row.duration);
      overheal.push(row.overhealing/row.duration);
      for (const [spell,s] of bySpell) sums[spell]=(sums[spell] || 0)+s.damage/row.duration/iterations;
    }
    if(first%256===0) await sleep(0);
  }
  return {samples,hps:metric(samples),healBySpell:sums,overhealPerSecond:mean(overheal)};
}
const data = {};
const rawStatus = {pid:process.pid, total:jobs.length, complete:0, skipped:0, resumed:0, references:0};
const status = (state, active=null)=>save(path.join(folder,worker===null?'status.json':'worker-'+worker+'.json'),
  {...rawStatus,state,active,owner,updated:new Date().toISOString()});
status('running');
for (const key of profiles) {
  const gear = plan.profiles[key].request.raid.parties[0].players[0].equipment.items;
  const req = request(key,gear), file = path.join(folder,key,'reference.json');
  const prev = reuseFolder && path.join(reuseFolder,key,'reference.json');
  if(worker===null && !fs.existsSync(file) && prev && fs.existsSync(prev)) {
    const copy=JSON.parse(fs.readFileSync(prev));
    assert.deepEqual(copy.request,req);
    assert.deepEqual(copy.nativeEquipment,gear);
    assert.deepEqual(copy.model,simulateOne(req));
    assert.equal(copy.samples.length,iterations);
    assert.deepEqual(copy.hps,metric(copy.samples));
    save(file,{...copy,reusedFrom:{manifest:path.basename(reuseFolder),fileSha256:sha(fs.readFileSync(prev))}});
  }
  if (!fs.existsSync(file)) {
    assert.equal(worker,null,'Workers require all four verified references.');
    status('running',key+' reference');
    const model = simulateOne(req);
    const enchant = weaponEnchant(gear);
    if(enchant.native===8212) {
      const bare = simulateOne({...req,enchants:[]});
      assert.equal(model.gearStats.healingPower-bare.gearStats.healingPower,100);
      assert.equal(model.gearStats.spellPower,bare.gearStats.spellPower);
    }
    const baseline = await sample(req);
    // Under bounded incoming damage an adaptive healer may change casts or overheal. Test the
    // known-positive heal coefficient in the engine's unlimited-intake throughput scenario.
    const control = {...req,iterations:32,heal_model:'throughput'};
    const throughput = (gear) => {
      const r = JSON.parse(wasm.simulate_spec(JSON.stringify({...control,gear})));
      assert.equal(r.party.model,'throughput');
      return {hps:r.metrics.hps.mean,healingPower:r.configuration.gear_stats.healingPower};
    };
    const before = throughput(req.gear), after = throughput([...req.gear,controlId]);
    assert.equal(after.healingPower-before.healingPower,100);
    assert(after.hps>before.hps && model.activeSpells.length>=2, 'Healing power control or spell trace failed for '+key);
    save(file,{profile:key,request:req,nativeEquipment:gear,weaponEnchant:enchant,issues:enchant.issues,
      model,...baseline,controlPlus100Healing:{scenario:'throughput',before,after,iterations:32}});
  }
  data[key] = {gear,baseline:JSON.parse(fs.readFileSync(file))};
  rawStatus.references++;
}
const targetSet = new Set(plan.targets || plan.direct);
jobs.sort((a,b)=>Number(targetSet.has(b.item))-Number(targetSet.has(a.item)));
if(worker===null && workers>1) {
  const children=[];
  const aggregate=(state)=>{
    const records=children.flatMap((child,i)=>{
      const file=path.join(folder,'worker-'+i+'.json');
      if(!fs.existsSync(file)) return [];
      const row=JSON.parse(fs.readFileSync(file));
      return row.owner===process.pid && row.pid===child.pid ? [row] : [];
    });
    for (const key of ['complete','skipped','resumed']) rawStatus[key]=records.reduce((n,r)=>n+r[key],0);
    rawStatus.workers=children.map(c=>c.pid);
    status(state,records.filter(r=>r.state==='running').map(r=>r.active));
  };
  const exits=[];
  for(let i=0;i<workers;i++) {
    const child=spawn(process.execPath,[...process.argv.slice(1),'--worker-index',String(i),'--owner-pid',String(process.pid)],
      {windowsHide:true,stdio:'inherit'});
    children.push(child);
    exits.push(new Promise((resolve,reject)=>{
      child.once('error',reject);child.once('exit',code=>code===0?resolve():reject(new Error('Swing worker '+i+' exited '+code)));
    }));
  }
  const timer=setInterval(()=>aggregate('running'),3000);
  try {
    await Promise.all(exits);
    aggregate(fs.existsSync(path.join(out,'PAUSE'))?'paused':'complete');
    if(!fs.existsSync(path.join(out,'PAUSE'))) assert.equal(rawStatus.complete+rawStatus.skipped,jobs.length);
  } catch(err) {
    children.filter(c=>c.exitCode===null).forEach(c=>c.kill());aggregate('error');throw err;
  } finally {clearInterval(timer);}
  process.exit(0);
}
const assigned=worker===null ? jobs : jobs.filter((_,i)=>i%workers===worker);
rawStatus.total=assigned.length;
for (const job of assigned) {
  const file = path.join(folder,job.profile,'items',job.id+'.json');
  if (fs.existsSync(file)) {
    const old = JSON.parse(fs.readFileSync(file));
    assert(old.job===job.id && old.profile===job.profile && old.item===job.item,'Invalid checkpoint '+file);
    if(old.skipped) rawStatus.skipped++; else {assert.equal(old.samples.length,iterations);rawStatus.complete++;}
    rawStatus.resumed++;
    continue;
  }
  status('running',job.id);
  const common = {job:job.id,profile:job.profile,item:job.item,position:job.pos,kind:job.kind,swap:job.set};
  if (job.blocked) { save(file,{...common,skipped:job.blocked}); rawStatus.skipped++; continue; }
  const {gear,baseline} = data[job.profile];
  const candidate = gear.map((item,i)=>job.set[i] || item);
  const req = request(job.profile,candidate);
  let model;
  try { model=simulateOne(req); } catch (e) {
    if (!/cannot be equipped|can't be equipped|cannot equip/i.test(e.message)) throw e;
    save(file,{...common,skipped:e.message}); rawStatus.skipped++; continue;
  }
  const sameReference = JSON.stringify(req)===JSON.stringify(baseline.request);
  const prev = options['reuse-from'] && path.join(reuseFolder,job.profile,'items',job.id+'.json');
  let prior;
  if(prev && fs.existsSync(prev)) {
    prior=JSON.parse(fs.readFileSync(prev));
    for (const [key,value] of Object.entries(common)) assert.deepEqual(prior[key],value);
    assert.deepEqual(prior.model,model);
    assert.deepEqual(prior.weaponEnchant,weaponEnchant(candidate));
    assert.equal(prior.samples.length,iterations);
    assert.deepEqual(prior.hps,metric(prior.samples));
    assert.deepEqual(prior.pairedDeltaHps,metric(prior.samples.map((v,i)=>v-baseline.samples[i])));
    rawStatus.resumed++;
  }
  const {samples,hps,healBySpell,overhealPerSecond} = prior || (sameReference ? baseline : await sample(req));
  const result = {samples,hps,healBySpell,overhealPerSecond};
  const enchant = weaponEnchant(candidate);
  const issues = [...enchant.issues, ...(snapshots[job.item]?.simulation?.unmodelled || [])];
  if ((snapshots[job.item]?.gear || tiers[job.item])?.stats[36]) issues.push('Permanent haste rating unsupported by this healing engine.');
  const delta = metric(result.samples.map((v,i)=>v-baseline.samples[i]));
  save(file,{...common,name:index.get(job.item)?.name, ...result, pairedDeltaHps:delta,model,
    issues:[...new Set(issues)],weaponEnchant:enchant,nativePlanIssues:job.issues,
    ...(prior ? {reusedFrom:{manifest:path.basename(reuseFolder),fileSha256:sha(fs.readFileSync(prev))}} : {}),
    ...(sameReference ? {reusedReferenceRequest:sha(JSON.stringify(req))} : {})});
  rawStatus.complete++;
}
status('complete');
console.log(jobs.length+' candidates and controls processed across four profiles at '+iterations+' trials.');
