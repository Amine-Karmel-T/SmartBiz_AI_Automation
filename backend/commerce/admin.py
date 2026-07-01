from django.contrib import admin
from .models import Product,StockMovement,Quotation,QuotationItem,Invoice,InvoiceItem,Payment,Expense
admin.site.register([Product,StockMovement,Quotation,QuotationItem,Invoice,InvoiceItem,Payment,Expense])
