import uuid
import logging
from decimal import Decimal, InvalidOperation
from datetime import date
from io import BytesIO

from django.conf import settings

logger = logging.getLogger(__name__)
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.permissions import AllowAny

from accounts.models import User
from core.permissions import IsCashier, IsCashierOrManager, IsCompanyMember, IsManager
from core.viewsets import TenantModelViewSet
from crm.models import Customer
from operations.models import Notification

from .models import (
    CashClosure,
    Expense,
    Invoice,
    InvoiceItem,
    Order,
    Payment,
    PaymentPushRequest,
    Product,
    Quotation,
    StockMovement,
)
from .serializers import (
    CashClosureSerializer,
    CheckoutSerializer,
    ExpenseSerializer,
    InitiatePushSerializer,
    InvoiceSerializer,
    OrderSerializer,
    PaymentPushRequestSerializer,
    PaymentSerializer,
    ProductSerializer,
    QuotationSerializer,
    StockMovementSerializer,
)
from .services import apply_payment, prepare_order_for_payment
from .payment_providers import PaymentProviderError, create_mobile_payment


def ariary(value):
    return f"{int(value):,}".replace(',', ' ') + ' Ar'


def _document_color(value, fallback='#5B5CE2'):
    try:
        return colors.HexColor(str(value or fallback).strip())
    except (ValueError, TypeError):
        return colors.HexColor(fallback)


