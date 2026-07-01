import {useEffect, useState} from 'react';
import {useMutation, useQuery, useQueryClient} from '@tanstack/react-query';
import {
  Bot, CheckCircle2, CircleAlert, Copy, CreditCard, Eye, EyeOff, Facebook,
  Link2, LoaderCircle, MessageCircle, Plug, Power, RefreshCw, Save, Webhook,
} from 'lucide-react';
import api, {apiError} from '../api';
import type {IntegrationStatus, IntegrationSummary} from '../types';
import {Loading, PageHeader} from '../components/UI';

type Channel = 'WHATSAPP'|'MESSENGER';
type Draft = {externalId: string; token: string; active: boolean; testMode: boolean};

const blankDraft: Draft = {externalId: '', token: '', active: true, testMode: false};

function ChannelCard({row}: {row: IntegrationStatus}) {
  const qc = useQueryClient();
  const [draft, setDraft] = useState<Draft>({...blankDraft, externalId: row.external_id || '', active: row.active, testMode: row.test_mode});
  const [showToken, setShowToken] = useState(false);
  const [notice, setNotice] = useState<{kind: 'ok'|'error'; text: string}|null>(null);
  const [copied, setCopied] = useState(false);
  const Icon = row.channel === 'WHATSAPP' ? MessageCircle : Facebook;
  const credentialKey = row.channel === 'WHATSAPP' ? 'access_token' : 'page_access_token';

  useEffect(() => {
    setDraft(current => ({...current, externalId: row.external_id || current.externalId, active: row.active, testMode: row.test_mode}));
  }, [row.external_id, row.active, row.test_mode]);

  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({queryKey: ['integration-status']}),
      qc.invalidateQueries({queryKey: ['integrations']}),
    ]);
  };

  const save = useMutation({
    mutationFn: async () => {
      const externalId = draft.externalId.trim();
      if (!externalId) throw new Error(row.channel === 'WHATSAPP' ? 'Le Phone Number ID est obligatoire.' : 'Le Page ID est obligatoire.');
      if (!row.token_present && !draft.token.trim()) throw new Error('Le jeton d’accès est obligatoire pour la première connexion.');
      if (row.id) {
        return api.post(`/communications/integrations/${row.id}/connect/`, {
          external_id: externalId,
          [credentialKey]: draft.token.trim() || undefined,
          is_active: draft.active,
          test_mode: draft.testMode,
        });
      }
      return api.post('/communications/integrations/', {
        channel: row.channel,
        name: row.channel === 'WHATSAPP' ? 'WhatsApp Cloud API' : 'Messenger Platform',
        external_id: externalId,
        credentials: draft.token.trim() ? {[credentialKey]: draft.token.trim()} : {},
        is_active: draft.active,
        test_mode: draft.testMode,
      });
    },
    onSuccess: async () => {
      setDraft(current => ({...current, token: ''}));
      setNotice({kind: 'ok', text: 'Configuration enregistrée. Le jeton reste masqué.'});
      await refresh();
    },
    onError: error => setNotice({kind: 'error', text: apiError(error, error instanceof Error ? error.message : 'Enregistrement impossible.')}),
  });

  const diagnose = useMutation({
    mutationFn: () => {
      if (!row.id) throw new Error('Enregistrez d’abord cette intégration.');
      return api.post(`/communications/integrations/${row.id}/diagnose/`);
    },
    onSuccess: async () => {
      setNotice({kind: 'ok', text: 'Connexion validée par le fournisseur Meta.'});
      await refresh();
    },
    onError: error => setNotice({kind: 'error', text: apiError(error, error instanceof Error ? error.message : 'Test impossible.')}),
  });

  const disconnect = useMutation({
    mutationFn: () => {
      if (!row.id) throw new Error('Aucune intégration enregistrée.');
      return api.post(`/communications/integrations/${row.id}/disconnect/`);
    },
    onSuccess: async () => {
      setNotice({kind: 'ok', text: `${row.label} a été désactivé. Les identifiants ont été conservés.`});
      await refresh();
    },
    onError: error => setNotice({kind: 'error', text: apiError(error, 'Désactivation impossible.')}),
  });

  const subscribe = useMutation({
    mutationFn: () => {
      if (!row.id) throw new Error('Enregistrez d’abord Messenger.');
      return api.post(`/communications/integrations/${row.id}/subscribe-page/`);
    },
    onSuccess: () => setNotice({kind: 'ok', text: 'La Page Messenger est abonnée aux événements de l’application.'}),
    onError: error => setNotice({kind: 'error', text: apiError(error, 'Abonnement Messenger impossible.')}),
  });

  const busy = save.isPending || diagnose.isPending || disconnect.isPending || subscribe.isPending;
  const copyWebhook = async () => {
    try {
      await navigator.clipboard.writeText(row.webhook_url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setNotice({kind: 'error', text: 'Copie impossible. Sélectionnez l’adresse manuellement.'});
    }
  };

  return <article className="integration-card integration-config-card">
    <header>
      <div className={`integration-icon ${row.channel.toLowerCase()}`}><Icon/></div>
      <div><span>META BUSINESS</span><h2>{row.label}</h2></div>
      <div className={`integration-state ${row.can_send ? 'ok' : 'missing'}`}>
        {row.can_send ? <CheckCircle2/> : <CircleAlert/>}{row.can_send ? 'Prêt à envoyer' : 'À configurer'}
      </div>
    </header>

    <div className="integration-checks">
      <p><i className={row.external_id_present ? 'ok' : ''}/><span>Identifiant du canal</span><b>{row.external_id_present ? 'Présent' : 'Manquant'}</b></p>
      <p><i className={row.token_present ? 'ok' : ''}/><span>Jeton d’accès</span><b>{row.token_present ? 'Présent et masqué' : 'Manquant'}</b></p>
      <p><i className={row.active ? 'ok' : ''}/><span>Envoi automatique</span><b>{row.active ? 'Actif' : 'Inactif'}</b></p>
    </div>

    <div className="integration-form">
      <label>
        <span>{row.channel === 'WHATSAPP' ? 'Phone Number ID' : 'Facebook Page ID'}</span>
        <input
          type="text"
          value={draft.externalId}
          onChange={event => setDraft({...draft, externalId: event.target.value})}
          placeholder={row.channel === 'WHATSAPP' ? 'Ex. 123456789012345' : 'Ex. 112233445566778'}
          autoComplete="off"
        />
      </label>
      <label>
        <span>{row.channel === 'WHATSAPP' ? 'Access Token' : 'Page Access Token'}</span>
        <div className="secret-input">
          <input
            type={showToken ? 'text' : 'password'}
            value={draft.token}
            onChange={event => setDraft({...draft, token: event.target.value})}
            placeholder={row.token_present ? 'Laisser vide pour conserver le jeton actuel' : 'Collez le jeton Meta'}
            autoComplete="new-password"
          />
          <button type="button" onClick={() => setShowToken(value => !value)} aria-label={showToken ? 'Masquer le jeton' : 'Afficher le jeton'}>
            {showToken ? <EyeOff/> : <Eye/>}
          </button>
        </div>
      </label>
      <div className="integration-options">
        <label className="check-row"><input type="checkbox" checked={draft.active} onChange={event => setDraft({...draft, active: event.target.checked})}/><span>Activer les messages réels</span></label>
        <label className="check-row"><input type="checkbox" checked={draft.testMode} onChange={event => setDraft({...draft, testMode: event.target.checked})}/><span>Mode simulation</span></label>
      </div>
    </div>

    <div className="webhook-box">
      <Webhook/><div><span>URL DU WEBHOOK</span><code title={row.webhook_url}>{row.webhook_url}</code></div>
      <button type="button" onClick={copyWebhook} title="Copier l’URL"><Copy/></button>
    </div>
    {copied && <div className="integration-inline-note ok"><CheckCircle2/>URL copiée</div>}
    {!row.verify_token_present && <div className="integration-inline-note warn"><CircleAlert/>META_VERIFY_TOKEN manque dans le fichier .env.</div>}
    {!row.app_secret_present && <div className="integration-inline-note warn"><CircleAlert/>META_APP_SECRET manque dans le fichier .env.</div>}
    {row.last_error && <div className="integration-inline-note error"><CircleAlert/>{row.last_error}</div>}
    {notice && <div className={`integration-inline-note ${notice.kind}`}>
      {notice.kind === 'ok' ? <CheckCircle2/> : <CircleAlert/>}{notice.text}
    </div>}

    <div className="integration-actions">
      <button className="btn btn-primary" type="button" onClick={() => save.mutate()} disabled={busy}>
        {save.isPending ? <LoaderCircle className="spin"/> : <Save/>}Enregistrer
      </button>
      <button className="btn btn-secondary" type="button" onClick={() => diagnose.mutate()} disabled={busy || !row.configured || !row.id}>
        {diagnose.isPending ? <LoaderCircle className="spin"/> : <RefreshCw/>}Tester
      </button>
      {row.channel === 'MESSENGER' && <button className="btn btn-secondary" type="button" onClick={() => subscribe.mutate()} disabled={busy || !row.can_send || !row.id}>
        {subscribe.isPending ? <LoaderCircle className="spin"/> : <Link2/>}Abonner la Page
      </button>}
      {row.active && <button className="btn btn-ghost danger" type="button" onClick={() => disconnect.mutate()} disabled={busy || !row.id}>
        <Power/>Désactiver
      </button>}
    </div>
  </article>;
}

