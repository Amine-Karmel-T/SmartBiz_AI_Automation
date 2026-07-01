import {useEffect, useMemo, useRef, useState} from 'react';
import {useMutation, useQuery, useQueryClient} from '@tanstack/react-query';
import {
  ArrowLeft, Check, CheckCheck, CircleAlert, Copy, Languages, LoaderCircle,
  MessageCircle, RefreshCw, Search, Send, ShoppingCart, Sparkles, UserRound,
  Wifi, WifiOff,
} from 'lucide-react';
import {Link, useSearchParams} from 'react-router-dom';
import api, {apiError} from '../api';
import type {
  Conversation, ConversationSummary, IntegrationSummary, Message, Paginated,
} from '../types';
import {Loading, PageHeader} from '../components/UI';

function timeLabel(value: string | null | undefined) {
  if (!value) return '';
  return new Intl.DateTimeFormat('fr-FR', {hour: '2-digit', minute: '2-digit'}).format(new Date(value));
}

function dateLabel(value: string | null | undefined) {
  if (!value) return '';
  const date = new Date(value);
  const today = new Date();
  if (date.toDateString() === today.toDateString()) return 'Aujourd’hui';
  return new Intl.DateTimeFormat('fr-FR', {day: '2-digit', month: 'short'}).format(date);
}

function MessageState({message}: {message: Message}) {
  if (message.direction !== 'OUT') return null;
  if (message.status === 'FAILED') return <CircleAlert className="msg-state failed" aria-label="Échec"/>;
  if (message.status === 'READ') return <CheckCheck className="msg-state read" aria-label="Lu"/>;
  if (message.status === 'DELIVERED') return <CheckCheck className="msg-state" aria-label="Livré"/>;
  if (message.status === 'QUEUED' || message.status === 'SENDING') return <LoaderCircle className="msg-state spin" aria-label="Envoi en cours"/>;
  return <Check className="msg-state" aria-label={message.status || 'Envoyé'}/>;
}

type AiSuggestion = {language: string; intent: string; reply: string; provider: string};

