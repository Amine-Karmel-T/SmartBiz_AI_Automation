import {Search, X} from 'lucide-react';
import {useEffect, useMemo, useRef, useState} from 'react';
import {useNavigate} from 'react-router-dom';
import type {Role} from '../types';

type Command = {label:string; description:string; path:string; roles:Role[]; keywords:string};

const commands:Command[] = [
  {label:'Vue générale',description:'Retour au tableau de bord',path:'/',roles:['AGENT','CASHIER','MANAGER'],keywords:'accueil dashboard'},
  {label:'WhatsApp et Messenger',description:'Ouvrir les conversations clients',path:'/inbox',roles:['AGENT'],keywords:'chat message client ia'},
  {label:'Nouvelle commande',description:'Créer une commande manuelle',path:'/new-order',roles:['AGENT'],keywords:'vente panier produit'},
  {label:'Commandes à valider',description:'Vérifier les commandes préparées',path:'/orders',roles:['AGENT'],keywords:'ia validation'},
  {label:'Catalogue informatique',description:'Consulter les produits et les stocks',path:'/products',roles:['AGENT'],keywords:'ordinateur produit stock'},
  {label:'À encaisser',description:'Ouvrir la file de caisse',path:'/cashier',roles:['CASHIER'],keywords:'paiement push espèces'},
  {label:'Transactions',description:'Voir les paiements validés',path:'/transactions',roles:['CASHIER'],keywords:'reçu historique'},
  {label:'Clôture de caisse',description:'Clôturer la journée',path:'/closure',roles:['CASHIER'],keywords:'comptage fermeture'},
  {label:'Bilan financier',description:'Consulter les indicateurs comptables',path:'/finance',roles:['MANAGER'],keywords:'bilan marge résultat'},
  {label:'Journal des paiements',description:'Contrôler les encaissements',path:'/finance/transactions',roles:['MANAGER'],keywords:'transaction paiement'},
  {label:'Dépenses',description:'Enregistrer et suivre les charges',path:'/finance/expenses',roles:['MANAGER'],keywords:'charge sortie argent'},
  {label:'Suivi des ventes',description:'Contrôler le circuit des commandes',path:'/manager/orders',roles:['MANAGER'],keywords:'vente commande contrôle'},
];

export default function GlobalCommand({role}:{role:Role}){
  const [value,setValue]=useState('');
  const [open,setOpen]=useState(false);
  const ref=useRef<HTMLDivElement>(null);
  const input=useRef<HTMLInputElement>(null);
  const navigate=useNavigate();
  const available=useMemo(()=>commands.filter(c=>c.roles.includes(role)),[role]);
  const results=useMemo(()=>{
    const q=value.trim().toLowerCase();
    return q ? available.filter(c=>`${c.label} ${c.description} ${c.keywords}`.toLowerCase().includes(q)) : available.slice(0,6);
  },[available,value]);
  useEffect(()=>{
    const key=(e:KeyboardEvent)=>{
      if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){
        e.preventDefault(); setOpen(true); requestAnimationFrame(()=>input.current?.focus());
      }
      if(e.key==='Escape')setOpen(false);
    };
    const click=(e:MouseEvent)=>{if(ref.current&&!ref.current.contains(e.target as Node))setOpen(false)};
    window.addEventListener('keydown',key); document.addEventListener('mousedown',click);
    return()=>{window.removeEventListener('keydown',key);document.removeEventListener('mousedown',click)};
  },[]);
  const go=(path:string)=>{navigate(path);setOpen(false);setValue('')};
  return <div className="command-search" ref={ref}>
    <div className={`global-search ${open?'focused':''}`}>
      <Search size={19}/>
      <input ref={input} value={value} onFocus={()=>setOpen(true)} onChange={e=>{setValue(e.target.value);setOpen(true)}} onKeyDown={e=>{if(e.key==='Enter'&&results[0])go(results[0].path)}} placeholder="Rechercher une fonction…"/>
      {value?<button className="search-clear" onClick={()=>setValue('')} aria-label="Effacer"><X size={15}/></button>:<kbd>Ctrl K</kbd>}
    </div>
    {open&&<div className="command-popover">
      <span>ACCÈS RAPIDE</span>
      {results.length?results.map(item=><button key={item.path} onClick={()=>go(item.path)}><Search size={16}/><div><b>{item.label}</b><small>{item.description}</small></div></button>):<div className="command-empty">Aucun résultat</div>}
    </div>}
  </div>
}
