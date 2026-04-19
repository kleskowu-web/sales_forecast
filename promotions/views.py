"""promotions/views.py"""
from django.views.generic import DetailView, ListView
from promotions.models import Promotion


class PromotionListView(ListView):
    model               = Promotion
    template_name       = 'promotions/promotion_list.html'
    context_object_name = 'promotions'
    queryset            = Promotion.objects.filter(is_active=True).order_by('-start_date')


class PromotionDetailView(DetailView):
    model               = Promotion
    template_name       = 'promotions/promotion_detail.html'
    context_object_name = 'promotion'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['promo_products'] = self.object.products.select_related('product').all()
        return ctx
