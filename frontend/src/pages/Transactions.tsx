import{useMemo,useState}from'react';
import{useQuery}from'@tanstack/react-query';
import{Download,Search}from'lucide-react';
import api from'../api';import{Empty,Loading,PageHeader,dateTime,money}from'../components/UI';
import{downloadCsv}from'../export';
const logo:Record<string,string>={MVOLA:'/operators/mvola.svg',ORANGE_MONEY:'/operators/orange-money.svg',AIRTEL_MONEY:'/operators/airtel-money.svg'};
type Payment={id:number;invoice_number:string;paid_at:string;method:string;reference:string;amount:string};
export default function Transactions({manager=false}:{manager?:boolean}){
 const[search,setSearch]=useState('');
 const q=useQuery({queryKey:['payments'],queryFn:()=>api.get('/commerce/payments/?page_size=100').then(r=>r.data),refetchInterval:15000});
 const data=useMemo(()=>{const n=search.trim().toLowerCase();return(q.data?.results||[]).filter((p:Payment)=>!n||`${p.invoice_number} ${p.method} ${p.reference}`.toLowerCase().includes(n))},[q.data,search]);
 const exportRows=()=>downloadCsv(`paiements-${new Date().toISOString().slice(0,10)}.csv`,['Facture','Date','Moyen','Référence','Montant MGA'],data.map((p:Payment)=>[p.invoice_number,new Date(p.paid_at).toLocaleString('fr-FR'),p.method,p.reference,p.amount]));
 return <><PageHeader eyebrow={manager?'JOURNAL COMPTABLE':'HISTORIQUE CAISSE'} title={manager?'Journal des paiements':'Transactions'} subtitle={manager?'Consultation en lecture seule des encaissements et des références de paiement.':'Retrouvez tous les encaissements validés par la caisse.'} action={<button className="btn btn-secondary" disabled={!data.length} onClick={exportRows}><Download/>Exporter CSV</button>}/><section className="surface"><div className="list-toolbar"><div className="search-box"><Search/><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Facture, référence ou moyen de paiement…"/></div></div>{q.isLoading?<Loading/>:data.length?<div className="table-wrap"><table className="data-table"><thead><tr><th>Facture</th><th>Date et heure</th><th>Moyen</th><th>Référence</th><th>Montant</th></tr></thead><tbody>{data.map((p:Payment)=><tr key={p.id}><td><b>{p.invoice_number}</b></td><td>{dateTime(p.paid_at)}</td><td>{logo[p.method]?<span className="operator-table"><img src={logo[p.method]}/></span>:<span className="method-chip">{p.method.replaceAll('_',' ')}</span>}</td><td><code>{p.reference||'—'}</code></td><td><b className="green-text">+ {money(p.amount)}</b></td></tr>)}</tbody></table></div>:<Empty text="Aucun paiement ne correspond à la recherche."/>}</section></>
}
