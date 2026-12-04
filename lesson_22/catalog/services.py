import logging
from functools import partial

from catalog.models import Product
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

logger = logging.getLogger(__name__)
REDIS_UNAVAILABLE = (RedisConnectionError, RedisTimeoutError)


def _cached(key, load):
    try:
        value = cache.get(key)
    except REDIS_UNAVAILABLE:
        logger.warning('Redis недоступен при чтении кеша каталога.')
        return load()
    if value is not None:
        return value

    value = load()
    try:
        cache.set(key, value, timeout=settings.CATALOG_CACHE_TTL)
    except REDIS_UNAVAILABLE:
        logger.warning('Redis недоступен при записи кеша каталога.')
    return value


def visible_products(user):
    products = Product.objects.select_related('category')
    if user.has_perm('catalog.can_unpublish_product'):
        return products
    if user.is_authenticated:
        return products.filter(Q(is_published=True) | Q(owner=user))
    return products.filter(is_published=True)


def get_products_by_category(category_id: int) -> list[Product]:
    """Вернуть все товары категории в порядке каталога."""
    return _cached(
        f'category_{category_id}',
        lambda: list(Product.objects.filter(category_id=category_id).select_related('category')),
    )


def _product_detail_key(product):
    return f'product_detail_{product.pk}_{product.updated_at.isoformat()}'


def get_product_details(product: Product) -> Product:
    """Получить содержимое карточки после проверки доступа к товару."""
    details = Product.objects.only('name', 'description', 'image', 'price')
    return _cached(_product_detail_key(product), lambda: get_object_or_404(details, pk=product.pk))


def invalidate_catalog_cache(*, using, category_ids, product=None):
    keys = [f'category_{pk}' for pk in set(category_ids) if pk is not None]
    if product is not None and product.updated_at:
        keys.append(_product_detail_key(product))
    transaction.on_commit(partial(cache.delete_many, keys), using=using, robust=True)
