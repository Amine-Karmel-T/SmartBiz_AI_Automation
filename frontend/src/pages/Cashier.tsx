import {useMutation, useQuery, useQueryClient} from '@tanstack/react-query';
import {useEffect, useMemo, useState} from 'react';
import {
  Banknote,
  Check,
  Clock3,
  Copy,
  CreditCard,
  ExternalLink,
  FileDown,
  LoaderCircle,
  Printer,
  ReceiptText,
  Send,
  ShieldCheck,
  Smartphone,
  X,
} from 'lucide-react';
import {useSearchParams} from 'react-router-dom';

import api, {apiError} from '../api';
import {downloadApiPdf, printApiPdf} from '../export';
import type {IntegrationSummary, Order, Paginated, PaymentPush} from '../types';
import {Empty, Loading, PageHeader, Status, dateTime, money} from '../components/UI';

export default function Cashier() {
  const queryClient = useQueryClient();
  const [params] = useSearchParams();
  const [selected, setSelected] = useState<Order | null>(null);

  const queue = useQuery({
    queryKey: ['cashier-queue'],
    queryFn: () => api.get<Order[]>('/commerce/orders/cashier-queue/').then(response => response.data),
    refetchInterval: 8000,
  });
  const integrations = useQuery({
    queryKey: ['integration-summary'],
    queryFn: () => api.get<IntegrationSummary>('/communications/integrations/status/').then(response => response.data),
    staleTime: 30_000,
  });

  useEffect(() => {
    if (!queue.data) return;
    const requested = Number(params.get('order') || 0);
    if (requested) {
      const found = queue.data.find(order => order.id === requested);
      if (found) setSelected(found);
    } else if (selected) {
      const updated = queue.data.find(order => order.id === selected.id);
      if (updated) setSelected(updated);
    }
  }, [queue.data, params, selected?.id]);

  const done = () => {
    setSelected(null);
    queryClient.invalidateQueries({queryKey: ['cashier-queue']});
    queryClient.invalidateQueries({queryKey: ['dashboard']});
    queryClient.invalidateQueries({queryKey: ['notification-summary']});
    queryClient.invalidateQueries({queryKey: ['payments']});
  };

  const paymentDemo =
    integrations.data?.payment.provider === 'demo' &&
    integrations.data?.payment.push_mode === 'demo';

  return (
    <>
      <PageHeader
        eyebrow="CAISSE CONNECTÉE"
        title="Commandes à encaisser"
        subtitle="Paiement espèces immédiat, virement ou paiement Mobile Money sécurisé."
      />
      <div className="cashier-layout">
        <section className="queue-pane">
          <div className="queue-header">
            <div><Clock3/><span>{queue.data?.length || 0} commande(s)</span></div>
            <i><span/>Synchronisation active</i>
          </div>
          {queue.isError && <div className="error-box">{apiError(queue.error, 'La file de caisse est inaccessible.')}</div>}
          {queue.isLoading ? <Loading/> : queue.data?.length ? queue.data.map(order => (
            <button
              className={`queue-card ${selected?.id === order.id ? 'active' : ''}`}
              key={order.id}
              onClick={() => setSelected(order)}
            >
              <div className="queue-card-top">
                <div><span>{order.number}</span><b>{order.customer_name || 'Client sans identité'}</b></div>
                <Status value={order.status}/>
              </div>
              <div className="queue-meta">
                <span>{order.items.length} article(s)</span>
                <span>Agent {order.agent_name}</span>
                <span>{dateTime(order.created_at)}</span>
              </div>
              <strong>{money(order.balance || order.total)}</strong>
            </button>
          )) : <Empty text="Toutes les commandes ont été encaissées." icon={<Check/>}/>} 
        </section>
        <section className="checkout-pane">
          {selected ? (
            <Checkout key={selected.id} order={selected} onDone={done} paymentDemo={paymentDemo}/>
          ) : (
            <div className="checkout-empty"><ReceiptText/><h3>Sélectionnez une commande</h3><p>Le paiement et le reçu apparaîtront ici.</p></div>
          )}
        </section>
      </div>
    </>
  );
}

const providers = [
  {id: 'MVOLA', label: 'MVola', logo: '/operators/mvola.svg'},
  {id: 'ORANGE_MONEY', label: 'Orange Money', logo: '/operators/orange-money.svg'},
  {id: 'AIRTEL_MONEY', label: 'Airtel Money', logo: '/operators/airtel-money.svg'},
] as const;

