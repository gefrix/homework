from catalog.forms import ProductForm
from catalog.models import Contact, Product
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView


def visible_products(user):
    products = Product.objects.select_related('category')
    if user.has_perm('catalog.can_unpublish_product'):
        return products
    if user.is_authenticated:
        return products.filter(Q(is_published=True) | Q(owner=user))
    return products.filter(is_published=True)


class ProductListView(ListView):
    """Отобразить каталог товаров с постраничной навигацией."""

    model = Product
    template_name = 'catalog/home.html'
    context_object_name = 'products'
    paginate_by = 4

    def get_queryset(self):
        products = visible_products(self.request.user)
        print('Последние пять товаров:', list(products[:5]))
        return products


class ProductDetailView(LoginRequiredMixin, DetailView):
    """Показать подробную информацию о выбранном товаре."""

    model = Product
    template_name = 'catalog/product_detail.html'
    context_object_name = 'product'

    def get_queryset(self):
        return visible_products(self.request.user)


class ProductCreateView(LoginRequiredMixin, CreateView):
    """Создать товар из данных валидной формы."""

    model = Product
    form_class = ProductForm
    template_name = 'catalog/product_form.html'

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)

    def get_success_url(self) -> str:
        return reverse('catalog:product_detail', kwargs={'pk': self.object.pk})


class ProductOwnerRequiredMixin(LoginRequiredMixin):
    additional_permission = None

    def get_object(self, queryset=None):
        product = super().get_object(queryset)
        user = self.request.user
        if product.owner_id != user.pk and not (
            self.additional_permission and user.has_perm(self.additional_permission)
        ):
            raise PermissionDenied
        return product


@method_decorator(transaction.atomic, name='post')
class ProductUpdateView(ProductOwnerRequiredMixin, UpdateView):
    """Отредактировать товар из данных валидной формы."""

    model = Product
    form_class = ProductForm
    template_name = 'catalog/product_form.html'

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method in ('POST', 'PUT'):
            # Keep the publication status in sync with concurrent moderation.
            queryset = queryset.select_for_update()
        return queryset

    def get_success_url(self) -> str:
        return reverse('catalog:product_detail', kwargs={'pk': self.object.pk})


class ProductDeleteView(ProductOwnerRequiredMixin, DeleteView):
    """Удалить товар после подтверждения."""

    model = Product
    additional_permission = 'catalog.delete_product'
    template_name = 'catalog/product_confirm_delete.html'
    success_url = reverse_lazy('catalog:home')


class ProductUnpublishView(LoginRequiredMixin, PermissionRequiredMixin, DetailView):
    """Показать статус публикации и разрешить модератору снять товар с публикации."""

    model = Product
    permission_required = 'catalog.can_unpublish_product'
    template_name = 'catalog/product_moderation.html'

    def post(self, request, *args, **kwargs):
        product = self.get_object()
        Product.objects.filter(pk=product.pk, is_published=True).update(
            is_published=False,
            updated_at=timezone.now(),
        )
        return redirect('catalog:product_detail', pk=product.pk)


class ContactView(View):
    """Отобразить контакты и обработать форму обратной связи."""

    template_name = 'catalog/contacts.html'

    def get(self, request: HttpRequest) -> HttpResponse:
        return render(
            request,
            self.template_name,
            {'contact': Contact.objects.filter(is_active=True).first(), 'success_message': ''},
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        form_data = {
            'name': request.POST.get('name', '').strip(),
            'phone': request.POST.get('phone', '').strip(),
            'message': request.POST.get('message', '').strip(),
        }
        print(f'Получены данные формы: {form_data}')
        return render(
            request,
            self.template_name,
            {
                'contact': Contact.objects.filter(is_active=True).first(),
                'success_message': 'Спасибо! Ваше сообщение успешно отправлено.',
            },
        )
