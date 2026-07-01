import type{ReactNode}from'react';
import type{Role,User}from'../types';
import{NavLink,useLocation}from'react-router-dom';
import{BarChart3,Boxes,CircleDollarSign,ClipboardList,FileBarChart,LogOut,Menu,MessageSquareMore,ReceiptText,ShoppingCart,WalletCards,X,Truck,HandCoins}from'lucide-react';
import{useMemo,useState}from'react';
import NotificationCenter from'./NotificationCenter';
import GlobalCommand from'./GlobalCommand';
import ProfileMenu from'./ProfileMenu';

type NavItem={to:string;label:string;icon:any;roles:Role[]};
const links:NavItem[]=[
 {to:'/',label:'Vue générale',icon:BarChart3,roles:['AGENT','CASHIER','MANAGER','DELIVERY']},
 {to:'/inbox',label:'WhatsApp',icon:MessageSquareMore,roles:['AGENT']},
 {to:'/new-order',label:'Nouvelle commande',icon:ShoppingCart,roles:['AGENT']},
 {to:'/orders',label:'Commandes à valider',icon:ClipboardList,roles:['AGENT']},
 {to:'/products',label:'Catalogue',icon:Boxes,roles:['AGENT']},
 {to:'/products',label:'Produits & stock',icon:Boxes,roles:['MANAGER']},
 {to:'/cashier',label:'À encaisser',icon:CircleDollarSign,roles:['CASHIER']},
 {to:'/transactions',label:'Transactions caisse',icon:ReceiptText,roles:['CASHIER']},
 {to:'/closure',label:'Clôture',icon:WalletCards,roles:['CASHIER']},
 {to:'/finance',label:'Bilan financier',icon:FileBarChart,roles:['MANAGER']},
 {to:'/finance/transactions',label:'Journal des paiements',icon:ReceiptText,roles:['MANAGER']},
 {to:'/finance/expenses',label:'Dépenses',icon:WalletCards,roles:['MANAGER']},
 {to:'/manager/orders',label:'Suivi des ventes',icon:ClipboardList,roles:['MANAGER']},
 {to:'/deliveries',label:'Livraisons',icon:Truck,roles:['AGENT','MANAGER']},
 {to:'/delivery',label:'Mes livraisons',icon:Truck,roles:['DELIVERY']},
 {to:'/cashier/remittances',label:'Remises livreurs',icon:HandCoins,roles:['CASHIER']},
];
const roleLabel:Record<Role,string>={AGENT:'Agent commercial',CASHIER:'Caissier',MANAGER:'Manager financier',DELIVERY:'Livreur'};
const pageTitles:Record<string,string>={'/':'Vue générale','/new-order':'Nouvelle commande','/orders':'Commandes à valider','/inbox':'WhatsApp','/cashier':'Commandes à encaisser','/transactions':'Transactions caisse','/closure':'Clôture de caisse','/manager/orders':'Suivi des ventes','/products':'Catalogue informatique','/finance':'Bilan financier','/finance/transactions':'Journal des paiements','/finance/expenses':'Dépenses','/deliveries':'Gestion des livraisons','/delivery':'Mes livraisons','/cashier/remittances':'Remises des livreurs'};

export default function Layout({user,onLogout,children}:{user:User;onLogout:()=>void;children:ReactNode}){
 const[open,setOpen]=useState(false);const[compact,setCompact]=useState(false);const location=useLocation();const nav=useMemo(()=>links.filter(x=>x.roles.includes(user.role)),[user.role]);
 return <div className={`app-shell ${compact?'compact':''}`}>
  <aside className={`sidebar ${open?'open':''}`}>
   <div className="brand brand-button" role="button" tabIndex={0} onClick={()=>setCompact(!compact)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' ')setCompact(!compact)}} title="Réduire ou développer le menu">
    <img src="/brand/smartbiz-logo.svg" alt="SmartBiz"/><div className="brand-copy"><b>SmartBiz AI</b><span>Commerce augmenté</span></div><span className="collapse-hint">↔</span>
    <button className="mobile-close icon-ghost" onClick={e=>{e.stopPropagation();setOpen(false)}} aria-label="Fermer le menu"><X size={20}/></button>
   </div>
   <div className="workspace-card"><div className="workspace-icon">TN</div><div><b>{user.company_name||'TechNova'}</b><span>Madagascar · Ariary</span></div></div>
   <nav className="main-nav">{nav.map(({to,label,icon:Icon})=><NavLink key={to} to={to} end onClick={()=>setOpen(false)}><Icon size={20}/><span>{label}</span><i/></NavLink>)}</nav>
   <div className="sidebar-bottom"><div className="ai-system-card"><span>SMARTBIZ ASSISTANCE</span><b>IA assistée</b><small>Français · Malagasy</small><i/></div><div className="user-card"><img className="avatar-img" src={user.avatar_url||`/avatars/${user.role.toLowerCase()}.svg`} alt="Profil"/><div><b>{user.first_name||user.username}</b><span>{roleLabel[user.role]}</span></div><button className="icon-ghost" onClick={onLogout} title="Déconnexion"><LogOut size={18}/></button></div></div>
  </aside>
  <main className="main">
   <header className="topbar"><button className="menu-button icon-ghost" onClick={()=>setOpen(true)} aria-label="Ouvrir le menu"><Menu/></button><div className="breadcrumb"><span>SMARTBIZ AI</span><b>{pageTitles[location.pathname]||'Espace professionnel'}</b></div><GlobalCommand role={user.role}/><div className="topbar-actions"><span className="live-dot"><i/> Connexion active</span><NotificationCenter/><ProfileMenu user={user} onLogout={onLogout}/></div></header>
   <section className="content">{children}</section>
  </main>
  {open&&<div className="overlay" onClick={()=>setOpen(false)}/>} 
 </div>
}
