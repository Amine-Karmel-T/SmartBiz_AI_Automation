import {useMutation, useQuery, useQueryClient} from '@tanstack/react-query';
import {Bell, Bot, CheckCheck, CircleDollarSign, MessageCircle, ShoppingBag, X} from 'lucide-react';
import {useEffect, useRef, useState} from 'react';
import {useNavigate} from 'react-router-dom';
import api from '../api';
import type {NotificationItem} from '../types';
import {dateTime} from './UI';

const icons: Record<string, any> = {
  AI_ORDER: Bot,
  CASHIER_ORDER: ShoppingBag,
  PAYMENT: CircleDollarSign,
  MESSAGE: MessageCircle,
};

type Summary = {unread: number; results: NotificationItem[]};

export default function NotificationCenter() {
  const [open, setOpen] = useState(false);
  const [messageToast, setMessageToast] = useState<NotificationItem | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const initialized = useRef(false);
  const seenIds = useRef(new Set<number>());
  const toastTimer = useRef<number | null>(null);
  const nav = useNavigate();
  const qc = useQueryClient();
  const query = useQuery({
    queryKey: ['notification-summary'],
    queryFn: () => api.get<Summary>('/operations/notifications/summary/').then(response => response.data),
    refetchInterval: 8000,
  });
  const read = useMutation({
    mutationFn: (id: number) => api.post(`/operations/notifications/${id}/mark-read/`),
    onMutate: async (id) => {
      await qc.cancelQueries({queryKey: ['notification-summary']});
      qc.setQueryData<Summary>(['notification-summary'], old => old ? {
        unread: Math.max(0, old.unread - (old.results.find(item => item.id === id)?.is_read ? 0 : 1)),
        results: old.results.map(item => item.id === id ? {...item, is_read: true} : item),
      } : old);
    },
    onSettled: () => qc.invalidateQueries({queryKey: ['notification-summary']}),
  });
  const markAll = useMutation({
    mutationFn: () => api.post('/operations/notifications/mark-all-read/'),
    onMutate: () => qc.setQueryData<Summary>(['notification-summary'], old => old ? {
      unread: 0,
      results: old.results.map(item => ({...item, is_read: true})),
    } : old),
    onSettled: () => qc.invalidateQueries({queryKey: ['notification-summary']}),
  });

  useEffect(() => {
    const close = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);

  useEffect(() => {
    const results = query.data?.results || [];
    if (!initialized.current) {
      results.forEach(item => seenIds.current.add(item.id));
      initialized.current = true;
      return;
    }
    const incoming = results
      .filter(item => !seenIds.current.has(item.id))
      .sort((left, right) => left.id - right.id);
    results.forEach(item => seenIds.current.add(item.id));
    const latestMessage = incoming.filter(item => item.kind === 'MESSAGE' && !item.is_read).at(-1);
    if (!latestMessage) return;
    setMessageToast(latestMessage);
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setMessageToast(null), 5500);
  }, [query.data]);

  useEffect(() => () => {
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
  }, []);

  const go = async (notification: NotificationItem) => {
    if (!notification.is_read) {
      try { await read.mutateAsync(notification.id); } catch { /* navigation remains available */ }
    }
    setOpen(false);
    if (notification.target_path) nav(notification.target_path);
  };

  return <div className="notification-center" ref={ref}>
    <button className={`notification-bell ${open ? 'active' : ''}`} onClick={() => setOpen(!open)} aria-label="Notifications">
      <Bell size={20}/>{(query.data?.unread || 0) > 0 && <b>{Math.min(99, query.data!.unread)}</b>}
    </button>
    {open && <div className="notification-popover">
      <header><div><span>CENTRE D’ACTIVITÉ</span><h3>Notifications</h3></div><button className="icon-ghost" onClick={() => setOpen(false)}><X size={18}/></button></header>
      <div className="notification-actions"><small>{query.data?.unread || 0} non lue(s)</small><button onClick={() => markAll.mutate()} disabled={markAll.isPending}><CheckCheck size={15}/>Tout marquer comme lu</button></div>
      <div className="notification-list">
        {query.data?.results?.length ? query.data.results.map(notification => {
          const Icon = icons[notification.kind] || Bell;
          return <button key={notification.id} className={notification.is_read ? 'read' : ''} onClick={() => void go(notification)}>
            <div className={`notification-kind kind-${notification.kind.toLowerCase()}`}><Icon size={18}/></div>
            <div><b>{notification.title}</b><p>{notification.message}</p><span>{dateTime(notification.created_at)}</span></div>
            {!notification.is_read && <i/>}
          </button>;
        }) : <div className="notifications-empty"><Bell/><b>Aucune notification</b><span>Les événements IA, commandes et paiements apparaîtront ici.</span></div>}
      </div>
    </div>}
    {messageToast && <div className="message-notification-toast" role="status" aria-live="polite">
      <div className="message-toast-icon"><MessageCircle/></div>
      <button className="message-toast-content" onClick={() => void go(messageToast)}>
        <span>NOUVEAU MESSAGE CLIENT</span>
        <b>{messageToast.title}</b>
        <p>{messageToast.message}</p>
      </button>
      <button className="message-toast-close" onClick={() => setMessageToast(null)} aria-label="Fermer la notification"><X/></button>
    </div>}
  </div>;
}