export default function Inbox() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const initialId = Number(params.get('conversation')) || null;
  const [selectedId, setSelectedId] = useState<number | null>(initialId);
  const [search, setSearch] = useState('');
  const [text, setText] = useState('');
  const [composerError, setComposerError] = useState('');
  const [suggestion, setSuggestion] = useState<AiSuggestion | null>(null);
  const [mobileChatOpen, setMobileChatOpen] = useState(Boolean(initialId));
  const bottomRef = useRef<HTMLDivElement>(null);
  const textRef = useRef<HTMLTextAreaElement>(null);

  const conversations = useQuery({
    queryKey: ['conversations', 'WHATSAPP'],
    queryFn: () => api.get<Paginated<ConversationSummary>>('/communications/conversations/?page_size=100&ordering=-last_message_at&channel=WHATSAPP').then(r => r.data.results),
    refetchInterval: 3000,
  });

  const detail = useQuery({
    queryKey: ['conversation', selectedId],
    enabled: Boolean(selectedId),
    queryFn: () => api.get<Conversation>(`/communications/conversations/${selectedId}/`).then(r => r.data),
    refetchInterval: 2500,
  });

  const integrations = useQuery({
    queryKey: ['integration-status', 'WHATSAPP'],
    queryFn: () => api.get<IntegrationSummary>('/communications/integrations/status/').then(r => r.data),
    staleTime: 15000,
    refetchInterval: 30000,
  });

  const rows = useMemo(() => (conversations.data || []).filter(item => {
    const term = search.trim().toLowerCase();
    const matchesSearch = !term || `${item.customer_name} ${item.title} ${item.last_message_preview}`.toLowerCase().includes(term);
    return item.channel === 'WHATSAPP' && matchesSearch;
  }), [conversations.data, search]);

  const unreadConversationCount = rows.filter(item => item.unread_count > 0).length;

  useEffect(() => {
    if (!selectedId && rows[0]) setSelectedId(rows[0].id);
    if (selectedId && !rows.some(row => row.id === selectedId) && rows[0]) setSelectedId(rows[0].id);
  }, [rows, selectedId]);

  const currentSummary = (conversations.data || []).find(item => item.id === selectedId) || null;
  const current = detail.data || null;
  const channelState = integrations.data?.channels.find(item => item.channel === 'WHATSAPP');
  const configured = channelState?.configured ?? true;
  const demoSendEnabled = current?.can_send_demo ?? false;
  const canSend = (channelState?.can_send ?? configured) || demoSendEnabled;

  const markRead = useMutation({
    mutationFn: (id: number) => api.post(`/communications/conversations/${id}/mark-read/`),
    onMutate: async (id) => {
      await qc.cancelQueries({queryKey: ['conversations', 'WHATSAPP']});
      qc.setQueryData<ConversationSummary[]>(['conversations', 'WHATSAPP'], old => old?.map(c => c.id === id ? {...c, unread_count: 0} : c));
      qc.setQueryData<Conversation>(['conversation', id], old => old ? {
        ...old,
        unread_count: 0,
        messages: old.messages.map(m => m.direction === 'IN' ? {...m, is_read: true} : m),
      } : old);
    },
    onSettled: (_data, _error, id) => {
      qc.invalidateQueries({queryKey: ['conversations', 'WHATSAPP']});
      qc.invalidateQueries({queryKey: ['conversation', id]});
    },
  });

  useEffect(() => {
    if (currentSummary?.unread_count && currentSummary.id === selectedId) markRead.mutate(currentSummary.id);
    if (selectedId) {
      setParams(previous => {
        const next = new URLSearchParams(previous);
        next.set('conversation', String(selectedId));
        return next;
      }, {replace: true});
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId, currentSummary?.unread_count]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({block: 'end'});
  }, [selectedId, current?.messages.length]);

  useEffect(() => {
    const area = textRef.current;
    if (!area) return;
    area.style.height = 'auto';
    area.style.height = `${Math.min(140, Math.max(44, area.scrollHeight))}px`;
  }, [text]);

  useEffect(() => {
    setSuggestion(null);
  }, [selectedId, current?.messages.length]);

  const send = useMutation({
    mutationFn: (body: string) => api.post<Message>(`/communications/conversations/${selectedId}/send-message/`, {body}).then(r => r.data),
    onMutate: async (body) => {
      setComposerError('');
      await qc.cancelQueries({queryKey: ['conversation', selectedId]});
      const previous = qc.getQueryData<Conversation>(['conversation', selectedId]);
      const optimisticId = -Date.now();
      const optimistic: Message = {
        id: optimisticId,
        direction: 'OUT',
        body,
        sender_name: 'Vous',
        language: current?.language || 'fr',
        intent: '',
        content_type: 'TEXT',
        is_ai_generated: false,
        is_read: true,
        status: 'QUEUED',
        sent_at: null,
        delivered_at: null,
        read_at: null,
        failed_at: null,
        error_message: '',
        created_at: new Date().toISOString(),
      };
      qc.setQueryData<Conversation>(['conversation', selectedId], old => old ? {...old, messages: [...old.messages, optimistic]} : old);
      setText('');
      setSuggestion(null);
      return {previous, optimisticId, body};
    },
    onSuccess: (message, _body, context) => {
      qc.setQueryData<Conversation>(['conversation', selectedId], old => old ? {
        ...old,
        messages: old.messages.map(item => item.id === context?.optimisticId ? message : item),
      } : old);
    },
    onError: (error, _body, context) => {
      if (context?.previous) qc.setQueryData(['conversation', selectedId], context.previous);
      if (context?.body) setText(context.body);
      setComposerError(apiError(error, 'Le message n’a pas pu être envoyé.'));
    },
    onSettled: () => {
      qc.invalidateQueries({queryKey: ['conversations', 'WHATSAPP']});
      qc.invalidateQueries({queryKey: ['conversation', selectedId]});
    },
  });

  const retry = useMutation({
    mutationFn: (messageId: number) => api.post<Message>(`/communications/messages/${messageId}/retry/`).then(r => r.data),
    onMutate: (messageId) => {
      setComposerError('');
      qc.setQueryData<Conversation>(['conversation', selectedId], old => old ? {
        ...old,
        messages: old.messages.map(item => item.id === messageId ? {...item, status: 'QUEUED', error_message: ''} : item),
      } : old);
    },
    onError: (error) => setComposerError(apiError(error, 'Le renvoi a échoué.')),
    onSettled: () => qc.invalidateQueries({queryKey: ['conversation', selectedId]}),
  });

  const suggest = useMutation({
    mutationFn: () => api.post<AiSuggestion>(`/communications/conversations/${selectedId}/ai-suggest/`).then(r => r.data),
    onSuccess: data => {
      setSuggestion(data);
      setText(data.reply || '');
      setComposerError('');
    },
    onError: error => setComposerError(apiError(error, 'La suggestion IA n’a pas pu être générée.')),
  });

  const submit = () => {
    const body = text.trim();
    if (!body || send.isPending || !current) return;
    if (!canSend) {
      setComposerError('WhatsApp n’est pas encore prêt pour l’envoi réel. Vérifiez les identifiants WhatsApp côté serveur.');
      return;
    }
    send.mutate(body);
  };

  const chooseConversation = (id: number) => {
    setSelectedId(id);
    setMobileChatOpen(true);
    setComposerError('');
  };

  const copySuggestion = async () => {
    if (!suggestion?.reply) return;
    try {
      await navigator.clipboard.writeText(suggestion.reply);
      setComposerError('');
    } catch {
      setComposerError('Copie impossible. Vous pouvez sélectionner le texte manuellement.');
    }
  };

  return <div className="inbox-page">
    <PageHeader
      eyebrow="MESSAGERIE WHATSAPP"
      title="Conversations clients"
      subtitle="Les messages WhatsApp arrivent ici. L’IA propose une réponse en malagasy ou en français, mais l’agent reste celui qui valide et envoie."
    />

    <div className={`wa-shell ${mobileChatOpen ? 'mobile-chat-open' : ''}`}>
      <aside className="wa-list" aria-label="Liste des conversations WhatsApp">
        <div className="wa-list-head">
          <div>
            <span>BOÎTE DE RÉCEPTION</span>
            <h2>WhatsApp</h2>
          </div>
          <div className="wa-total">{rows.length}</div>
        </div>
        <div className="wa-list-summary">
          <span>{unreadConversationCount} discussion{unreadConversationCount > 1 ? 's' : ''} non lue{unreadConversationCount > 1 ? 's' : ''}</span>
        </div>
        <div className="wa-search"><Search/><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Rechercher un client ou un message"/></div>
        <div className="wa-tabs single"><button type="button" className="active"><MessageCircle/> WhatsApp uniquement</button></div>
        <div className="wa-threads">
          {conversations.isLoading ? <Loading/> : conversations.isError ? <div className="wa-load-error"><CircleAlert/><b>Chargement impossible</b><button onClick={() => conversations.refetch()}>Réessayer</button></div> : rows.length ? rows.map(item => <button type="button" key={item.id} className={`wa-thread ${item.id === selectedId ? 'active' : ''}`} onClick={() => chooseConversation(item.id)}>
            <div className="wa-avatar whatsapp"><MessageCircle/></div>
            <div className="wa-thread-copy">
              <div><b>{item.customer_name || item.title || 'Client'}</b><time>{dateLabel(item.last_message_at)}</time></div>
              <p>{item.last_message_preview || 'Nouvelle conversation WhatsApp'}</p>
            </div>
            {item.unread_count > 0 && <span className="wa-unread">{item.unread_count}</span>}
          </button>) : <div className="wa-empty-list"><MessageCircle/><b>Aucune conversation WhatsApp</b><span>Les nouveaux messages WhatsApp apparaîtront automatiquement ici.</span></div>}
        </div>
      </aside>

      <section className="wa-chat" aria-label="Conversation ouverte">
        {selectedId && detail.isLoading ? <Loading/> : current ? <>
          <header className="wa-chat-head">
            <button className="wa-back" type="button" onClick={() => setMobileChatOpen(false)} aria-label="Retour aux conversations"><ArrowLeft/></button>
            <div className="wa-avatar whatsapp"><MessageCircle/></div>
            <div className="grow"><h3>{current.customer_name || current.title || 'Client'}</h3><span>WhatsApp · {current.language === 'mg' ? 'Malagasy' : 'Français'}</span></div>
            <div className={`wa-connection ${configured && canSend ? 'online' : demoSendEnabled ? 'demo' : 'offline'}`} title={configured && canSend ? 'WhatsApp prêt' : demoSendEnabled ? 'Mode démo activé' : 'WhatsApp à configurer côté serveur'}>
              {configured && canSend ? <Wifi/> : demoSendEnabled ? <LoaderCircle/> : <WifiOff/>}
              <span>{configured && canSend ? 'Connecté' : demoSendEnabled ? 'Mode démo' : 'Non connecté'}</span>
            </div>
          </header>

          {(!canSend && !demoSendEnabled) && <div className="wa-warning"><CircleAlert/><div><b>WhatsApp n’est pas prêt pour l’envoi réel</b><span>Les messages reçus restent visibles, mais l’envoi nécessite les identifiants WhatsApp côté backend.</span></div></div>}
          {demoSendEnabled && !configured && <div className="wa-warning demo"><CircleAlert/><div><b>Envoi de démonstration activé</b><span>Ce message sera envoyé dans un environnement de test interne.</span></div></div>}

          <div className="wa-messages">
            <div className="wa-day">AUJOURD’HUI</div>
            {current.messages.map(message => <div key={message.id} className={`wa-message-row ${message.direction === 'OUT' ? 'out' : 'in'}`}>
              <div className={`wa-bubble ${message.is_ai_generated ? 'ai' : ''} ${message.status === 'FAILED' ? 'failed' : ''}`}>
                {message.is_ai_generated && <small><Sparkles/> Suggestion IA envoyée</small>}
                {message.content_type && message.content_type !== 'TEXT' && <em>{message.content_type.replaceAll('_',' ')}</em>}
                <p>{message.body}</p>
                <footer><time>{timeLabel(message.created_at)}</time><MessageState message={message}/></footer>
                {message.status === 'FAILED' && message.id > 0 && <div className="wa-send-error"><span>{message.error_message || 'Envoi impossible'}</span><button type="button" disabled={retry.isPending} onClick={() => retry.mutate(message.id)}><RefreshCw/>Renvoyer</button></div>}
              </div>
            </div>)}
            <div ref={bottomRef}/>
          </div>

          {current.generated_order_id && <div className="wa-order-card"><ShoppingCart/><div><span>COMMANDE CRÉÉE</span><b>{current.generated_order_number}</b></div><Link to={`/orders?order=${current.generated_order_id}`}>Vérifier</Link></div>}

          <div className="wa-composer-zone">
            {suggestion && <div className="ai-suggestion-card"><div><Sparkles/><span>Suggestion IA · {suggestion.language === 'mg' ? 'Malagasy' : 'Français'} · {suggestion.intent?.replaceAll('_',' ') || 'analyse'}</span></div><p>{suggestion.reply}</p><button type="button" onClick={copySuggestion}><Copy/>Copier</button></div>}
            {composerError && <div className="wa-compose-error"><CircleAlert/><span>{composerError}</span></div>}
            <form className="wa-composer" onSubmit={event => {event.preventDefault(); submit();}}>
              <button type="button" className="ai-suggest-btn" disabled={!current || suggest.isPending} onClick={() => suggest.mutate()} title="Générer une suggestion IA">
                {suggest.isPending ? <LoaderCircle className="spin"/> : <Sparkles/>}
              </button>
              <textarea
                ref={textRef}
                rows={1}
                value={text}
                onChange={event => {setText(event.target.value); setComposerError('');}}
                onKeyDown={event => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault();
                    submit();
                  }
                }}
                placeholder={configured && canSend ? 'Écrire un message ou générer une suggestion IA…' : 'Écrivez une réponse, puis vérifiez la connexion WhatsApp côté serveur'}
              />
              <button type="submit" disabled={!text.trim() || send.isPending} aria-label="Envoyer le message" title="Envoyer">
                {send.isPending ? <LoaderCircle className="spin"/> : <Send/>}
              </button>
            </form>
            <span className="wa-composer-hint">Bouton ✨ pour proposer une réponse · Entrée pour envoyer · Maj + Entrée pour aller à la ligne</span>
          </div>
        </> : detail.isError ? <div className="wa-empty-chat"><CircleAlert/><h3>Conversation indisponible</h3><p>{apiError(detail.error)}</p><button className="btn btn-secondary" onClick={() => detail.refetch()}>Réessayer</button></div> : <div className="wa-empty-chat"><MessageCircle/><h3>Sélectionnez une conversation</h3><p>Les suggestions IA suivront la langue du client.</p></div>}
      </section>

      <aside className="wa-context">
        {current && <>
          <div className="wa-customer-avatar"><UserRound/></div>
          <h3>{current.customer_name || 'Client sans identité'}</h3>
          <span>{current.customer_phone || current.external_thread_id || 'Numéro WhatsApp'}</span>
          <div className="wa-context-grid">
            <div><Languages/><span>Langue</span><b>{current.language === 'mg' ? 'Malagasy' : 'Français'}</b></div>
            <div><Sparkles/><span>IA</span><b>Assistée</b></div>
          </div>
          <div className="wa-context-block"><span>Canal</span><b>WhatsApp</b><p>{configured && canSend ? 'Connexion prête pour les messages réels.' : 'Connexion WhatsApp à vérifier côté serveur.'}</p></div>
          <div className="wa-context-block"><span>Dernière intention</span><b>{current.last_intent?.replaceAll('_',' ') || 'En analyse'}</b></div>
          <div className="wa-context-block"><span>Assistance IA</span><p>L’IA analyse le dernier message et prépare une proposition. L’agent commercial relit, modifie puis envoie lui-même.</p></div>
          {current.generated_order_id ? <Link className="btn btn-primary full" to={`/orders?order=${current.generated_order_id}`}><ShoppingCart/>Voir la commande</Link> : <Link className="btn btn-secondary full" to="/new-order"><ShoppingCart/>Créer une commande</Link>}
        </>}
      </aside>
    </div>
  </div>;
}
