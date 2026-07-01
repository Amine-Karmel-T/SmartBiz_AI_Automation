import {useMemo,useState} from 'react';
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query';
import {Grid2X2,LoaderCircle,PackagePlus,Plus,Search,Table2,Trash2,TriangleAlert,X} from 'lucide-react';
import api,{apiError} from '../api';
import type{Paginated,Product,User} from '../types';
import {Empty,Loading,PageHeader,money} from '../components/UI';

type ProductDraft={
 sku:string;barcode:string;name:string;brand:string;category:string;description:string;
 product_type:'PRODUCT'|'SERVICE';sale_price:number;purchase_price:number;stock:number;
 low_stock_threshold:number;warranty_months:number;image_key:string;is_active:boolean;
};

type ReorderDraft={quantity:number;unit_cost:number;method:string;reference:string};

const emptyDraft:ProductDraft={
 sku:'',barcode:'',name:'',brand:'',category:'Accessoires',description:'',product_type:'PRODUCT',
 sale_price:0,purchase_price:0,stock:0,low_stock_threshold:2,warranty_months:0,image_key:'generic',is_active:true,
};

const illustrations=[
 ['generic','Générique'],['lap-len-e14','Ordinateur portable'],['mon-24-ips','Écran'],
 ['mou-log-m185','Souris / accessoire'],['prn-hp-107a','Imprimante'],['rtr-tp-archer','Réseau'],
 ['ssd-512','Stockage'],['ram-8-ddr4','Composant'],['bag-15','Sacoche'],
];

function reorderQuantity(product:Product){
 const stock=Number(product.stock||0);const threshold=Number(product.low_stock_threshold||2);
 return Math.max(1,Math.ceil(Math.max(threshold*2-stock,threshold||1)));
}

