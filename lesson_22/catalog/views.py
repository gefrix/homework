from catalog.forms import ProductForm
from catalog.models import Category, Contact, Product
from catalog.services import get_product_details, get_products_by_category, visible_products
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView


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

    def get_context_data(self, **kwargs):
        return super().get_context_data(categories=Category.objects.all(), **kwargs)


class CategoryProductListView(DetailView):
    """Показать товары выбранной категории, доступные текущему посетителю."""

    model = Category
    template_name = 'catalog/category_products.html'
    context_object_name = 'category'

    def get_context_data(self, **kwargs):
        category_id = self.object.pk
        visible_ids = set(
            visible_products(self.request.user).filter(category_id=category_id).values_list('pk', flat=True)
        )
        products = [item for item in get_products_by_category(category_id) if item.pk in visible_ids]
        return super().get_context_data(products=products, **kwargs)


class ProductDetailView(LoginRequiredMixin, DetailView):
    """Показать подробную информацию о выбранном товаре."""

    model = Product
    template_name = 'catalog/product_detail.html'
    context_object_name = 'product'

    def get_queryset(self):
        return visible_products(self.request.user).only(
            'owner_id', 'is_published', 'created_at', 'updated_at', 'category__name'
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(details=get_product_details(self.object), **kwargs)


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

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        product = self.get_object(Product.objects.select_for_update())
        if product.is_published:
            product.is_published = False
            product.save(update_fields=('is_published', 'updated_at'))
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
