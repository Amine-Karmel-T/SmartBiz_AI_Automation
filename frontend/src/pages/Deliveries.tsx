import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, MapPin, PackageCheck, Plus, Search, Truck } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import api, { apiError } from '../api';
import type { Delivery, Order, Paginated, User } from '../types';
import { Empty, Loading, PageHeader, Status, dateTime, money } from '../components/UI';

type Courier = { id: number; username: string; first_name: string; last_name: string };

export default function Deliveries({ user }: { user: User }) {
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const highlighted = Number(params.get('delivery') || 0);
  const [search, setSearch] = useState('');
  const [show, setShow] = useState(false);
  const [code, setCode] = useState<any>(null);
  const [error, setError] = useState('');

  const orders = useQuery({
    queryKey: ['delivery-orders'],
    queryFn: () => api.get<Paginated<Order>>('/commerce/orders/?page_size=100').then(r => r.data.results),
  });
  const deliveries = useQuery({
    queryKey: ['deliveries'],
    queryFn: () => api.get<Paginated<Delivery>>('/delivery/deliveries/?page_size=100').then(r => r.data.results),
    refetchInterval: 10_000,
  });
  const couriers = useQuery({
    queryKey: ['couriers'],
    queryFn: () => api.get<Courier[]>('/delivery/deliveries/couriers/').then(r => r.data),
    enabled: user.role === 'AGENT',
  });

  useEffect(() => {
    if (!highlighted || !deliveries.data?.some(item => item.id === highlighted)) return;
    window.setTimeout(() => {
      document.getElementById(`delivery-${highlighted}`)?.scrollIntoView({behavior: 'smooth', block: 'center'});
    }, 80);
  }, [highlighted, deliveries.data]);

  const rows = useMemo(() => {
    const needle = search.toLowerCase();
    return (deliveries.data || []).filter(d =>
      !needle || `${d.order_data.number} ${d.recipient_name} ${d.address} ${d.courier_name}`.toLowerCase().includes(needle),
    );
  }, [deliveries.data, search]);

  const candidates = (orders.data || []).filter(
    o => !deliveries.data?.some(d => d.order_data.id === o.id) && ['PAID', 'READY', 'AWAITING_PAYMENT', 'PARTIAL'].includes(o.status),
  );

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['deliveries'] });
    qc.invalidateQueries({ queryKey: ['delivery-orders'] });
    qc.invalidateQueries({ queryKey: ['dashboard'] });
  };

  const getCode = async (id: number) => {
    try {
      setCode((await api.get(`/delivery/deliveries/${id}/client-code/`)).data);
    } catch (e) {
      setError(apiError(e));
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="LOGISTIQUE RÉELLE"
        title="Livraisons et contre-remboursements"
        subtitle={user.role === 'AGENT'
          ? 'Préparez les missions, affectez le livreur et suivez la confirmation du client jusqu’à la caisse.'
          : 'Consultez le parcours de livraison, les espèces collectées et le rapprochement final sans intervenir dans les opérations.'}
        action={user.role === 'AGENT'
          ? <button className="btn btn-primary" onClick={() => setShow(true)}><Plus />Préparer une livraison</button>
          : undefined}
      />

      <section className="surface">
        <div className="list-toolbar">
          <div className="search-box"><Search /><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Commande, client, adresse, livreur…" /></div>
          <div className="delivery-legend"><span><i className="dot orange" />À affecter</span><span><i className="dot blue" />En route</span><span><i className="dot green" />Livrée</span></div>
        </div>
        {error && <div className="error-box">{error}</div>}
        {deliveries.isLoading ? <Loading /> : rows.length ? (
          <div className="delivery-grid">
            {rows.map(d => (
              <article id={`delivery-${d.id}`} className={`delivery-card ${highlighted === d.id ? 'highlighted' : ''}`} key={d.id}>
                <header>
                  <div className="delivery-icon"><Truck /></div>
                  <div className="grow"><span>{d.order_data.number}</span><h3>{d.recipient_name || 'Client sans identité'}</h3><small>{dateTime(d.created_at)}</small></div>
                  <Status value={d.status} />
                </header>
                <div className="delivery-address"><MapPin /><div><b>{d.address}</b><span>{d.city}{d.landmark ? ` · ${d.landmark}` : ''}</span></div></div>
                <div className="delivery-stats">
                  <div><span>Livreur</span><b>{d.courier_name}</b></div>
                  <div><span>Mode</span><b>{d.payment_mode === 'PREPAID' ? 'Prépayé' : 'À la livraison'}</b></div>
                  <div><span>À collecter</span><b>{money(d.amount_to_collect)}</b></div>
                </div>
                {d.status === 'FAILED' && d.failure_reason && <div className="warning-box"><span>{d.failure_reason}</span></div>}
                {user.role === 'AGENT' && ['PENDING_ASSIGNMENT', 'FAILED'].includes(d.status) && (
                  <AssignControl delivery={d} couriers={couriers.data || []} onDone={refresh} />
                )}
                <footer>
                  {user.role === 'AGENT' && <button className="btn btn-secondary" onClick={() => getCode(d.id)}><KeyRound />Code client</button>}
                  {d.navigation_url && <a className="btn btn-ghost" target="_blank" rel="noreferrer" href={d.navigation_url}><MapPin />Carte</a>}
                </footer>
              </article>
            ))}
          </div>
        ) : <Empty text="Aucune livraison préparée." icon={<Truck />} />}
      </section>

      {show && user.role === 'AGENT' && (
        <CreateDelivery
          orders={candidates}
          couriers={couriers.data || []}
          onClose={() => setShow(false)}
          onDone={() => { setShow(false); refresh(); }}
        />
      )}
      {code && (
        <div className="modal-backdrop" onClick={() => setCode(null)}>
          <div className="modal-card code-card" onClick={e => e.stopPropagation()}>
            <KeyRound /><span>CODE DE CONFIRMATION CLIENT</span><h1>{code.confirmation_code}</h1>
            <p>{code.order_number}. Le client communique ce code au livreur uniquement après réception du colis.</p>
            <button className="btn btn-primary full" onClick={() => setCode(null)}>Fermer</button>
          </div>
        </div>
      )}
    </>
  );
}

