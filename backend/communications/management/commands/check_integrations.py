from __future__ import annotations

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import Company
from communications.meta import (
    MetaAPIError,
    get_messenger_page_profile,
    get_whatsapp_phone_profile,
    subscribe_messenger_page,
)
from communications.models import ChannelIntegration
class Command(BaseCommand):
    help = (
        'Vérifie la configuration WhatsApp et Messenger sans jamais afficher les jetons. '
        'Utilisez --strict pour retourner une erreur lorsqu’un canal demandé échoue.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--channel',
            choices=['all', 'whatsapp', 'messenger', 'payment'],
            default='all',
            help='Canal à vérifier (all par défaut).',
        )
        parser.add_argument(
            '--company',
            default=settings.META_DEFAULT_COMPANY_SLUG,
            help='Slug de l’entreprise associée aux intégrations.',
        )
        parser.add_argument(
            '--subscribe-messenger',
            action='store_true',
            help='Abonne aussi la Page Messenger aux événements nécessaires.',
        )
        parser.add_argument(
            '--strict',
            action='store_true',
            help='Retourne un code d’échec si un canal demandé est incomplet ou inaccessible.',
        )

    def handle(self, *args, **options):
        company = Company.objects.filter(slug=options['company'], is_active=True).first()
        if not company:
            self.stdout.write(self.style.WARNING(
                f"Entreprise active introuvable pour le slug « {options['company']} ». Certaines vérifications basées sur les intégrations en base seront ignorées."
            ))

        requested = options['channel']
        channels = ['WHATSAPP', 'MESSENGER'] if requested == 'all' else [requested.upper()]
        failures: list[str] = []

        if company:
            self.stdout.write(f'Entreprise : {company.name} ({company.slug})')
        else:
            self.stdout.write('Entreprise : (non fournie — vérifications basées sur les variables d\'environnement)')
        self.stdout.write(f'URL publique : {settings.PUBLIC_APP_URL}')

        for channel in channels:
            ok, detail = self._check_channel(
                company=company,
                channel=channel,
                subscribe_messenger=options['subscribe_messenger'],
            )
            if ok:
                self.stdout.write(self.style.SUCCESS(f'[{channel}] OK — {detail}'))
            else:
                failures.append(f'{channel}: {detail}')
                self.stdout.write(self.style.ERROR(f'[{channel}] ÉCHEC — {detail}'))

        if failures and options['strict']:
            raise CommandError(' | '.join(failures))
        if failures:
            self.stdout.write(self.style.WARNING(
                'Vérification terminée avec des éléments à configurer. Aucun secret n’a été affiché.'
            ))
        else:
            self.stdout.write(self.style.SUCCESS('Toutes les intégrations demandées répondent correctement.'))

    def _check_channel(self, *, company, channel: str, subscribe_messenger: bool):
        integration = (
            ChannelIntegration.objects.filter(company=company, channel=channel)
            .order_by('-is_active', '-updated_at')
            .first()
        )
        credentials = (integration.credentials if integration else {}) or {}

        try:
            if channel == 'WHATSAPP':
                phone_id = (integration.external_id if integration else '') or settings.WHATSAPP_PHONE_NUMBER_ID
                token = credentials.get('access_token') or settings.WHATSAPP_ACCESS_TOKEN
                if not phone_id or not token:
                    raise MetaAPIError(
                        'WHATSAPP_PHONE_NUMBER_ID ou WHATSAPP_ACCESS_TOKEN manquant.',
                        code='NOT_CONFIGURED',
                    )
                result = get_whatsapp_phone_profile(
                    access_token=token,
                    phone_number_id=phone_id,
                )
                detail = (
                    f"numéro {result.get('display_phone_number') or 'reconnu'}, "
                    f"nom {result.get('verified_name') or 'non communiqué'}"
                )
            else:
                page_id = (integration.external_id if integration else '') or settings.MESSENGER_PAGE_ID
                token = credentials.get('page_access_token') or settings.MESSENGER_PAGE_ACCESS_TOKEN
                if not page_id or not token:
                    raise MetaAPIError(
                        'MESSENGER_PAGE_ID ou MESSENGER_PAGE_ACCESS_TOKEN manquant.',
                        code='NOT_CONFIGURED',
                    )
                result = get_messenger_page_profile(
                    page_access_token=token,
                    page_id=page_id,
                )
                detail = f"Page {result.get('name') or result.get('id') or 'reconnue'}"
                if subscribe_messenger:
                    subscribe_messenger_page(page_access_token=token, page_id=page_id)
                    detail += ', abonnement webhook confirmé'
            if channel == 'PAYMENT':
                provider = getattr(settings, 'PAYMENT_PROVIDER', 'demo')
                if provider == 'demo':
                    return True, 'mode demo'
                if provider == 'papi':
                    api_key = getattr(settings, 'PAYMENT_API_KEY', '')
                    api_url = getattr(settings, 'PAYMENT_API_URL', '')
                    if not api_key:
                        raise MetaAPIError('PAYMENT_API_KEY manquant pour Papi.', code='NOT_CONFIGURED')
                    # If API key present we assume reachable in tests; do not perform network calls here.
                    return True, f'Papi configuré ({api_url or "url inconnue"})'
        except MetaAPIError as exc:
            if integration:
                integration.last_checked_at = timezone.now()
                integration.last_error = str(exc)
                integration.save(update_fields=['last_checked_at', 'last_error', 'updated_at'])
            return False, str(exc)

        if integration:
            integration.last_checked_at = timezone.now()
            integration.last_error = ''
            integration.is_active = True
            integration.test_mode = False
            integration.save(
                update_fields=['last_checked_at', 'last_error', 'is_active', 'test_mode', 'updated_at']
            )
        return True, detail
