import {useEffect, useMemo, useState} from 'react';
import {useMutation, useQuery, useQueryClient} from '@tanstack/react-query';
import {AlertTriangle, Banknote, CheckCircle2, MapPin, Navigation, PackageCheck, Phone, ShieldCheck, Truck} from 'lucide-react';
import {useSearchParams} from 'react-router-dom';
import api, {apiError} from '../api';
import type {Delivery, Paginated} from '../types';
import {Empty, Loading, PageHeader, Status, dateTime, money} from '../components/UI';

type ActionName = 'picked-up'|'start'|'confirm'|'fail'|'declare-remittance';

export default function Courier() {
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const query = useQuery({
    queryKey: ['courier-deliveries'],
    queryFn: () => api.get<Paginated<Delivery>>('/delivery/deliveries/?page_size=100').then(response => response.data.results),
    refetchInterval: 6000,
  });
  useEffect(() => {
    if (!query.data?.length) return;
    const requested = Number(params.get('delivery') || 0);
    const next = query.data.find(item => item.id === (requested || selectedId))
      || query.data.find(item => !['DELIVERED','CANCELLED','FAILED'].includes(item.status))
      || query.data[0];
    setSelectedId(next.id);
  }, [query.data, params, selectedId]);
  const selected = query.data?.find(item => item.id === selectedId) || null;
  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({queryKey: ['courier-deliveries']}),
      qc.invalidateQueries({queryKey: ['dashboard']}),
      qc.invalidateQueries({queryKey: ['notification-summary']}),
    ]);
  };

  return <>
    <PageHeader eyebrow="APPLICATION LIVREUR" title="Missions du jour" subtitle="Adresse, contact, itinéraire, encaissement et confirmation client dans un parcours mobile fiable."/>
    <div className="courier-layout">
      <section className="courier-list">
        {query.isLoading ? <Loading/> : query.data?.length ? query.data.map(delivery => <button className={`courier-job ${selectedId === delivery.id ? 'active' : ''}`} onClick={() => setSelectedId(delivery.id)} key={delivery.id}>
          <div><b>{delivery.order_data.number}</b><span>{delivery.recipient_name || 'Client'} · {delivery.city}</span></div>
          <Status value={delivery.status}/>
          <strong>{delivery.payment_mode === 'CASH_ON_DELIVERY' ? money(delivery.amount_to_collect) : 'Prépayée'}</strong>
        </button>) : <Empty text="Aucune mission affectée." icon={<Truck/>}/>} 
      </section>
      <section className="courier-detail">{selected ? <DeliveryDetail delivery={selected} onDone={refresh}/> : <Empty text="Sélectionnez une livraison." icon={<PackageCheck/>}/>}</section>
    </div>
  </>;
}