type Provider = typeof providers[number]['id'];

type InitiateResponse = {
  push: PaymentPush;
  order: Order;
  demo_mode: boolean;
  payment_link: string;
};

function Checkout({order, onDone, paymentDemo}: {order: Order; onDone: () => void; paymentDemo: boolean}) {
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<'CASH' | 'BANK' | 'MOBILE'>('CASH');
  const [provider, setProvider] = useState<Provider>('MVOLA');
  const [phone, setPhone] = useState(order.customer_phone || '');
  const [amount, setAmount] = useState(Number(order.balance));
  const [reference, setReference] = useState('');
  const [result, setResult] = useState<Order | null>(null);
  const [push, setPush] = useState<PaymentPush | null>(null);
  const [receiptError, setReceiptError] = useState('');
  const [invoiceError, setInvoiceError] = useState('');
  const [paymentNotice, setPaymentNotice] = useState('');

  const pushes = useQuery({
    queryKey: ['pushes', order.id],
    queryFn: () => api
      .get<Paginated<PaymentPush>>('/commerce/payment-push-requests/?page_size=100')
      .then(response => response.data.results),
    enabled: order.status === 'PUSH_PENDING' || Boolean(push),
    refetchInterval: push?.status === 'PENDING' || order.status === 'PUSH_PENDING' ? 4000 : false,
  });

  const existing = useMemo(
    () => pushes.data?.find(item => item.order_number === order.number && item.status === 'PENDING'),
    [pushes.data, order.number],
  );

  useEffect(() => {
    if (existing && !push) setPush(existing);
  }, [existing, push]);

  useEffect(() => {
    if (!push || !pushes.data) return;
    const current = pushes.data.find(item => item.id === push.id);
    if (!current) return;
    if (current.status !== push.status || current.payment_link !== push.payment_link) setPush(current);

    if (current.status === 'APPROVED' && !result) {
      let active = true;
      api.get<Order>(`/commerce/orders/${order.id}/`).then(response => {
        if (!active) return;
        setResult(response.data);
        refresh();
      }).catch(() => {
        if (active) setPaymentNotice('Paiement confirmé. Actualisez la file pour afficher le reçu.');
      });
      return () => { active = false; };
    }
    if (['DECLINED', 'FAILED', 'EXPIRED'].includes(current.status)) {
      setPaymentNotice('La demande de paiement n’est plus active. Vous pouvez en créer une nouvelle.');
      setPush(null);
    }
  }, [pushes.data, push, result, order.id]);

  const refresh = () => {
    queryClient.invalidateQueries({queryKey: ['cashier-queue']});
    queryClient.invalidateQueries({queryKey: ['dashboard']});
    queryClient.invalidateQueries({queryKey: ['payments']});
    queryClient.invalidateQueries({queryKey: ['notification-summary']});
    queryClient.invalidateQueries({queryKey: ['pushes', order.id]});
  };

  const direct = useMutation({
    mutationFn: () => api
      .post<Order>(`/commerce/orders/${order.id}/checkout/`, {amount, method: mode, reference})
      .then(response => response.data),
    onSuccess: paidOrder => { setResult(paidOrder); refresh(); },
  });

  const initiate = useMutation({
    mutationFn: () => api
      .post<InitiateResponse>(`/commerce/orders/${order.id}/initiate-push/`, {amount, provider, phone})
      .then(response => response.data),
    onSuccess: response => {
      setPush({...response.push, payment_link: response.push.payment_link || response.payment_link || ''});
      setPaymentNotice(response.demo_mode ? 'Mode de démonstration actif.' : 'Lien créé. La confirmation arrivera automatiquement par webhook.');
      refresh();
    },
  });

  const confirm = useMutation({
    mutationFn: () => api
      .post(`/commerce/orders/${order.id}/confirm-push/`, {request_id: push?.id})
      .then(response => response.data),
    onSuccess: response => { setResult(response.order); setPush(response.push); refresh(); },
  });

  const decline = useMutation({
    mutationFn: () => api.post(`/commerce/orders/${order.id}/decline-push/`, {request_id: push?.id}),
    onSuccess: () => { setPush(null); setPaymentNotice('Demande annulée.'); refresh(); },
  });

  const receipt = async () => {
    if (!result) return;
    setReceiptError('');
    try {
      const response = await api.get(`/commerce/orders/${result.id}/receipt/`, {responseType: 'blob'});
      const url = URL.createObjectURL(response.data);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `${result.receipt_number}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      setReceiptError(apiError(error, 'Le reçu n’a pas pu être téléchargé.'));
    }
  };

  const invoice = async (print = false) => {
    if (!result) return;
    setInvoiceError('');
    const filename = `Facture-${result.invoice_number || result.number}.pdf`;
    try {
      if (print) {
        await printApiPdf(`/commerce/orders/${result.id}/invoice/?disposition=inline`, filename);
      } else {
        await downloadApiPdf(`/commerce/orders/${result.id}/invoice/`, filename);
      }
    } catch (error) {
      setInvoiceError(apiError(error, print ? 'La facture n’a pas pu être ouverte pour impression.' : 'La facture n’a pas pu être téléchargée.'));
    }
  };

  const copyPaymentLink = async () => {
    if (!push?.payment_link) return;
    try {
      await navigator.clipboard.writeText(push.payment_link);
      setPaymentNotice('Lien de paiement copié.');
    } catch {
      setPaymentNotice('Ouvrez le lien puis copiez-le depuis le navigateur.');
    }
  };

  if (result) {
    const fullyPaid = result.status === 'PAID';
    return (
      <div className="payment-success">
        <div className="success-icon"><Check/></div>
        <span>{fullyPaid ? 'PAIEMENT VALIDÉ' : 'PAIEMENT PARTIEL ENREGISTRÉ'}</span>
        <h2>{money(result.amount_paid)}</h2>
        <p>{fullyPaid
          ? `Le stock a été mis à jour et le reçu ${result.receipt_number} est prêt.`
          : `Il reste ${money(result.balance)} à encaisser. Le stock ne sera diminué qu’après le paiement complet.`}</p>
        {receiptError && <div className="error-box">{receiptError}</div>}
        {invoiceError && <div className="error-box">{invoiceError}</div>}
        {fullyPaid && <div className="invoice-actions">
          <button className="btn btn-primary full" onClick={() => invoice(false)}><FileDown/>Télécharger la facture</button>
          <button className="btn btn-secondary full" onClick={() => invoice(true)}><Printer/>Imprimer la facture</button>
          <button className="btn btn-ghost full" onClick={receipt}><ReceiptText/>Télécharger le reçu</button>
        </div>}
        <button className="btn btn-secondary full" onClick={onDone}>{fullyPaid ? 'Commande suivante' : 'Revenir à la file'}</button>
      </div>
    );
  }

  if (push && push.status === 'PENDING') {
    const operator = providers.find(item => item.id === push.provider);
    return (
      <div className="push-waiting">
        <div className="push-radar"><Smartphone/><i/><i/><i/></div>
        <span>PAIEMENT EN ATTENTE</span>
        <h2>{money(push.amount)}</h2>
        {operator?.logo && <img src={operator.logo} alt={operator.label}/>} 
        <p>Le client paie depuis son téléphone <b>{push.phone}</b>. SmartBiz attend la confirmation sécurisée du prestataire.</p>
        <div className="security-note"><ShieldCheck/><span>SmartBiz ne demande, ne lit et ne stocke jamais le code secret du client.</span></div>
        {paymentNotice && <div className="info-box">{paymentNotice}</div>}
        {(confirm.isError || decline.isError) && (
          <div className="error-box">{apiError(confirm.error || decline.error, 'La demande de paiement n’a pas pu être mise à jour.')}</div>
        )}
        {push.payment_link && !paymentDemo && (
          <div className="payment-link-actions">
            <a className="btn btn-primary" href={push.payment_link} target="_blank" rel="noreferrer"><ExternalLink/>Ouvrir le paiement</a>
            <button className="btn btn-secondary" onClick={copyPaymentLink}><Copy/>Copier le lien</button>
          </div>
        )}
        {paymentDemo ? (
          <div className="demo-confirm">
            <small>MODE DÉMONSTRATION</small>
            <button className="btn btn-primary" disabled={confirm.isPending} onClick={() => confirm.mutate()}>
              {confirm.isPending ? <LoaderCircle className="spin"/> : <Check/>}Simuler l’approbation du client
            </button>
            <button className="btn btn-ghost" disabled={decline.isPending} onClick={() => decline.mutate()}>Simuler un refus</button>
          </div>
        ) : (
          <button className="btn btn-ghost full" disabled={decline.isPending} onClick={() => decline.mutate()}>Annuler cette demande</button>
        )}
        <button className="btn btn-secondary full" onClick={onDone}>Revenir à la file</button>
      </div>
    );
  }

  return (
    <div className="checkout-card">
      <div className="checkout-title">
        <div><span>ENCAISSEMENT</span><h2>{order.number}</h2><p>{order.customer_name || 'Client sans identité'} · Agent {order.agent_name}</p></div>
        <button className="icon-ghost" onClick={onDone} aria-label="Fermer"><X/></button>
      </div>
      <div className="checkout-items">
        {order.items.map(item => (
          <div key={item.id}>
            <img src={item.product_image} alt=""/>
            <div className="grow"><b>{item.product_name}</b><span>{item.quantity} × {money(item.unit_price)}</span></div>
            <strong>{money(item.line_total || Number(item.quantity) * Number(item.unit_price))}</strong>
          </div>
        ))}
      </div>
      <div className="checkout-total">
        <div><span>Total commande</span><b>{money(order.total)}</b></div>
        <div><span>Déjà payé</span><b>{money(order.amount_paid)}</b></div>
        <div className="amount-due"><span>Reste à payer</span><strong>{money(order.balance)}</strong></div>
      </div>
      <div className="payment-mode-tabs">
        <button className={mode === 'CASH' ? 'active' : ''} onClick={() => setMode('CASH')}><Banknote/>Espèces</button>
        <button className={mode === 'MOBILE' ? 'active' : ''} onClick={() => setMode('MOBILE')}><Smartphone/>Mobile Money</button>
        <button className={mode === 'BANK' ? 'active' : ''} onClick={() => setMode('BANK')}><CreditCard/>Virement</button>
      </div>
      {paymentNotice && <div className="info-box">{paymentNotice}</div>}
      {mode === 'MOBILE' ? (
        <div className="push-form">
          <span>Choisir l’opérateur</span>
          <div className="operator-options">
            {providers.map(item => (
              <button key={item.id} className={provider === item.id ? 'active' : ''} onClick={() => setProvider(item.id)}>
                <img src={item.logo} alt={item.label}/><Check/>
              </button>
            ))}
          </div>
          <label className="field"><span>Numéro du client</span><input value={phone} onChange={event => setPhone(event.target.value)} placeholder="034 / 032 / 033…"/></label>
          <label className="field"><span>Montant de la demande</span><div className="money-input big"><input type="number" min="300" max={Number(order.balance)} value={amount} onChange={event => setAmount(Number(event.target.value))}/><i>Ar</i></div></label>
          {initiate.isError && <div className="error-box">{apiError(initiate.error, 'La demande Mobile Money n’a pas pu être créée.')}</div>}
          <button className="btn btn-primary btn-lg full" disabled={initiate.isPending || !phone || amount < 300 || amount > Number(order.balance)} onClick={() => initiate.mutate()}>
            <Send/>{initiate.isPending ? 'Création…' : 'Créer le paiement sécurisé'}
          </button>
          <small className="push-disclaimer">La validation réelle arrive automatiquement par webhook du prestataire.</small>
        </div>
      ) : (
        <>
          <label className="field"><span>Montant reçu</span><div className="money-input big"><input type="number" min="1" max={Number(order.balance)} value={amount} onChange={event => setAmount(Number(event.target.value))}/><i>Ar</i></div></label>
          {mode === 'BANK' && <label className="field"><span>Référence du virement</span><input value={reference} onChange={event => setReference(event.target.value)} placeholder="Ex. VIR-2026-001"/></label>}
          {direct.isError && <div className="error-box">{apiError(direct.error, 'Le paiement n’a pas pu être enregistré. Vérifiez le montant.')}</div>}
          <button className="btn btn-primary btn-lg full" disabled={direct.isPending || amount <= 0 || amount > Number(order.balance)} onClick={() => direct.mutate()}>
            {direct.isPending ? <LoaderCircle className="spin"/> : <Check/>}Valider le paiement
          </button>
        </>
      )}
    </div>
  );
}