function AssignControl({ delivery, couriers, onDone }: { delivery: Delivery; couriers: Courier[]; onDone: () => void }) {
  const [courierId, setCourierId] = useState<number>(couriers[0]?.id || 0);
  const [error, setError] = useState('');
  const assign = useMutation({
    mutationFn: () => api.post(`/delivery/deliveries/${delivery.id}/assign/`, { courier_id: courierId }),
    onSuccess: onDone,
    onError: e => setError(apiError(e)),
  });
  return (
    <div className="assign-control">
      <select value={courierId} onChange={e => setCourierId(Number(e.target.value))}>
        <option value={0}>Choisir un livreur</option>
        {couriers.map(c => <option value={c.id} key={c.id}>{c.first_name || c.username} {c.last_name}</option>)}
      </select>
      <button className="btn btn-primary" disabled={!courierId || assign.isPending} onClick={() => assign.mutate()}><Truck />{delivery.status === 'FAILED' ? 'Réaffecter' : 'Affecter'}</button>
      {error && <small className="field-error">{error}</small>}
    </div>
  );
}

function CreateDelivery({ orders, couriers, onClose, onDone }: { orders: Order[]; couriers: Courier[]; onClose: () => void; onDone: () => void }) {
  const [form, setForm] = useState({
    order_id: orders[0]?.id || 0,
    payment_mode: 'PREPAID',
    recipient_name: '',
    recipient_phone: '',
    address: '',
    city: 'Antananarivo',
    landmark: '',
    instructions: '',
    assigned_to: couriers[0]?.id || null,
  });
  const [error, setError] = useState('');
  const selected = orders.find(o => o.id === Number(form.order_id));
  const create = useMutation({
    mutationFn: () => api.post('/delivery/deliveries/', form),
    onSuccess: onDone,
    onError: e => setError(apiError(e, 'Création impossible.')),
  });

  return (
    <div className="modal-backdrop">
      <div className="modal-card wide">
        <div className="modal-head"><div><span>NOUVELLE MISSION</span><h2>Préparer la livraison</h2></div><button className="icon-ghost" onClick={onClose}>×</button></div>
        {error && <div className="error-box">{error}</div>}
        <div className="form-grid">
          <label>Commande<select value={form.order_id} onChange={e => setForm({ ...form, order_id: Number(e.target.value) })}><option value={0}>Sélectionner</option>{orders.map(o => <option key={o.id} value={o.id}>{o.number} · {money(o.balance || o.total)}</option>)}</select></label>
          <label>Paiement<select value={form.payment_mode} onChange={e => setForm({ ...form, payment_mode: e.target.value })}><option value="PREPAID">Déjà payée</option><option value="CASH_ON_DELIVERY">Paiement à la livraison</option></select></label>
          <label>Nom du destinataire<input value={form.recipient_name} onChange={e => setForm({ ...form, recipient_name: e.target.value })} /></label>
          <label>Téléphone<input value={form.recipient_phone} onChange={e => setForm({ ...form, recipient_phone: e.target.value })} /></label>
          <label className="span-2">Adresse complète<input required value={form.address} onChange={e => setForm({ ...form, address: e.target.value })} placeholder="Quartier, rue, bâtiment…" /></label>
          <label>Ville<input value={form.city} onChange={e => setForm({ ...form, city: e.target.value })} /></label>
          <label>Repère<input value={form.landmark} onChange={e => setForm({ ...form, landmark: e.target.value })} /></label>
          <label className="span-2">Instructions<textarea value={form.instructions} onChange={e => setForm({ ...form, instructions: e.target.value })} /></label>
          <label className="span-2">Livreur<select value={form.assigned_to || ''} onChange={e => setForm({ ...form, assigned_to: e.target.value ? Number(e.target.value) : null })}><option value="">Affecter plus tard</option>{couriers.map(c => <option value={c.id} key={c.id}>{c.first_name || c.username} {c.last_name}</option>)}</select></label>
        </div>
        {selected && form.payment_mode === 'CASH_ON_DELIVERY' && <div className="warning-box"><PackageCheck />Le livreur devra collecter {money(selected.balance)}. La caisse ne validera le paiement qu’après remise réelle des espèces.</div>}
        <div className="modal-actions"><button className="btn btn-ghost" onClick={onClose}>Annuler</button><button className="btn btn-primary" disabled={create.isPending || !form.order_id || !form.address} onClick={() => create.mutate()}><Truck />{create.isPending ? 'Création…' : 'Créer la mission'}</button></div>
      </div>
    </div>
  );
}
