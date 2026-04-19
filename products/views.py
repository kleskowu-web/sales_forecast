"""products/views.py"""
from django.views.generic import DetailView, ListView
from products.models import Product
from forecasts.models import SalesForecast
from django.utils import timezone


class ProductListView(ListView):
    model               = Product
    template_name       = 'products/product_list.html'
    context_object_name = 'products'
    paginate_by         = 20

    def get_queryset(self):
        qs = Product.objects.filter(is_active=True)
        q  = self.request.GET.get('q')
        if q:
            qs = qs.filter(name__icontains=q) | qs.filter(product_code__icontains=q)
        return qs.order_by('product_code')


class ProductDetailView(DetailView):
    model               = Product
    template_name       = 'products/product_detail.html'
    context_object_name = 'product'
    pk_url_kwarg        = 'product_code'

    def get_context_data(self, **kwargs):
        ctx     = super().get_context_data(**kwargs)
        today   = timezone.localdate()
        ctx['forecasts'] = SalesForecast.objects.filter(
            product=self.object,
            forecast_year__gte=today.year,
        ).order_by('forecast_year', 'forecast_month')[:3]
        return ctx
