// Compare effective healing at equal incoming damage. Budget permanent bonuses explicitly.
import fs from 'node:fs';
import {fileURLToPath,pathToFileURL} from 'node:url';
import path from 'node:path';
import assert from 'node:assert/strict';
import {throughputEnchant} from './raid_healing_inputs.mjs';
const build = path.dirname(fileURLToPath(import.meta.url));
const root = path.join(build,'cache/raid-fix-1215/all-sets');
const vendor = path.join(build,'cache/raid-healing-swing-20261210/vendor');
const read = f=>fs.readFileSync(path.join(vendor,f),'utf8');
const parse = (file,key)=>JSON.parse(read(file).match(new RegExp('^export const '+key+' = (\\{[\\s\\S]*?\\});$', 'm'))[1]);
const specs=parse('forever-gen.js','FOREVER_SPECS');
const scenario=parse('heal-profiles.js','HEAL_PROFILES').raid20;
const slots=['Head','Neck','Shoulders','Back','Chest','Wrist','Hands','Waist','Legs','Feet','Finger 1','Finger 2','Trinket 1','Trinket 2','Main Hand','Off Hand','Ranged / Relic'];
const keys=['head','neck','shoulders','back','chest','wrist','hands','waist','legs','feet','finger1','finger2','trinket1','trinket2','main_hand','off_hand','relic'];
const wasm=await import(pathToFileURL(path.join(vendor,'forever_engine.mjs')));
wasm.initSync({module:fs.readFileSync(path.join(vendor,'forever_engine_bg.wasm'))});
const catalog=JSON.parse(read('items.json')), byId=new Map(catalog.items.map(x=>[x.id,x]));
const enchants=JSON.parse(read('enchants.json'));
enchants.slots.main_hand.push(throughputEnchant);
const inputs=JSON.parse(fs.readFileSync(path.join(root,'restoration.json')));
for(const [idText,row] of Object.entries(inputs.items)){
    const id=Number(idText), pos=row.pos;
    const item=byId.get(id) || {id,name:row.name,slot:slots[pos],equipSlots:[keys[pos]],stats:{}};
    if(!byId.has(id)){ catalog.items.push(item);byId.set(id,item); }
    delete item.set;
    const s=row.stats;
    Object.assign(item.stats,{intellect:s[5]||0,spirit:s[6]||0,stamina:s[7]||0,mp5:s[43]||0,
        spellCrit:((s[32]||0)+(s[21]||0))/14,spellPower:(s[45]||0)+(s[42]||0),
        spellDamageOnly:s[42]||0,healingPower:s[41]||0});
}
let index=0;
for(const profile of Object.values(inputs.profiles)){
    for(const trial of Object.values(profile.cases)){
        const head=structuredClone(byId.get(trial.gear[0]));
        head.id=900100000+(++index);
        const [tier,dungeon]=trial.sets;
        if(tier>=2)head.stats.spirit+=10;
        if(tier>=4)head.stats.healingPower+=26;
        if(dungeon>=3)head.stats.mp5+=8;
        if(dungeon>=6)head.stats.spellPower+=23;
        catalog.items.push(head);
        trial.gear[0]=head.id;
    }
}
wasm.set_catalog(JSON.stringify(catalog),read('engine-items-extra.json'),JSON.stringify(enchants),read('forever-sets.json'));
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
for(const [key,profile] of Object.entries(inputs.profiles)){
    if(process.argv.length>2 && !process.argv.slice(2).includes(key)) continue;
    const spec=key.split('-')[0].toLowerCase()+'-restoration', result={};
    for(const [stage,n,seed] of [['screen',256,151535],['review',2000,151536]]){
        let ref;
        result[stage]={};
        for(const [label,{gear}]of Object.entries(profile.cases)){
            if(stage==='review' && !['plain','live','4/0/1','5/0/1'].includes(label) &&
                !Object.keys(result.screen).sort((a,b)=>result.screen[b].hps[0]-result.screen[a].hps[0]).slice(0,3).includes(label))continue;
            const req={spec,talents:specs[spec].talents,race:profile.race,duration:120,duration_variance:0,
                iterations:n,seed,...scenario.profile,gear,gear_slots:slots.map((slot,i)=>({slot,id:gear[i]})),
                racial_enabled:true,buffs:profile.buffs,debuffs:[],consumables:[],enchants:[{slot:'main_hand',id:throughputEnchant.id}]};
            const data=JSON.stringify(req), samples=[];
            const one=JSON.parse(wasm.simulate_spec(JSON.stringify({...req,iterations:1})));
            assert(!one.error,one.error);
            assert.equal(one.party.injured,scenario.profile.targets);
            assert.equal(one.configuration.rejected_enchants.length,0);
            for(let first=0;first<n;first+=16){
                const batch=JSON.parse(wasm.run_spec_iterations(data,first,Math.min(first+16,n)));
                for(const r of batch)samples.push(r.effective_healing/r.duration);
            }
            assert(samples.length===n && Math.min(...samples)>0);
            if(!ref){assert.equal(label,'live');ref=samples;}
            const diff=samples.map((x,i)=>x-ref[i]),m=mean(diff);
            const se=Math.sqrt(diff.reduce((sum,d)=>sum+(d-m)**2,0)/n/(n-1));
            result[stage][label]={hps:[mean(samples),m,se]};
        }
    }
    fs.writeFileSync(path.join(root,key+'-heal.json'),JSON.stringify(result));
    console.log(key,JSON.stringify(result.review));
}