export default function Products({user}:{user:User}){
 const qc=useQueryClient();
 const[search,setSearch]=useState('');const[category,setCategory]=useState('Tous');
 const[view,setView]=useState<'grid'|'table'>('grid');const[showAdd,setShowAdd]=useState(false);
 const[deleteTarget,setDeleteTarget]=useState<Product|null>(null);const[draft,setDraft]=useState<ProductDraft>(emptyDraft);
 const[reorderTarget,setReorderTarget]=useState<Product|null>(null);
 const[reorderDraft,setReorderDraft]=useState<ReorderDraft>({quantity:1,unit_cost:0,method:'CASH',reference:''});
 const q=useQuery({queryKey:['products'],queryFn:()=>api.get<Paginated<Product>>('/commerce/products/?page_size=100').then(r=>r.data)});
 const create=useMutation({mutationFn:(payload:ProductDraft)=>api.post('/commerce/products/',payload),onSuccess:()=>{setShowAdd(false);setDraft(emptyDraft);qc.invalidateQueries({queryKey:['products']})}});
 const remove=useMutation({mutationFn:(id:number)=>api.delete(`/commerce/products/${id}/`),onSuccess:()=>{setDeleteTarget(null);qc.invalidateQueries({queryKey:['products']})}});
 const reorder=useMutation({
  mutationFn:({id,payload}:{id:number;payload:ReorderDraft})=>api.post(`/commerce/products/${id}/reorder/`,payload),
  onSuccess:()=>{setReorderTarget(null);qc.invalidateQueries({queryKey:['products']});qc.invalidateQueries({queryKey:['expenses']});},
 });
 const categories=useMemo(()=>['Tous',...Array.from(new Set((q.data?.results||[]).map(p=>p.category).filter(Boolean)))],[q.data]);
 const data=(q.data?.results||[]).filter(p=>(category==='Tous'||p.category===category)&&`${p.name} ${p.brand} ${p.sku}`.toLowerCase().includes(search.toLowerCase()));
 const valuation=data.reduce((sum,p)=>sum+Number(p.stock)*Number(p.purchase_price),0);
 const manager=user.role==='MANAGER';
 const set=<K extends keyof ProductDraft>(key:K,value:ProductDraft[K])=>setDraft(old=>({...old,[key]:value}));
 const submit=()=>create.mutate(draft);
 const openReorder=(product:Product)=>{setReorderTarget(product);setReorderDraft({quantity:reorderQuantity(product),unit_cost:Number(product.purchase_price||0),method:'CASH',reference:''});};
 const reorderAmount=reorderDraft.quantity*reorderDraft.unit_cost;
 return <>
  <PageHeader eyebrow={manager?'GESTION DU CATALOGUE':'CATALOGUE COMMERCIAL'} title="Matériel informatique" subtitle={manager?`Ajout, réapprovisionnement et valorisation du stock · ${money(valuation)}`:'Produits illustrés, prix en Ariary, disponibilité et garantie.'}/>
  <section className="surface">
   <div className="product-page-toolbar">
    <div className="search-box"><Search/><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Produit, marque ou référence…"/></div>
    <div className="category-tabs compact-tabs">{categories.map(c=><button key={c} className={category===c?'active':''} onClick={()=>setCategory(c)}>{c}</button>)}</div>
    <div className="view-switch"><button className={view==='grid'?'active':''} onClick={()=>setView('grid')} aria-label="Vue grille"><Grid2X2/></button><button className={view==='table'?'active':''} onClick={()=>setView('table')} aria-label="Vue tableau"><Table2/></button></div>
    {manager&&<button className="btn btn-primary add-product-btn" onClick={()=>setShowAdd(true)}><Plus/>Ajouter un produit</button>}
   </div>
   {q.isError&&<div className="error-box">{apiError(q.error,'Le catalogue est inaccessible.')}</div>}
   {q.isLoading?<Loading/>:data.length?view==='grid'?
    <div className="inventory-grid">{data.map(p=><article className="inventory-card" key={p.id}>
     <div className="inventory-visual photo"><img src={p.image_url}/>{p.low_stock&&<i><TriangleAlert/>Stock faible</i>}{manager&&p.low_stock&&p.product_type==='PRODUCT'&&<button className="product-reorder" onClick={()=>openReorder(p)} aria-label={`Recommander ${p.name}`} title="Recommander ce produit"><PackagePlus/>Recommander</button>}{manager&&<button className="product-delete" onClick={()=>setDeleteTarget(p)} aria-label={`Supprimer ${p.name}`} title="Supprimer du catalogue"><Trash2/></button>}</div>
     <div className="inventory-copy"><small>{p.sku} · {p.brand||'Sans marque'}</small><h3>{p.name}</h3><p>{p.category} · Garantie {p.warranty_months} mois</p><strong>{money(p.sale_price)}</strong><div className="stock-line"><span>Disponible</span><b className={p.low_stock?'danger-text':'green-text'}>{p.product_type==='SERVICE'?'Service':`${Number(p.stock)} unité(s)`}</b></div>{manager&&<><div className="manager-cost"><span>Coût unitaire</span><b>{money(p.purchase_price)}</b></div><div className="manager-cost"><span>Valeur stock</span><b>{money(Number(p.purchase_price)*Number(p.stock))}</b></div></>}</div>
    </article>)}</div>:
    <div className="table-wrap"><table className="data-table"><thead><tr><th>Image</th><th>Référence</th><th>Produit</th><th>Catégorie</th>{manager&&<th>Achat</th>}<th>Vente</th><th>Stock</th><th>État</th>{manager&&<th/>}</tr></thead><tbody>{data.map(p=><tr key={p.id}><td><img className="table-product-image" src={p.image_url}/></td><td><code>{p.sku}</code></td><td><b>{p.name}</b><small>{p.brand}</small></td><td>{p.category}</td>{manager&&<td>{money(p.purchase_price)}</td>}<td><b>{money(p.sale_price)}</b></td><td>{p.product_type==='SERVICE'?'—':Number(p.stock)}</td><td>{p.low_stock?<span className="alert-text"><TriangleAlert/>À surveiller</span>:<span className="green-text">Disponible</span>}</td>{manager&&<td><div className="table-actions">{p.low_stock&&p.product_type==='PRODUCT'&&<button className="icon-ghost" onClick={()=>openReorder(p)} title="Recommander"><PackagePlus/></button>}<button className="icon-ghost danger-icon" onClick={()=>setDeleteTarget(p)} title="Supprimer"><Trash2/></button></div></td>}</tr>)}</tbody></table></div>
   :<Empty text="Aucun produit ne correspond aux filtres." icon={<Grid2X2/>}/>} 
  </section>
  {showAdd&&<div className="modal-backdrop" onMouseDown={()=>setShowAdd(false)}><div className="modal-card product-modal" onMouseDown={e=>e.stopPropagation()}>
   <div className="modal-head"><div><span>NOUVEAU PRODUIT</span><h2>Ajouter au catalogue</h2></div><button className="icon-ghost" onClick={()=>setShowAdd(false)}><X/></button></div>
   <div className="product-form-grid">
    <label className="field"><span>Référence SKU *</span><input value={draft.sku} onChange={e=>set('sku',e.target.value.toUpperCase())} placeholder="EX. LAP-HP-001"/></label>
    <label className="field"><span>Code-barres</span><input value={draft.barcode} onChange={e=>set('barcode',e.target.value)} /></label>
    <label className="field span-2"><span>Nom du produit *</span><input value={draft.name} onChange={e=>set('name',e.target.value)} placeholder="Nom commercial"/></label>
    <label className="field"><span>Marque</span><input value={draft.brand} onChange={e=>set('brand',e.target.value)}/></label>
    <label className="field"><span>Catégorie *</span><input value={draft.category} onChange={e=>set('category',e.target.value)}/></label>
    <label className="field"><span>Type</span><select value={draft.product_type} onChange={e=>set('product_type',e.target.value as 'PRODUCT'|'SERVICE')}><option value="PRODUCT">Produit</option><option value="SERVICE">Service</option></select></label>
    <label className="field"><span>Illustration</span><select value={draft.image_key} onChange={e=>set('image_key',e.target.value)}>{illustrations.map(([v,l])=><option value={v} key={v}>{l}</option>)}</select></label>
    <label className="field"><span>Prix d’achat (Ar)</span><input type="number" min="0" value={draft.purchase_price} onChange={e=>set('purchase_price',Number(e.target.value))}/></label>
    <label className="field"><span>Prix de vente (Ar) *</span><input type="number" min="0" value={draft.sale_price} onChange={e=>set('sale_price',Number(e.target.value))}/></label>
    <label className="field"><span>Stock initial</span><input type="number" min="0" step="0.01" value={draft.stock} onChange={e=>set('stock',Number(e.target.value))}/></label>
    <label className="field"><span>Seuil d’alerte</span><input type="number" min="0" step="0.01" value={draft.low_stock_threshold} onChange={e=>set('low_stock_threshold',Number(e.target.value))}/></label>
    <label className="field"><span>Garantie (mois)</span><input type="number" min="0" value={draft.warranty_months} onChange={e=>set('warranty_months',Number(e.target.value))}/></label>
    <label className="field span-2"><span>Description</span><textarea value={draft.description} onChange={e=>set('description',e.target.value)} rows={3}/></label>
   </div>
   {create.isError&&<div className="error-box">{apiError(create.error,'Le produit n’a pas pu être ajouté.')}</div>}
   <div className="modal-actions"><button className="btn btn-secondary" onClick={()=>setShowAdd(false)}>Annuler</button><button className="btn btn-primary" disabled={create.isPending||!draft.sku.trim()||!draft.name.trim()||draft.sale_price<0} onClick={submit}>{create.isPending?<LoaderCircle className="spin"/>:<Plus/>}Ajouter le produit</button></div>
  </div></div>}
  {reorderTarget&&<div className="modal-backdrop" onMouseDown={()=>setReorderTarget(null)}><div className="modal-card product-modal" onMouseDown={e=>e.stopPropagation()}>
   <div className="modal-head"><div><span>RÉAPPROVISIONNEMENT</span><h2>Recommander {reorderTarget.name}</h2></div><button className="icon-ghost" onClick={()=>setReorderTarget(null)}><X/></button></div>
   <div className="reorder-summary"><PackagePlus/><div><span>Stock actuel : <b>{Number(reorderTarget.stock)} unité(s)</b></span><span>Seuil d’alerte : <b>{Number(reorderTarget.low_stock_threshold||0)} unité(s)</b></span></div></div>
   <div className="product-form-grid">
    <label className="field"><span>Quantité à recommander</span><input type="number" min="1" step="1" value={reorderDraft.quantity} onChange={e=>setReorderDraft(old=>({...old,quantity:Number(e.target.value)}))}/></label>
    <label className="field"><span>Coût unitaire d’achat</span><input type="number" min="0" value={reorderDraft.unit_cost} onChange={e=>setReorderDraft(old=>({...old,unit_cost:Number(e.target.value)}))}/></label>
    <label className="field"><span>Moyen de paiement</span><select value={reorderDraft.method} onChange={e=>setReorderDraft(old=>({...old,method:e.target.value}))}><option value="CASH">Espèces</option><option value="BANK">Virement</option><option value="MVOLA">MVola</option><option value="ORANGE_MONEY">Orange Money</option><option value="AIRTEL_MONEY">Airtel Money</option></select></label>
    <label className="field"><span>Référence fournisseur</span><input value={reorderDraft.reference} onChange={e=>setReorderDraft(old=>({...old,reference:e.target.value}))} placeholder="Facture, bon ou référence…"/></label>
   </div>
   <div className="reorder-total"><span>Dépense enregistrée</span><strong>{money(reorderAmount)}</strong></div>
   {reorder.isError&&<div className="error-box">{apiError(reorder.error,'Le réapprovisionnement n’a pas pu être enregistré.')}</div>}
   <div className="modal-actions"><button className="btn btn-secondary" onClick={()=>setReorderTarget(null)}>Annuler</button><button className="btn btn-primary" disabled={reorder.isPending||reorderDraft.quantity<=0||reorderDraft.unit_cost<0} onClick={()=>reorder.mutate({id:reorderTarget.id,payload:reorderDraft})}>{reorder.isPending?<LoaderCircle className="spin"/>:<PackagePlus/>}Valider le réapprovisionnement</button></div>
  </div></div>}
  {deleteTarget&&<div className="modal-backdrop" onMouseDown={()=>setDeleteTarget(null)}><div className="modal-card confirm-modal" onMouseDown={e=>e.stopPropagation()}><div className="confirm-icon"><Trash2/></div><h2>Retirer ce produit ?</h2><p><b>{deleteTarget.name}</b> ne sera plus proposé dans les nouvelles commandes. Les anciennes factures resteront intactes.</p>{remove.isError&&<div className="error-box">{apiError(remove.error,'La suppression a échoué.')}</div>}<div className="modal-actions"><button className="btn btn-secondary" onClick={()=>setDeleteTarget(null)}>Annuler</button><button className="btn btn-danger" disabled={remove.isPending} onClick={()=>remove.mutate(deleteTarget.id)}>{remove.isPending?<LoaderCircle className="spin"/>:<Trash2/>}Supprimer</button></div></div></div>}
 </>
}
