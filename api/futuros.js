// A3 Mercados CEM2: últimas operaciones de la rueda, no precios de ajuste.
// No guarda operaciones ni expone ticks crudos; el histórico se actualiza por separado.
const API = 'https://apicem.matbarofex.com.ar/api/v2/tick-prices';
const TZ = 'America/Argentina/Buenos_Aires';
const MONTHS = 'ENE FEB MAR ABR MAY JUN JUL AGO SEP OCT NOV DIC'.split(' ');
const dayFormat = new Intl.DateTimeFormat('en-CA',{timeZone:TZ,year:'numeric',month:'2-digit',day:'2-digit'});
const timeFormat = new Intl.DateTimeFormat('en-GB',{timeZone:TZ,hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
export function session(now) {
  const date=dayFormat.format(now), weekday=new Date(date+'T12:00:00Z').getUTCDay();
  const [h,m]=timeFormat.format(now).split(':').map(Number);
  return {date,open:weekday>=1&&weekday<=5&&h*60+m>=600&&h*60+m<900};
}
export function contracts(date) {
  const [year,month] = date.split('-').map(Number);
  return Array.from({length:12},(_,i)=>{
    const d=new Date(Date.UTC(year,month-1+i,1)), y=d.getUTCFullYear(), m=d.getUTCMonth()+1;
    return {key:MONTHS[m-1]+' '+String(y).slice(-2),symbol:'DLR'+String(m).padStart(2,'0')+y};
  });
}
export async function lastTrade(symbol,date,now,fetcher=fetch) {
  const params=new URLSearchParams({symbol,from:date+'T00:00:00.000Z',to:now.toISOString(),page:'1',pageSize:'500'});
  async function page(n){
    params.set('page',String(n));
    const r=await fetcher(API+'?'+params,{headers:{Accept:'application/json'},signal:AbortSignal.timeout(10000)});
    if(!r.ok)throw Error('CEM2 HTTP '+r.status);
    const o=await r.json();
    if(!Array.isArray(o.data)||!Number.isInteger(o.totalEntries)||o.totalEntries<0)throw Error('CEM2 response invalid');
    return o;
  }
  const first=await page(1);
  // CEM2 entrega orden cronológico por defecto (validado en la prueba de contrato).
  // Evita descargar el universo de ticks: solo primera y última página.
  const n=Math.ceil(first.totalEntries/(first.pageSize||500));
  const tail=n>1?await page(n):first;
  const rows=tail.data.filter(row=>row.symbol===symbol&&Number.isFinite(row.price)&&row.price>0&&typeof row.dateTime==='string'&&Number.isFinite(Date.parse(row.dateTime))&&dayFormat.format(new Date(row.dateTime))===date&&Date.parse(row.dateTime)<=now.getTime());
  const last=rows.sort((a,b)=>Date.parse(b.dateTime)-Date.parse(a.dateTime))[0];
  return last ? {ultimo:last.price,fechaHora:last.dateTime} : null;
}
export default async function handler(req,res) {
  if(req.method!=='GET'){res.status(405).json({error:'Method not allowed'});return;}
  const now=new Date(), {date,open}=session(now);
  res.setHeader('Cache-Control','public, s-maxage=120, stale-while-revalidate=60');
  if(!open){res.status(200).json({open:false,date,source:'A3 CEM2',reason:'outside_session'});return;}
  const quotes={}, errors=[];
  const list=contracts(date);
  // Límite de concurrencia; no se consulta cada operación ni se publica el volumen parcial.
  for(let i=0;i<list.length;i+=4){
    await Promise.all(list.slice(i,i+4).map(async ({key,symbol})=>{
      try {const q=await lastTrade(symbol,date,now);if(q)quotes[key]=q;}
      catch(e){errors.push(key);}
    }));
  }
  if(!Object.keys(quotes).length&&errors.length){
    res.setHeader('Cache-Control','no-store');
    res.status(502).json({open:true,date,source:'A3 CEM2',quotes:{},errors,reason:'upstream_error'});return;
  }
  res.status(200).json({open:true,date,source:'A3 CEM2',quotes,errors,queriedAt:now.toISOString()});
}
