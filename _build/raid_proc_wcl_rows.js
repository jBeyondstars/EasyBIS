// On a case's public WCL damage Events page, starting on page one, load this file
// in the browser console and run await readRotcleaverFight("Name as displayed")
// or await readSkyshatterFight("Shady Lol") for the archived Wild King series.
// It advances the visible Next Page control and returns the case checksum and counts.
// The WCL display language for the archived case checksums is English.
function rotcleaverPage() {
    return Array.from(document.querySelectorAll("table.events-table tbody tr"))
        .filter(row => row.cells[1]?.querySelector("a"))
        .map(row => {
            const cell = row.cells[1];
            const links = Array.from(cell.querySelectorAll("a[href]"));
            const target = links[2]?.textContent.trim() || "";
            return [
                row.cells[0].innerText.trim(), links[0].textContent.trim(),
                links[1]?.textContent.trim() || "",
                links[1]?.getAttribute("href")?.match(/spell=(\d+)/)?.[1] || "",
                target, cell.innerText.trim().split(target || "??").at(-1).trim(),
            ];
        });
}

function milliseconds(timestamp) {
    const [minutes, seconds] = timestamp.split(":");
    return Math.round((Number(minutes) * 60 + Number(seconds)) * 1000);
}

function playerRowsChecksum(own) {
    const normalized = own.map(([time, , spell, id, target, result]) => [time, spell, id, target, result]);
    let checksum = 14695981039346656037n;
    for (const octet of new TextEncoder().encode(JSON.stringify(normalized)))
        checksum = BigInt.asUintN(64, (checksum ^ BigInt(octet)) * 1099511628211n);
    return checksum.toString(16).padStart(16, "0");
}

function rotcleaverCounts(rows, player, windowMs = 1) {
    const own = rows.filter(row => row[1] === player);
    if (!own.length) throw Error("No damage rows for this character");
    const at = own.map(row => milliseconds(row[0]));
    const proc = own.map(row => row[3] === "1306622");
    const abilities = ["Melee", "Stormstrike", "Windfury Weapon", "Windfury Totem",
        "Holy Strike", "Judgement of Command", "Judgement of Righteousness",
        "Seal of Command", "Seal of Righteousness"];
    const isolated = {};
    const whiteSuccessTimesMs = [];
    for (const [i, row] of own.entries()) {
        if (!abilities.includes(row[2]) || /miss|dodge|parry|immune|evade/i.test(row[5])) continue;
        const nearby = at.map(t => Math.abs(t - at[i]) <= windowMs);
        if (nearby.some((inWindow, j) => inWindow && j !== i && !proc[j])) continue;
        const triggered = nearby.some((inWindow, j) => inWindow && proc[j]);
        const counts = isolated[row[2]] ??= [0, 0];
        counts[0]++;
        if (triggered) {
            counts[1]++;
            if (row[2] === "Melee") whiteSuccessTimesMs.push(at[i]);
        }
    }
    const procTimes = at.filter((_, i) => proc[i]);
    return {eventRows: rows.length, playerRows: own.length,
        procDamageEvents: procTimes.length, distinctProcTimestamps: new Set(procTimes).size,
        playerRowsFnv1a64: playerRowsChecksum(own), isolated, whiteSuccessTimesMs};
}

function skyshatterCounts(rows, player) {
    const own = rows.filter(row => row[1] === player);
    if (!own.length) throw Error("No damage rows for this character");
    const landed = row => !/miss|dodge|parry|immune|evade/i.test(row[5]);
    const shank = own.filter(row => row[2] === "Shank" && landed(row));
    const off = [];
    for (const row of own.filter(r => r[2] === "Melee" && landed(r))) {
        const match = row[5].match(/(?:^|\s)(\*?)(\d+)\1(?:$|\s+(?:Glancing|\())/);
        if (!match) throw Error("Unrecognized white-hit outcome: " + row[5]);
        const [low, high] = row[5].includes("Glancing") ? [103, 136]
            : row[5].includes("*") ? [279, 402] : [170, 207];
        const amount = Number(match[2]);
        if (amount <= low) off.push(row);
        else if (amount < high) throw Error("Damage lies outside the archived separation bands");
    }
    const chances = [...off, ...shank];
    const proc = own.filter(r => r[3] === "1307696");
    const delays = proc.map(p => chances.filter(r => r[4] === p[4])
        .map(r => milliseconds(p[0]) - milliseconds(r[0])));
    return {playerRows: own.length, inferredOffHandLanded: off.length, shankLanded: shank.length,
        procEvents: proc.length, within1ms: delays.filter(a => a.some(d => Math.abs(d) <= 1)).length,
        precedingOrSameWithin150ms: delays.filter(a => a.some(d => d >= -1 && d <= 150)).length,
        within150ms: delays.filter(a => a.some(d => Math.abs(d) <= 150)).length,
        procMisses: proc.filter(r => !landed(r)).length, playerRowsFnv1a64: playerRowsChecksum(own)};
}

async function readWeaponEventPages() {
    const query = new URLSearchParams(location.search);
    if (query.get("type") !== "damage-done" || query.get("view") !== "events"
        || !query.has("source") || !query.has("fight") || query.has("ability"))
        throw Error("Open the case's unfiltered damage Events URL and select its first page");
    let page = rotcleaverPage();
    if (!page.length) throw Error("Wait for the first page of damage events");
    const rows = [...page];
    for (;;) {
        const next = Array.from(document.querySelectorAll("a"))
            .find(link => link.innerText.trim() === "Next Page >" && link.getClientRects().length);
        if (!next) return rows;
        const last = page.at(-1)[0];
        next.click();
        const deadline = Date.now() + 20000;
        do {
            await new Promise(resolve => setTimeout(resolve, 200));
            page = rotcleaverPage();
            if (page.length && page.at(-1)[0] !== last) break;
        } while (Date.now() < deadline);
        if (!page.length || page.at(-1)[0] === last) throw Error("Could not verify the next page");
        rows.push(...page);
    }
}

async function readRotcleaverFight(player, windowMs = 1) {
    return rotcleaverCounts(await readWeaponEventPages(), player, windowMs);
}

async function readSkyshatterFight(player) {
    return skyshatterCounts(await readWeaponEventPages(), player);
}
