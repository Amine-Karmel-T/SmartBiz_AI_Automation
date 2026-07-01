def _resolve_company(channel: str, business_external_id: str):
    """Resout l'entreprise basee sur le phone_number_id recu de Meta.
    
    Strategie:
    1. Chercher un ChannelIntegration actif avec le external_id exact
    2. Verifier si le business_external_id correspond au WHATSAPP_PHONE_NUMBER_ID configure
    3. Fallback a l'entreprise par defaut (META_DEFAULT_COMPANY_SLUG) MEME SI les IDs ne correspondent pas
       (Cela permet le mode test/dev quand Meta envoie des payloads de test)
    4. Fallback final a la premiere entreprise active
    """
    logger.debug('_resolve_company called: channel=%s, business_external_id=%s', channel, business_external_id)
    
    # Etape 1: Chercher un ChannelIntegration correspondant
    if business_external_id:
        integration = (
            ChannelIntegration.objects.filter(
                channel=channel,
                external_id=str(business_external_id),
                is_active=True,
            )
            .select_related('company')
            .first()
        )
        if integration:
            logger.info('[_resolve_company] ChannelIntegration trouvee pour %s/%s -> company=%s', 
                        channel, business_external_id, integration.company.slug)
            return integration.company, integration
        else:
            logger.debug('[_resolve_company] Aucun ChannelIntegration actif pour %s/%s', channel, business_external_id)
    
    # Etape 2: Verifier si c'est le phone_number_id configure dans l'environnement
    env_external_id = settings.WHATSAPP_PHONE_NUMBER_ID if channel == 'WHATSAPP' else settings.MESSENGER_PAGE_ID
    logger.debug('[_resolve_company] env_external_id for %s = %s', channel, env_external_id)
    
    if business_external_id and env_external_id:
        if str(business_external_id) == str(env_external_id):
            logger.info('[_resolve_company] business_external_id CORRESPOND a env_external_id pour %s (production)', channel)
        else:
            logger.warning('[_resolve_company] business_external_id %s ne correspond PAS a env_external_id %s pour %s (peut etre un test Meta)',
                           business_external_id, env_external_id, channel)
            logger.info('[_resolve_company] Continuer quand meme avec fallback (mode test/dev)')
    
    # Etape 3: Fallback a l'entreprise par defaut
    # Note: on fait le fallback MEME SI les IDs ne correspondent pas (mode test/dev)
    default_slug = settings.META_DEFAULT_COMPANY_SLUG
    logger.debug('[_resolve_company] Tentative: entreprise par defaut (slug=%s)', default_slug)
    company = Company.objects.filter(slug=default_slug, is_active=True).first()
    if company:
        logger.info('[_resolve_company] Entreprise par defaut trouvee: %s', company.slug)
        integration = ChannelIntegration.objects.filter(company=company, channel=channel, is_active=True).first()
        if integration:
            logger.info('[_resolve_company] ChannelIntegration actif trouve pour %s dans %s', channel, company.slug)
        else:
            logger.info('[_resolve_company] Aucun ChannelIntegration actif pour %s, mais retournant company par fallback (mode test/dev)', channel)
        return company, integration
    else:
        logger.warning('[_resolve_company] Entreprise par defaut NOT found (slug=%s)', default_slug)
    
    # Etape 4: Fallback final a la premiere entreprise active
    logger.debug('[_resolve_company] Tentative fallback: premiere entreprise active')
    company = Company.objects.filter(is_active=True).first()
    if company:
        logger.info('[_resolve_company] Fallback: premiere entreprise active trouvee: id=%s, slug=%s', company.id, company.slug)
        integration = ChannelIntegration.objects.filter(company=company, channel=channel, is_active=True).first()
        if integration:
            logger.info('[_resolve_company] ChannelIntegration actif trouve pour %s dans fallback company %s', channel, company.slug)
        else:
            logger.info('[_resolve_company] Aucun ChannelIntegration actif, retournant company par fallback final', channel)
        return company, integration
    
    logger.error('[_resolve_company] ERREUR: Aucune entreprise active trouvee pour %s/%s', channel, business_external_id)
    return None, None
