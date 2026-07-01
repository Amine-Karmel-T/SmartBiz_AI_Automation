@extend_schema(
    request=None,
    responses={200: inline_serializer(name='MetaWebhookResponse', fields={'received': serializers.BooleanField()})},
)
@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def meta_webhook(request, channel):
    channel = channel.upper()
    if channel != 'WHATSAPP':
        logger.warning('Webhook recu pour un canal non active : %s', channel)
        return Response({'detail': 'Seul le webhook WhatsApp est active.'}, status=404)
    
    if request.method == 'GET':
        mode = request.query_params.get('hub.mode')
        token = request.query_params.get('hub.verify_token')
        challenge = request.query_params.get('hub.challenge')
        logger.info('[webhook-GET] Meta verification: mode=%s, token=%s', mode, 'present' if token else 'missing')
        verify_ok = bool(challenge is not None and mode == 'subscribe' and (
            (token and settings.META_VERIFY_TOKEN and token == settings.META_VERIFY_TOKEN) or
            (token and settings.META_APP_SECRET and token == settings.META_APP_SECRET)
        ))
        if verify_ok:
            logger.info('[webhook-GET] Verification SUCCESS, retournant challenge')
            return HttpResponse(str(challenge), content_type='text/plain')
        logger.warning('[webhook-GET] Verification FAILED')
        return Response({'detail': 'Verification refusee.'}, status=403)

    logger.info('[webhook-POST] ===== WEBHOOK %s RECU (%s bytes) =====', channel, len(request.body or b''))
    
    if not settings.META_APP_SECRET and not settings.DEBUG:
        logger.error('[webhook-POST] META_APP_SECRET non configure, rejete')
        return Response({'detail': 'META_APP_SECRET non configure.'}, status=503)
    
    if settings.META_APP_SECRET:
        signature = request.headers.get('X-Hub-Signature-256')
        logger.debug('[webhook-POST] X-Hub-Signature-256 header: %s', 'present' if signature else 'MISSING')
        if not verify_meta_signature(request.body, signature):
            logger.error('[webhook-POST] SIGNATURE INVALIDE pour %s', channel)
            return Response({'detail': 'Signature Meta invalide.'}, status=403)
        logger.info('[webhook-POST] Signature verifiee OK pour %s', channel)
    
    try:
        payload = json.loads(request.body or b'{}')
        logger.debug('[webhook-POST] JSON parse OK')
    except json.JSONDecodeError as e:
        logger.error('[webhook-POST] JSON INVALIDE: %s', str(e))
        return Response({'detail': 'JSON invalide.'}, status=400)
    
    logger.debug('[webhook-POST] Payload structure: entry count=%d', len(payload.get('entry', [])))
    for idx, entry in enumerate(payload.get('entry', [])):
        for chg_idx, change in enumerate(entry.get('changes', [])):
            value = change.get('value', {})
            phone_id = value.get('metadata', {}).get('phone_number_id', 'N/A')
            msg_count = len(value.get('messages', []))
            status_count = len(value.get('statuses', []))
            contact_count = len(value.get('contacts', []))
            logger.debug('[webhook-POST] Entry %d, Change %d: phone_number_id=%s, messages=%d, statuses=%d, contacts=%d',
                        idx, chg_idx, phone_id, msg_count, status_count, contact_count)
            
            for msg_idx, msg in enumerate(value.get('messages', [])):
                msg_from = msg.get('from')
                msg_id = msg.get('id')
                msg_type = msg.get('type')
                text_body = msg.get('text', {}).get('body', '') if msg_type == 'text' else '(non-texte)'
                logger.debug('[webhook-POST] Message[%d]: from=%s, id=%s, type=%s, text_preview=%s',
                            msg_idx, msg_from, msg_id, msg_type, text_body[:60] if text_body else 'EMPTY')

    logger.info('[webhook-POST] Appel parse_whatsapp_payload...')
    incoming, statuses = parse_whatsapp_payload(payload)
    logger.info('[webhook-POST] PARSE RESULT: %d incoming messages, %d status updates', len(incoming), len(statuses))
    
    if not incoming and not statuses:
        logger.warning('[webhook-POST] Payload vide apres parsing (rien a traiter)')
    
    for msg_idx, item in enumerate(incoming):
        logger.info('[webhook-POST] Incoming[%d]: channel=%s, sender=%s, msg_id=%s, text=%s..., business_id=%s',
                   msg_idx, item.channel, item.sender_id, item.message_id, 
                   item.text[:60] if item.text else 'EMPTY', item.business_external_id)
    
    updated_statuses = sum(_apply_status_update(row) for row in statuses)
    logger.debug('[webhook-POST] Status updates traites: %d', updated_statuses)

    created_count = 0
    ignored_count = 0
    for item in incoming:
        try:
            logger.info('[webhook-POST-MSG] Debut traitement: channel=%s, sender=%s, msg_id=%s, business_id=%s', 
                        item.channel, item.sender_id, item.message_id, item.business_external_id)
            
            company, integration = _resolve_company(item.channel, item.business_external_id)
            if not company:
                logger.error('[webhook-POST-MSG] ERREUR: Company non resolue pour %s/%s (sender=%s, msg_id=%s)', 
                             item.channel, item.business_external_id, item.sender_id, item.message_id)
                ignored_count += 1
                continue
            
            logger.info('[webhook-POST-MSG] Company resolue: %s (id=%s)', company.slug, company.id)
            
            agent = User.objects.filter(company=company, role=User.Role.AGENT, is_active=True).first()
            logger.debug('[webhook-POST-MSG] Agent trouve: %s', agent.username if agent else 'AUCUN')
            
            customer = Customer.objects.filter(company=company, phone=item.sender_id).first()
            if not customer:
                name_parts = (item.sender_name or '').strip().split(' ', 1)
                customer = Customer.objects.create(
                    company=company,
                    first_name=name_parts[0] if name_parts else '',
                    last_name=name_parts[1] if len(name_parts) > 1 else '',
                    phone=item.sender_id,
                    code=(f'{item.channel[:2]}-{item.sender_id}')[:100],
                    preferred_language=detect_language(item.text),
                    assigned_to=agent,
                )
                logger.info('[webhook-POST-MSG] Customer cree: %s (%s)', customer.code, customer.id)
            else:
                logger.debug('[webhook-POST-MSG] Customer existant: %s', customer.code)
            
            language = detect_language(item.text, fallback=customer.preferred_language or 'fr')
            logger.debug('[webhook-POST-MSG] Language detect: %s', language)
            
            conversation, created_conv = Conversation.objects.get_or_create(
                company=company,
                channel=item.channel,
                external_thread_id=item.sender_id,
                defaults={
                    'customer': customer,
                    'title': f'{item.channel.title()} — {customer.display_name or item.sender_id}',
                    'language': language,
                    'mode': 'HUMAN',
                    'ai_enabled': False,
                    'assigned_to': agent,
                },
            )
            
            if created_conv:
                logger.info('[webhook-POST-MSG] Conversation CREEE: %s (%s)', conversation.id, item.sender_id)
            else:
                logger.debug('[webhook-POST-MSG] Conversation existante: %s', conversation.id)
            
            update_fields = []
            if not conversation.customer_id:
                conversation.customer = customer
                update_fields.append('customer')
            if not conversation.assigned_to_id and agent:
                conversation.assigned_to = agent
                update_fields.append('assigned_to')
            
            now = timezone.now()
            conversation.language = language
            conversation.last_message_at = now
            conversation.last_inbound_at = now
            update_fields.extend(['language', 'last_message_at', 'last_inbound_at', 'updated_at'])
            conversation.save(update_fields=list(dict.fromkeys(update_fields)))
            logger.debug('[webhook-POST-MSG] Conversation mise a jour: %d champs', len(set(update_fields)))

            message, created = Message.objects.get_or_create(
                company=company,
                external_id=item.message_id,
                defaults={
                    'conversation': conversation,
                    'direction': 'IN',
                    'sender_name': item.sender_name or customer.display_name or 'Client',
                    'body': item.text,
                    'content_type': item.content_type,
                    'language': language,
                    'status': 'RECEIVED',
                    'is_read': False,
                    'metadata': {
                        'source': 'meta-webhook',
                        'business_external_id': item.business_external_id,
                        **(item.metadata or {}),
                    },
                },
            )
            
            if created:
                created_count += 1
                logger.info('[webhook-POST-MSG] Message ENREGISTRE en base: %s (%s)', item.message_id, message.id)
            else:
                logger.warning('[webhook-POST-MSG] Message deja existe en base (duplicate): %s', item.message_id)
        
        except Exception as exc:
            logger.exception('[webhook-POST-MSG] EXCEPTION lors du traitement de %s/%s: %s', item.channel, item.message_id, exc)
            ignored_count += 1
            continue
    
    logger.info('[webhook-POST] ===== WEBHOOK %s COMPLETE: created=%d, statuses_updated=%d, ignored=%d =====', 
               channel, created_count, updated_statuses, ignored_count)
    
    return Response({
        'received': True,
        'created': created_count,
        'statuses_updated': updated_statuses,
        'ignored': ignored_count,
    })
