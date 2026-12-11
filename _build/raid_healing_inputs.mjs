import assert from 'node:assert/strict';

export const restorations = ['DRUID-3-a', 'DRUID-3-h', 'SHAMAN-3-a', 'SHAMAN-3-h'];
export const throughputEnchant = {id:'easybis_8212', name:'Enchant 2H Weapon - Healing Power',
  description:'+100 Healing Power', stats:{healingPower:100}};
export const insightIssue = 'Insight (8216): the healing engine does not model its cast-triggered Spirit buff.';

export function weaponEnchant(equipment) {
  const result = {native:0, applied:[], issues:[]};
  for (const [pos, gear] of equipment.entries()) {
    assert(Object.keys(gear).every(k=>k==='id' || k==='enchant'), 'Unsupported native gear property at '+pos);
    if (!gear.enchant) continue;
    assert.equal(pos, 14, 'Unsupported native enchant slot');
    result.native = gear.enchant;
    if (gear.enchant === 8212) result.applied.push({slot:'main_hand',id:throughputEnchant.id});
    else if (gear.enchant === 8216) result.issues.push(insightIssue);
    else throw new Error('Unsupported native healer weapon enchant '+gear.enchant);
  }
  return result;
}

export function healingJobs(plan, pilot) {
  const rows = plan.jobs.filter(j=>restorations.includes(j.profile) && j.kind!=='baseline' && !j.mob);
  const targets = new Set(plan.targets || plan.direct);
  const positions = new Set(rows.filter(j=>targets.has(j.item)).map(j=>j.profile+':'+j.pos));
  const cases = plan.targets ? rows.filter(j=>positions.has(j.profile+':'+j.pos)) : rows;
  for (const key of restorations) {
    assert.equal(plan.profiles[key]?.role,'healer','Missing Restoration healer profile: '+key);
    assert(cases.some(j=>j.profile===key),'No comparisons for '+key);
  }
  if (!pilot) return cases;
  return restorations.map(key => {
    const profile = cases.filter(j=>j.profile===key && !j.blocked && targets.has(j.item));
    const job = profile.find(j=>j.item===278272) || profile.find(j=>j.item===278520) || profile[0];
    assert(job, 'No eligible target to exercise '+key);
    return job;
  });
}
