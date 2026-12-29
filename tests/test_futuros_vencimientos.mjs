import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html=fs.readFileSync('index.html','utf8');
// Verifica sintaxis de todos los scripts del HTML, no solo de los helpers.
for (const m of html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)) new vm.Script(m[1]);
const source=html.split('/* BEGIN A3_EXPIRY_MODEL */')[1].split('/* END A3_EXPIRY_MODEL */')[0];
const ctx=vm.createContext({});
vm.runInContext(source,ctx);
const {expiryDays,expiryBand,projectionCeiling,exactDate}=ctx;
const bands={official:{'2026-12-30':{techo:2031.45,status:'OFICIAL'},'2027-01-29':{techo:2061.39,status:'OFICIAL'}},
    projected:{'2027-02-26':{techo:2099.750254870319,status:'PROYECTADO REM'},'2026-12-30':{techo:9999,status:'PROYECTADO REM'}},
    monthly:{'2026-12':{techo:2032.88},'2027-01':{techo:2063.37}}};
assert.equal(expiryDays('2026-12-30','2026-12-28'),2);
assert.equal(expiryDays('2027-01-29','2026-12-28'),32);
assert.equal(expiryDays('2026-12-30','2026-12-30'),0);
assert.equal(expiryDays('2026-12-30','2026-12-31'),null);
assert.equal(expiryDays(null,'2026-12-28'),null);
assert.equal(exactDate('2027-02-30'),false);
assert.equal(expiryBand(bands,'2026-12-30').techo,2031.45);
assert.equal(expiryBand(bands,'2027-01-29').techo,2061.39);
assert.equal(expiryBand(bands,'2027-02-26').official,false);
assert.equal(expiryBand(bands,'2026-12-31'),null);
assert.equal(expiryBand(bands,null),null);
const row={ceiling:2032.88,ceilingDate:'2026-12-31',status:'OFICIAL',official:true};
assert.equal(projectionCeiling(row,{expiry:'2026-12-30'},bands).techo,2031.45);
assert.equal(projectionCeiling(row,{expiry:'2026-12-31'},bands).techo,null);
assert.equal(projectionCeiling(row,null,bands).techo,2032.88);
const snap=JSON.parse(fs.readFileSync('data/futuros-ultimo.json','utf8'));
assert.equal(snap.expiry_source,'A3 CEM2 /api/v2/symbols');
assert.ok(Object.values(snap.contracts).every(q=>exactDate(q.expiry)&&q.expiry>=snap.date));
if(process.argv[2]){
    const feed=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
    const b={official:Object.fromEntries(feed.official_daily.map(r=>[r.date,r])),projected:Object.fromEntries(feed.projected_daily.map(r=>[r.date,r]))};
    const rows=Object.entries(snap.contracts).map(([k,q])=>{
        const band=expiryBand(b,q.expiry);
        const monthly=feed.monthly_ceiling.find(r=>r.month===q.expiry.slice(0,7));
        return {contrato:k,vencimiento:q.expiry,ajuste:q.settlement,techoAntes:monthly?.techo??null,techoAhora:band?.techo??null,
            status:band?.status??'SIN DATO',dias:expiryDays(q.expiry,snap.date)};
    });
    console.log('CRUCE REM TRACKER',JSON.stringify(rows));
    assert.ok(rows.every(r=>r.dias!==null));
    // No completar fechas sin publicación. Se admite un hueco explícito si el feed aún no cubre el horizonte.
}
console.log('Validado: fecha exacta, prioridad oficial, proyección, fecha ausente y vencimiento del día.');
