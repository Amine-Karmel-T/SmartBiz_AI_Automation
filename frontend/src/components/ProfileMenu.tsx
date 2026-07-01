import {ChevronDown, LogOut, Mail, ShieldCheck, X} from 'lucide-react';
import {useEffect, useRef, useState} from 'react';
import type {User} from '../types';

const roleLabel={AGENT:'Agent commercial',CASHIER:'Caissier',MANAGER:'Manager financier',DELIVERY:'Livreur'} as const;

export default function ProfileMenu({user,onLogout}:{user:User;onLogout:()=>void}){
  const[open,setOpen]=useState(false); const ref=useRef<HTMLDivElement>(null);
  useEffect(()=>{const close=(e:MouseEvent)=>{if(ref.current&&!ref.current.contains(e.target as Node))setOpen(false)};document.addEventListener('mousedown',close);return()=>document.removeEventListener('mousedown',close)},[]);
  return <div className="profile-menu" ref={ref}>
    <button className={`profile-pill ${open?'active':''}`} onClick={()=>setOpen(!open)} aria-label="Profil utilisateur">
      <img src={user.avatar_url||`/avatars/${user.role.toLowerCase()}.svg`}/><span>{user.first_name||user.username}</span><ChevronDown size={15}/>
    </button>
    {open&&<div className="profile-popover">
      <header><div><span>COMPTE CONNECTÉ</span><h3>{user.first_name} {user.last_name}</h3></div><button className="icon-ghost" onClick={()=>setOpen(false)}><X size={17}/></button></header>
      <div className="profile-summary"><img src={user.avatar_url||`/avatars/${user.role.toLowerCase()}.svg`}/><div><b>{roleLabel[user.role]}</b><span>{user.company_name}</span></div></div>
      <div className="profile-detail"><Mail size={16}/><span>{user.email||'Aucun e-mail'}</span></div>
      <div className="profile-detail"><ShieldCheck size={16}/><span>Session sécurisée</span></div>
      <button className="profile-logout" onClick={onLogout}><LogOut size={17}/>Se déconnecter</button>
    </div>}
  </div>
}