export default function Integrations() {
  const query = useQuery({
    queryKey: ['integration-status'],
    queryFn: () => api.get<IntegrationSummary>('/communications/integrations/status/').then(response => response.data),
    refetchInterval: 30000,
  });

  if (query.isLoading) return <Loading/>;
  if (query.isError) return <div className="error-box">{apiError(query.error)}</div>;
  const data = query.data!;

  return <>
    <PageHeader
      eyebrow="CONNEXIONS RÉELLES"
      title="API et automatisations"
      subtitle="Renseignez les accès Meta, vérifiez les webhooks et activez l’envoi réel sans exposer les jetons à l’écran."
    />
    <div className="integration-grid">
      {data.channels.map(row => <ChannelCard key={row.channel} row={row}/>)}
      <article className="integration-card compact-card">
        <header><div className="integration-icon ai"><Bot/></div><div><span>ASSISTANT COMMERCIAL</span><h2>IA bilingue</h2></div><div className={`integration-state ${data.ai.configured ? 'ok' : 'missing'}`}>{data.ai.configured ? <CheckCircle2/> : <CircleAlert/>}{data.ai.configured ? 'Prête' : 'À compléter'}</div></header>
        <p className="integration-description">Réponses automatiques en malagasy ou en français selon la langue du client. Fournisseur actuel : <b>{data.ai.provider}</b>.</p>
        <div className="mini-feature"><Plug/><span>Automatisation</span><b>{data.ai.automatic ? 'Active' : 'Inactive'}</b></div>
      </article>
      <article className="integration-card compact-card">
        <header><div className="integration-icon payment"><CreditCard/></div><div><span>ACHAT RÉEL</span><h2>Paiement</h2></div><div className={`integration-state ${data.payment.configured ? 'ok' : 'missing'}`}>{data.payment.configured ? <CheckCircle2/> : <CircleAlert/>}{data.payment.configured ? 'Configuré' : 'Clé requise'}</div></header>
        <p className="integration-description">Fournisseur : <b>{data.payment.provider}</b>. Mode test : <b>{data.payment.test_mode ? 'oui' : 'non'}</b>. Mode de déclenchement : <b>{data.payment.push_mode}</b>.</p>
      </article>
    </div>
  </>;
}