def _wrap_pdf_text(text, max_width, *, font='Helvetica', size=9):
    words = str(text or '').replace('\n', ' ').split()
    if not words:
        return ['—']
    lines = []
    current = words[0]
    for word in words[1:]:
        candidate = f'{current} {word}'
        if stringWidth(candidate, font, size) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _invoice_pdf_bytes(invoice):
    """Generate a clean A4 invoice that is suitable for download and printing."""
    stream = BytesIO()
    pdf = canvas.Canvas(stream, pagesize=A4)
    width, height = A4
    margin = 18 * mm
    primary = _document_color(invoice.company.primary_color)
    dark = colors.HexColor('#172033')
    muted = colors.HexColor('#697386')
    line = colors.HexColor('#DDE4EF')
    soft = colors.HexColor('#F5F7FB')
    green = colors.HexColor('#138A66')

    def footer(page_number):
        pdf.setStrokeColor(line)
        pdf.line(margin, 15 * mm, width - margin, 15 * mm)
        pdf.setFont('Helvetica', 7.5)
        pdf.setFillColor(muted)
        pdf.drawString(margin, 10 * mm, 'Document généré par SmartBiz AI Commerce')
        pdf.drawRightString(width - margin, 10 * mm, f'Page {page_number}')

    def brand_header(page_number, compact=False):
        band_height = 27 * mm if compact else 36 * mm
        pdf.setFillColor(primary)
        pdf.rect(0, height - band_height, width, band_height, fill=1, stroke=0)
        logo_drawn = False
        if invoice.company.logo:
            try:
                pdf.drawImage(
                    invoice.company.logo.path,
                    margin,
                    height - band_height + 7 * mm,
                    width=20 * mm,
                    height=20 * mm,
                    preserveAspectRatio=True,
                    anchor='c',
                    mask='auto',
                )
                logo_drawn = True
            except Exception:
                logo_drawn = False
        name_x = margin + (25 * mm if logo_drawn else 0)
        pdf.setFillColor(colors.white)
        pdf.setFont('Helvetica-Bold', 17 if compact else 20)
        pdf.drawString(name_x, height - 16 * mm, invoice.company.name[:45])
        pdf.setFont('Helvetica', 8)
        contact = ' · '.join(part for part in [invoice.company.phone, invoice.company.email] if part)
        if contact:
            pdf.drawString(name_x, height - 22 * mm, contact[:90])
        pdf.setFont('Helvetica-Bold', 15 if compact else 18)
        pdf.drawRightString(width - margin, height - 15 * mm, 'FACTURE')
        pdf.setFont('Helvetica', 9)
        pdf.drawRightString(width - margin, height - 22 * mm, invoice.number)
        if compact:
            pdf.setFont('Helvetica', 7)
            pdf.drawRightString(width - margin, height - 27 * mm, f'Suite · page {page_number}')
        return height - band_height - 9 * mm

    def table_header(y):
        pdf.setFillColor(dark)
        pdf.roundRect(margin, y - 9 * mm, width - 2 * margin, 9 * mm, 2 * mm, fill=1, stroke=0)
        pdf.setFillColor(colors.white)
        pdf.setFont('Helvetica-Bold', 8)
        pdf.drawString(margin + 4 * mm, y - 5.8 * mm, 'DÉSIGNATION')
        pdf.drawRightString(132 * mm, y - 5.8 * mm, 'QTÉ')
        pdf.drawRightString(165 * mm, y - 5.8 * mm, 'PRIX UNITAIRE')
        pdf.drawRightString(width - margin - 4 * mm, y - 5.8 * mm, 'MONTANT')
        return y - 9 * mm

    page_number = 1
    y = brand_header(page_number)

    # Seller and customer information.
    panel_top = y
    panel_height = 39 * mm
    panel_gap = 6 * mm
    panel_width = (width - 2 * margin - panel_gap) / 2
    pdf.setFillColor(soft)
    pdf.roundRect(margin, panel_top - panel_height, panel_width, panel_height, 3 * mm, fill=1, stroke=0)
    pdf.roundRect(margin + panel_width + panel_gap, panel_top - panel_height, panel_width, panel_height, 3 * mm, fill=1, stroke=0)

    pdf.setFillColor(primary)
    pdf.setFont('Helvetica-Bold', 7.5)
    pdf.drawString(margin + 5 * mm, panel_top - 7 * mm, 'FACTURÉ À')
    pdf.setFillColor(dark)
    pdf.setFont('Helvetica-Bold', 11)
    pdf.drawString(margin + 5 * mm, panel_top - 14 * mm, invoice.customer.display_name[:44])
    pdf.setFont('Helvetica', 8)
    customer_lines = [invoice.customer.address, invoice.customer.city, invoice.customer.phone, invoice.customer.email]
    cy = panel_top - 20 * mm
    for value in customer_lines:
        if value:
            pdf.setFillColor(muted)
            pdf.drawString(margin + 5 * mm, cy, str(value)[:70])
            cy -= 5 * mm

    info_x = margin + panel_width + panel_gap + 5 * mm
    pdf.setFillColor(primary)
    pdf.setFont('Helvetica-Bold', 7.5)
    pdf.drawString(info_x, panel_top - 7 * mm, 'DÉTAILS DE LA FACTURE')
    detail_rows = [
        ('Date d’émission', invoice.issue_date.strftime('%d/%m/%Y')),
        ('Échéance', invoice.due_date.strftime('%d/%m/%Y') if invoice.due_date else 'À réception'),
        ('Devise', 'Ariary malagasy (MGA)'),
        ('Statut', invoice.get_status_display()),
    ]
    iy = panel_top - 14 * mm
    for label, value in detail_rows:
        pdf.setFont('Helvetica', 8)
        pdf.setFillColor(muted)
        pdf.drawString(info_x, iy, label)
        pdf.setFont('Helvetica-Bold', 8)
        pdf.setFillColor(dark)
        pdf.drawRightString(width - margin - 5 * mm, iy, str(value))
        iy -= 6 * mm

    y = panel_top - panel_height - 9 * mm
    y = table_header(y)

    pdf.setStrokeColor(line)
    for item in invoice.items.all():
        description_lines = _wrap_pdf_text(item.description, 88 * mm, font='Helvetica', size=8.5)
        row_height = max(11 * mm, (len(description_lines) * 4.2 + 5) * mm)
        if y - row_height < 54 * mm:
            footer(page_number)
            pdf.showPage()
            page_number += 1
            y = brand_header(page_number, compact=True)
            y = table_header(y)
        pdf.setFillColor(colors.white)
        pdf.rect(margin, y - row_height, width - 2 * margin, row_height, fill=1, stroke=0)
        pdf.setStrokeColor(line)
        pdf.line(margin, y - row_height, width - margin, y - row_height)
        text_y = y - 6 * mm
        pdf.setFillColor(dark)
        pdf.setFont('Helvetica', 8.5)
        for text_line in description_lines:
            pdf.drawString(margin + 4 * mm, text_y, text_line)
            text_y -= 4.2 * mm
        pdf.setFont('Helvetica', 8.5)
        pdf.drawRightString(132 * mm, y - 7 * mm, f'{item.quantity:g}')
        pdf.drawRightString(165 * mm, y - 7 * mm, ariary(item.unit_price))
        pdf.setFont('Helvetica-Bold', 8.5)
        pdf.drawRightString(width - margin - 4 * mm, y - 7 * mm, ariary(item.line_total))
        y -= row_height

    totals_height = 49 * mm
    if y - totals_height < 34 * mm:
        footer(page_number)
        pdf.showPage()
        page_number += 1
        y = brand_header(page_number, compact=True)

    y -= 9 * mm
    totals_width = 78 * mm
    totals_x = width - margin - totals_width
    pdf.setFillColor(soft)
    pdf.roundRect(totals_x, y - totals_height, totals_width, totals_height, 3 * mm, fill=1, stroke=0)
    totals = [
        ('Sous-total', invoice.subtotal),
        ('Remise', -invoice.discount),
        ('Taxe', invoice.tax),
        ('Total', invoice.total),
        ('Déjà payé', invoice.amount_paid),
        ('Reste à payer', invoice.balance),
    ]
    ty = y - 8 * mm
    for index, (label, value) in enumerate(totals):
        is_total = label in {'Total', 'Reste à payer'}
        pdf.setFont('Helvetica-Bold' if is_total else 'Helvetica', 10 if is_total else 8.5)
        pdf.setFillColor(dark if label != 'Reste à payer' else primary)
        pdf.drawString(totals_x + 6 * mm, ty, label)
        pdf.drawRightString(totals_x + totals_width - 6 * mm, ty, ariary(value))
        if index == 2:
            pdf.setStrokeColor(line)
            pdf.line(totals_x + 6 * mm, ty - 3 * mm, totals_x + totals_width - 6 * mm, ty - 3 * mm)
            ty -= 2 * mm
        ty -= 6.5 * mm

    note_x = margin
    note_width = width - 2 * margin - totals_width - 8 * mm
    pdf.setFillColor(green if invoice.status == 'PAID' else primary)
    pdf.roundRect(note_x, y - 18 * mm, note_width, 18 * mm, 3 * mm, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont('Helvetica-Bold', 10)
    pdf.drawString(note_x + 5 * mm, y - 7 * mm, 'FACTURE PAYÉE' if invoice.status == 'PAID' else 'FACTURE À RÉGLER')
    pdf.setFont('Helvetica', 8)
    pdf.drawString(note_x + 5 * mm, y - 13 * mm, 'Merci pour votre confiance.' if invoice.status == 'PAID' else 'Merci de régler le solde indiqué sur la facture.')
    if invoice.notes:
        pdf.setFillColor(dark)
        pdf.setFont('Helvetica-Bold', 8)
        pdf.drawString(note_x, y - 27 * mm, 'Note')
        pdf.setFont('Helvetica', 7.5)
        note_lines = _wrap_pdf_text(invoice.notes, note_width, font='Helvetica', size=7.5)[:4]
        note_y = y - 33 * mm
        for note_line in note_lines:
            pdf.drawString(note_x, note_y, note_line)
            note_y -= 4 * mm

    footer(page_number)
    pdf.save()
    stream.seek(0)
    return stream.getvalue()


def _invoice_response(invoice, *, inline=False):
    response = HttpResponse(_invoice_pdf_bytes(invoice), content_type='application/pdf')
    disposition = 'inline' if inline else 'attachment'
    response['Content-Disposition'] = f'{disposition}; filename="Facture-{invoice.number}.pdf"'
    response['Cache-Control'] = 'private, no-store'
    return response


def _invoice_number(company):
    sequence = Invoice.objects.filter(company=company).count() + 1
    number = f'FAC-{date.today().year}-{sequence:06d}'
    while Invoice.objects.filter(company=company, number=number).exists():
        sequence += 1
        number = f'FAC-{date.today().year}-{sequence:06d}'
    return number


class ProductViewSet(TenantModelViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    search_fields = ['sku', 'barcode', 'name', 'brand', 'category']
    ordering_fields = ['name', 'stock', 'sale_price', 'created_at']
    permission_classes = [IsCompanyMember]

    def get_queryset(self):
        queryset = super().get_queryset()
        include_inactive = self.request.query_params.get('include_inactive') == '1'
        if not include_inactive:
            queryset = queryset.filter(is_active=True)
        return queryset

    def _require_manager(self):
        role = str(getattr(self.request.user, 'role', '') or '').upper()
        if not self.request.user.is_superuser and role != 'MANAGER':
            raise PermissionDenied('Seul le manager peut gérer le catalogue des produits.')

    def perform_create(self, serializer):
        self._require_manager()
        serializer.save(company=self.request.user.company)

    def perform_update(self, serializer):
        self._require_manager()
        serializer.save()

    def perform_destroy(self, instance):
        """Soft-delete products so old invoices and orders stay valid."""
        self._require_manager()
        instance.is_active = False
        instance.save(update_fields=['is_active', 'updated_at'])

    @action(detail=True, methods=['post'], permission_classes=[IsManager], url_path='reorder')
    def reorder(self, request, pk=None):
        self._require_manager()
        product = self.get_object()
        if product.product_type != 'PRODUCT':
            raise ValidationError('Seuls les produits stockables peuvent être recommandés.')
        try:
            quantity = Decimal(str(request.data.get('quantity', '0')))
            unit_cost = Decimal(str(request.data.get('unit_cost', product.purchase_price or 0)))
        except (InvalidOperation, TypeError):
            raise ValidationError('Quantité ou coût unitaire invalide.')
        if quantity <= 0:
            raise ValidationError('La quantité doit être supérieure à zéro.')
        if unit_cost < 0:
            raise ValidationError('Le coût unitaire ne peut pas être négatif.')
        method = str(request.data.get('method') or 'CASH').upper()[:30]
        reference = str(request.data.get('reference') or f'REAPP-{uuid.uuid4().hex[:8].upper()}')[:100]
        amount = quantity * unit_cost
        with transaction.atomic():
            product = Product.objects.select_for_update().get(pk=product.pk, company=request.user.company)
            if unit_cost != product.purchase_price:
                product.purchase_price = unit_cost
                product.save(update_fields=['purchase_price', 'updated_at'])
            movement = StockMovement.objects.create(
                company=product.company,
                product=product,
                movement_type='IN',
                quantity=quantity,
                reference=reference,
                notes=f'Réapprovisionnement validé depuis le catalogue par {request.user.get_full_name() or request.user.username}.',
                created_by=request.user,
            )
            movement.apply()
            expense = Expense.objects.create(
                company=product.company,
                category='Réapprovisionnement stock',
                description=f'Réapprovisionnement {quantity:g} × {product.name}',
                amount=amount,
                expense_date=timezone.localdate(),
                method=method,
                reference=reference,
            )
        product.refresh_from_db()
        return Response({
            'product': ProductSerializer(product, context={'request': request}).data,
            'movement': StockMovementSerializer(movement, context={'request': request}).data,
            'expense': ExpenseSerializer(expense, context={'request': request}).data,
        }, status=201)


class StockMovementViewSet(TenantModelViewSet):
    queryset = StockMovement.objects.select_related('product').all()
    serializer_class = StockMovementSerializer
    permission_classes = [IsManager]
    http_method_names = ['get', 'head', 'options']


class QuotationViewSet(TenantModelViewSet):
    queryset = Quotation.objects.prefetch_related('items').select_related('customer').all()
    serializer_class = QuotationSerializer
    search_fields = ['number', 'customer__first_name', 'customer__last_name']
    ordering_fields = ['created_at', 'total', 'valid_until']


class InvoiceViewSet(TenantModelViewSet):
    queryset = Invoice.objects.prefetch_related('items', 'payments').select_related(
        'customer', 'company'
    ).all()
    serializer_class = InvoiceSerializer
    search_fields = ['number', 'customer__first_name', 'customer__last_name', 'customer__business_name']
    ordering_fields = ['issue_date', 'due_date', 'total', 'created_at']
    http_method_names = ['get', 'head', 'options']

    @action(detail=True, methods=['get'])
    def pdf(self, request, pk=None):
        invoice = self.get_object()
        return _invoice_response(
            invoice,
            inline=request.query_params.get('disposition') == 'inline',
        )


class OrderViewSet(TenantModelViewSet):
    queryset = Order.objects.select_related(
        'customer', 'agent', 'cashier', 'invoice', 'company', 'source_conversation'
    ).prefetch_related('items', 'items__product', 'invoice__payments', 'push_requests')
    serializer_class = OrderSerializer
    search_fields = ['number', 'customer__first_name', 'customer__last_name', 'customer__phone']
    ordering_fields = ['created_at', 'total', 'status']
    filterset_fields = ['status', 'channel', 'agent']

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if user.role == 'AGENT':
            return queryset.filter(agent=user)
        if user.role == 'DELIVERY':
            return queryset.none()
        if user.role == 'CASHIER':
            return queryset.filter(
                status__in=[
                    Order.Status.AWAITING_PAYMENT,
                    Order.Status.PUSH_PENDING,
                    Order.Status.PARTIAL,
                    Order.Status.PAID,
                ]
            )
        return queryset

    def perform_create(self, serializer):
        if self.request.user.role != 'AGENT' and not self.request.user.is_superuser:
            raise PermissionDenied('Seul l’agent commercial peut créer une commande.')
        serializer.save()

    def perform_update(self, serializer):
        if self.request.user.role != 'AGENT' and not self.request.user.is_superuser:
            raise PermissionDenied('Seul l’agent commercial peut modifier une commande brouillon.')
        serializer.save()

    @action(detail=True, methods=['post'], url_path='send-to-cashier')
    def send_to_cashier(self, request, pk=None):
        if request.user.role != 'AGENT' and not request.user.is_superuser:
            raise PermissionDenied('Action réservée à l’agent commercial.')
        order = self.get_object()
        if order.agent_id != request.user.id and not request.user.is_superuser:
            raise PermissionDenied('Cette commande appartient à un autre agent.')
        order = prepare_order_for_payment(order=order, actor=request.user, notify_cashiers=True)
        return Response(OrderSerializer(order, context={'request': request}).data)

    @action(detail=True, methods=['post'], permission_classes=[IsCashier], url_path='checkout')
    def checkout(self, request, pk=None):
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        method = serializer.validated_data['method']
        if method in {'MVOLA', 'ORANGE_MONEY', 'AIRTEL_MONEY'}:
            raise ValidationError('Utilisez le paiement Push pour Mobile Money.')
        order = apply_payment(
            order=self.get_object(),
            amount=serializer.validated_data['amount'],
            method=method,
            reference=serializer.validated_data.get('reference', ''),
            cashier=request.user,
        )
        return Response(OrderSerializer(order, context={'request': request}).data)

    @action(detail=True, methods=['get'], url_path='invoice')
    def invoice_document(self, request, pk=None):
        order = self.get_object()
        if not order.invoice_id:
            raise ValidationError('Aucune facture n’est liée à cette commande.')
        return _invoice_response(
            order.invoice,
            inline=request.query_params.get('disposition') == 'inline',
        )

    @action(detail=True, methods=['post'], permission_classes=[IsCashier], url_path='initiate-push')
    def initiate_push(self, request, pk=None):
        serializer = InitiatePushSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            order = Order.objects.select_for_update().get(
                pk=self.get_object().pk
            )
            order.invoice  # Force load invoice
            if order.status not in {Order.Status.AWAITING_PAYMENT, Order.Status.PARTIAL}:
                raise ValidationError('Cette commande n’est pas disponible pour un paiement Push.')
            if not order.invoice_id:
                raise ValidationError('Aucune facture liée à cette commande.')
            amount = serializer.validated_data['amount']
            if amount > order.invoice.balance:
                raise ValidationError('Le montant dépasse le reste à payer.')
            external_reference = f'PUSH-{uuid.uuid4().hex[:12].upper()}'
            try:
                provider_result = create_mobile_payment(
                    order=order,
                    provider=serializer.validated_data['provider'],
                    phone=serializer.validated_data['phone'],
                    amount=amount,
                    reference=external_reference,
                )
            except PaymentProviderError as exc:
                raise ValidationError(str(exc)) from exc
            push = PaymentPushRequest.objects.create(
                company=order.company,
                order=order,
                provider=serializer.validated_data['provider'],
                phone=serializer.validated_data['phone'],
                amount=amount,
                external_reference=external_reference,
                notification_token=provider_result.get('notificationToken', ''),
                payment_link=provider_result.get('paymentLink', ''),
                requested_by=request.user,
                provider_payload=provider_result,
            )
            order.status = Order.Status.PUSH_PENDING
            order.save(update_fields=['status', 'updated_at'])
        return Response(
            {
                'push': PaymentPushRequestSerializer(push).data,
                'order': OrderSerializer(order, context={'request': request}).data,
                'demo_mode': provider_result.get('mode') == 'demo',
                'payment_link': push.payment_link,
                'message': 'Demande créée. Le code secret reste uniquement dans l’interface de l’opérateur.',
            },
            status=201,
        )

    @action(detail=True, methods=['post'], permission_classes=[IsCashier], url_path='confirm-push')
    def confirm_push(self, request, pk=None):
        """Simule le webhook d'approbation du fournisseur en environnement de démonstration."""
        if (
            getattr(settings, 'PAYMENT_PUSH_MODE', 'demo') != 'demo'
            or str(getattr(settings, 'PAYMENT_PROVIDER', 'demo')).lower() != 'demo'
        ):
            raise PermissionDenied('En production, la confirmation vient uniquement du webhook du prestataire.')
        request_id = request.data.get('request_id')
        push = PaymentPushRequest.objects.filter(
            company=request.user.company,
            order=self.get_object(),
            id=request_id,
            status=PaymentPushRequest.Status.PENDING,
        ).first()
        if not push:
            raise ValidationError('Demande Push introuvable ou déjà traitée.')
        push.status = PaymentPushRequest.Status.APPROVED
        push.confirmed_at = timezone.now()
        push.save(update_fields=['status', 'confirmed_at', 'updated_at'])
        order = apply_payment(
            order=push.order,
            amount=push.amount,
            method=push.provider,
            reference=push.external_reference,
            cashier=request.user,
        )
        return Response(
            {
                'push': PaymentPushRequestSerializer(push).data,
                'order': OrderSerializer(order, context={'request': request}).data,
            }
        )

    @action(detail=True, methods=['post'], permission_classes=[IsCashier], url_path='decline-push')
    def decline_push(self, request, pk=None):
        request_id = request.data.get('request_id')
        push = PaymentPushRequest.objects.filter(
            company=request.user.company,
            order=self.get_object(),
            id=request_id,
            status=PaymentPushRequest.Status.PENDING,
        ).first()
        if not push:
            raise ValidationError('Demande Push introuvable ou déjà traitée.')
        push.status = PaymentPushRequest.Status.DECLINED
        push.save(update_fields=['status', 'updated_at'])
        order = push.order
        order.status = Order.Status.AWAITING_PAYMENT
        order.save(update_fields=['status', 'updated_at'])
        return Response({'push': PaymentPushRequestSerializer(push).data})

    @action(detail=True, methods=['get'])
    def receipt(self, request, pk=None):
        order = self.get_object()
        if order.status not in {Order.Status.PAID, Order.Status.READY, Order.Status.DELIVERED}:
            raise ValidationError('Le reçu est disponible après le paiement complet.')
        stream = BytesIO()
        pdf = canvas.Canvas(stream, pagesize=A4)
        width, height = A4
        pdf.setFont('Helvetica-Bold', 20)
        pdf.drawString(20 * mm, height - 25 * mm, order.company.name)
        pdf.setFont('Helvetica-Bold', 15)
        pdf.drawRightString(width - 20 * mm, height - 25 * mm, 'REÇU DE PAIEMENT')
        pdf.setFont('Helvetica', 10)
        pdf.drawString(20 * mm, height - 37 * mm, f'Reçu : {order.receipt_number}')
        pdf.drawString(20 * mm, height - 43 * mm, f'Commande : {order.number}')
        pdf.drawString(20 * mm, height - 49 * mm, f'Client : {order.customer.display_name if order.customer else "Client sans identité"}')
        pdf.drawString(20 * mm, height - 55 * mm, f'Caissier : {order.cashier.get_full_name() or order.cashier.username}')
        y = height - 72 * mm
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(20 * mm, y, 'Article')
        pdf.drawRightString(140 * mm, y, 'Qté')
        pdf.drawRightString(195 * mm, y, 'Montant')
        y -= 8 * mm
        pdf.setFont('Helvetica', 9)
        for item in order.items.all():
            pdf.drawString(20 * mm, y, item.description[:55])
            pdf.drawRightString(140 * mm, y, str(item.quantity))
            pdf.drawRightString(195 * mm, y, ariary(item.line_total))
            y -= 7 * mm
        y -= 5 * mm
        pdf.setFont('Helvetica-Bold', 13)
        pdf.drawRightString(195 * mm, y, f'TOTAL PAYÉ : {ariary(order.amount_paid)}')
        pdf.setFont('Helvetica', 9)
        pdf.drawString(20 * mm, 20 * mm, 'Merci pour votre achat.')
        pdf.save()
        stream.seek(0)
        response = HttpResponse(stream.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{order.receipt_number}.pdf"'
        return response

    @action(detail=False, methods=['get'], permission_classes=[IsCashier], url_path='cashier-queue')
    def cashier_queue(self, request):
        orders = self.get_queryset().filter(
            status__in=[
                Order.Status.AWAITING_PAYMENT,
                Order.Status.PUSH_PENDING,
                Order.Status.PARTIAL,
            ]
        ).order_by('created_at')
        return Response(OrderSerializer(orders, many=True, context={'request': request}).data)


def _payment_method_from_papi(value, fallback='OTHER'):
    normalized = str(value or fallback or '').upper().replace('-', '_').replace(' ', '_')
    aliases = {'ARTEL_MONEY': 'AIRTEL_MONEY', 'AIRTEL': 'AIRTEL_MONEY', 'ORANGE': 'ORANGE_MONEY'}
    normalized = aliases.get(normalized, normalized)
    allowed = {'MVOLA', 'ORANGE_MONEY', 'AIRTEL_MONEY', 'CARD', 'BANK', 'OTHER'}
    return normalized if normalized in allowed else 'OTHER'


@api_view(['POST'])
@permission_classes([AllowAny])
def papi_payment_webhook(request):
    reference = str(request.data.get('paymentReference', '')).strip()
    token = str(request.data.get('notificationToken', '')).strip()
    status_value = str(request.data.get('paymentStatus', '')).upper()
    currency = str(request.data.get('currency', '')).upper()
    amount = request.data.get('amount')
    if not reference or not token:
        return Response({'detail': 'Notification incomplète.'}, status=400)
    with transaction.atomic():
        # Lock only the PaymentPushRequest row to avoid FOR UPDATE on nullable joins.
        push = PaymentPushRequest.objects.select_for_update().filter(external_reference=reference).first()
        # If found, load related objects separately (avoids outer join locking issues).
        if push:
            push = PaymentPushRequest.objects.select_related('order', 'order__invoice', 'requested_by').get(pk=push.pk)
        if not push:
            return Response({'detail': 'Référence inconnue.'}, status=404)
        if push.notification_token != token:
            return Response({'detail': 'Jeton de notification invalide.'}, status=403)
        if currency != 'MGA' or int(amount or 0) != int(push.amount):
            return Response({'detail': 'Montant ou devise invalide.'}, status=409)
        if push.status == PaymentPushRequest.Status.APPROVED:
            return Response({'received': True, 'idempotent': True})
        push.provider_payload = request.data
        if status_value == 'SUCCESS':
            push.status = PaymentPushRequest.Status.APPROVED
            push.confirmed_at = timezone.now()
            cashier = push.requested_by
            if not cashier or cashier.role != User.Role.CASHIER:
                cashier = User.objects.filter(
                    company=push.company, role=User.Role.CASHIER, is_active=True
                ).first()
            if not cashier:
                return Response({'detail': 'Aucun caissier actif.'}, status=409)
            order = apply_payment(
                order=push.order,
                amount=push.amount,
                method=_payment_method_from_papi(request.data.get('paymentMethod'), push.provider),
                reference=str(request.data.get('merchantPaymentReference', reference)),
                cashier=cashier,
            )
        elif status_value == 'FAILED':
            push.status = PaymentPushRequest.Status.FAILED
            order = push.order
            order.status = Order.Status.AWAITING_PAYMENT
            order.save(update_fields=['status', 'updated_at'])
        else:
            push.status = PaymentPushRequest.Status.PENDING
        push.save(update_fields=['status', 'confirmed_at', 'provider_payload', 'updated_at'])
    return Response({'received': True})


class PaymentViewSet(TenantModelViewSet):
    queryset = Payment.objects.select_related('invoice').all()
    serializer_class = PaymentSerializer
    permission_classes = [IsCashierOrManager]
    http_method_names = ['get', 'head', 'options']


class PaymentPushRequestViewSet(TenantModelViewSet):
    queryset = PaymentPushRequest.objects.select_related('order', 'requested_by').all()
    serializer_class = PaymentPushRequestSerializer
    permission_classes = [IsCashierOrManager]
    http_method_names = ['get', 'head', 'options']


class CashClosureViewSet(TenantModelViewSet):
    queryset = CashClosure.objects.select_related('cashier').all()
    serializer_class = CashClosureSerializer
    permission_classes = [IsCashier]
    http_method_names = ['get', 'post', 'head', 'options']

    def perform_create(self, serializer):
        today = timezone.localdate()
        if CashClosure.objects.filter(
            company=self.request.user.company,
            cashier=self.request.user,
            closure_date=today,
        ).exists():
            raise ValidationError('La caisse a déjà été clôturée aujourd’hui.')
        payments = Payment.objects.filter(
            company=self.request.user.company,
            paid_at__date=today,
        )
        cash_total = payments.filter(method='CASH').aggregate(value=Sum('amount'))['value'] or 0
        mobile_total = payments.filter(
            method__in=['MVOLA', 'ORANGE_MONEY', 'AIRTEL_MONEY']
        ).aggregate(value=Sum('amount'))['value'] or 0
        bank_total = payments.filter(method__in=['BANK', 'CARD', 'CHEQUE']).aggregate(
            value=Sum('amount')
        )['value'] or 0
        serializer.save(
            company=self.request.user.company,
            cashier=self.request.user,
            closure_date=today,
            theoretical_cash=cash_total,
            mobile_total=mobile_total,
            bank_total=bank_total,
            transaction_count=payments.count(),
        )

    @action(detail=False, methods=['get'], url_path='today')
    def today(self, request):
        closure = self.get_queryset().filter(
            cashier=request.user, closure_date=timezone.localdate()
        ).first()
        return Response(CashClosureSerializer(closure).data if closure else None)


class ExpenseViewSet(TenantModelViewSet):
    queryset = Expense.objects.all()
    serializer_class = ExpenseSerializer
    permission_classes = [IsManager]