function DeliveryDetail({delivery, onDone}: {delivery: Delivery; onDone: () => Promise<void>}) {
  const [code, setCode] = useState('');
  const [amount, setAmount] = useState(Number(delivery.amount_to_collect));
  const [note, setNote] = useState('');
  const [failureReason, setFailureReason] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    setCode('');
    setAmount(Number(delivery.amount_to_collect));
    setNote('');
    setFailureReason('');
    setError('');
  }, [delivery.id, delivery.amount_to_collect]);

  const location = () => new Promise<{latitude?: string; longitude?: string}>(resolve => {
    if (!navigator.geolocation) return resolve({});
    navigator.geolocation.getCurrentPosition(
      position => resolve({
        latitude: position.coords.latitude.toFixed(7),
        longitude: position.coords.longitude.toFixed(7),
      }),
      () => resolve({}),
      {enableHighAccuracy: true, timeout: 5000, maximumAge: 30000},
    );
  });

  const action = useMutation({
    mutationFn: async ({name, payload}: {name: ActionName; payload?: Record<string, unknown>}) => {
      setError('');
      const coordinates = ['start','confirm','fail'].includes(name) ? await location() : {};
      return api.post(`/delivery/deliveries/${delivery.id}/${name}/`, {...coordinates, ...(payload || {})});
    },
    onSuccess: async () => { await onDone(); },
    onError: cause => setError(apiError(cause, 'Cette action n’a pas été enregistrée.')),
  });

  const busy = action.isPending;
  const items = useMemo(() => delivery.order_data.items || [], [delivery.order_data.items]);

  return <div className="delivery-mobile-card">
    <header><img src={delivery.courier_avatar}/><div className="grow"><span>{delivery.order_data.number}</span><h2>{delivery.recipient_name || 'Client sans identité'}</h2><small>{dateTime(delivery.created_at)}</small></div><Status value={delivery.status}/></header>
    {error && <div className="error-box">{error}</div>}
    <div className="contact-actions">
      {delivery.recipient_phone && <a className="contact-button" href={`tel:${delivery.recipient_phone}`}><Phone/><span>Appeler</span></a>}
      {delivery.navigation_url && <a className="contact-button" target="_blank" rel="noreferrer" href={delivery.navigation_url}><Navigation/><span>Itinéraire</span></a>}
    </div>
    <div className="address-block"><MapPin/><div><b>{delivery.address}</b><span>{delivery.city}{delivery.landmark ? ` · ${delivery.landmark}` : ''}</span><p>{delivery.instructions}</p></div></div>
    <div className="parcel-items">{items.map((item, index) => <div key={item.id || index}><img src={item.product_image}/><div className="grow"><b>{item.product_name}</b><span>{item.quantity} × {money(item.unit_price)}</span></div></div>)}</div>
    {delivery.payment_mode === 'CASH_ON_DELIVERY' && <div className="cod-box"><Banknote/><div><span>ARGENT À COLLECTER</span><strong>{money(delivery.amount_to_collect)}</strong><small>Confirmez uniquement après réception du montant exact.</small></div></div>}

    <div className="delivery-progress">
      {['ASSIGNED','PICKED_UP','OUT_FOR_DELIVERY','DELIVERED'].map((step, index) => <div key={step} className={['PICKED_UP','OUT_FOR_DELIVERY','DELIVERED'].indexOf(delivery.status) + 1 >= index ? 'done' : ''}><i/><span>{['Affectée','Récupérée','En route','Livrée'][index]}</span></div>)}
    </div>

    <div className="delivery-actions">
      {delivery.status === 'ASSIGNED' && <button className="btn btn-primary full" disabled={busy} onClick={() => action.mutate({name: 'picked-up'})}><PackageCheck/>J’ai récupéré le colis</button>}
      {delivery.status === 'PICKED_UP' && <button className="btn btn-primary full" disabled={busy} onClick={() => action.mutate({name: 'start'})}><Truck/>Commencer la livraison</button>}
      {delivery.status === 'OUT_FOR_DELIVERY' && <div className="confirm-delivery">
        <div className={`delivery-code-state ${delivery.confirmation_sent_at ? 'sent' : ''}`}><ShieldCheck/><div><b>{delivery.confirmation_sent_at ? 'Code envoyé au client' : 'Code remis par l’agent'}</b><span>Le client doit le communiquer après vérification du colis.</span></div></div>
        <label>Code communiqué par le client<input inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={event => {setError(''); setCode(event.target.value.replace(/\D/g, ''));}} placeholder="000000"/></label>
        {delivery.payment_mode === 'CASH_ON_DELIVERY' && <label>Montant réellement reçu<input type="number" min="0" value={amount} onChange={event => setAmount(Number(event.target.value))}/></label>}
        <label>Preuve / observation<textarea value={note} onChange={event => setNote(event.target.value)} placeholder="Nom de la personne, état du colis…"/></label>
        <button className="btn btn-primary full" disabled={code.length !== 6 || busy} onClick={() => action.mutate({name: 'confirm', payload: {confirmation_code: code, collected_amount: amount, proof_note: note}})}><CheckCircle2/>{busy ? 'Confirmation…' : 'Confirmer avec le client'}</button>
        {delivery.confirmation_attempts > 0 && <small className="attempt-warning">{delivery.confirmation_attempts} tentative(s) de code enregistrée(s).</small>}
        <div className="delivery-failure"><label>Livraison impossible<textarea value={failureReason} onChange={event => setFailureReason(event.target.value)} placeholder="Client absent, adresse introuvable, refus du colis…"/></label><button className="btn btn-danger full" disabled={!failureReason.trim() || busy} onClick={() => action.mutate({name: 'fail', payload: {reason: failureReason}})}><AlertTriangle/>Déclarer l’échec</button></div>
      </div>}
      {delivery.status === 'DELIVERED' && delivery.collection_status === 'COLLECTED' && <button className="btn btn-primary full" disabled={busy} onClick={() => action.mutate({name: 'declare-remittance', payload: {notes: note}})}><Banknote/>Déclarer la remise à la caisse</button>}
      {delivery.status === 'FAILED' && <div className="warning-box"><AlertTriangle/><div><b>Livraison non aboutie</b><span>{delivery.failure_reason}. L’agent peut réaffecter la mission.</span></div></div>}
      {delivery.status === 'DELIVERED' && <div className="success-panel"><CheckCircle2/><div><b>Livraison confirmée</b><span>{delivery.collection_status === 'CONFIRMED' ? 'La caisse a validé la remise.' : 'La transaction suit son circuit de contrôle.'}</span></div></div>}
    </div>
  </div>;
}
