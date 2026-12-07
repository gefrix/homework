"""Проверки кеша каталога для тестового раннера Django."""

from unittest.mock import patch

from catalog.models import Category, Product
from catalog.services import get_products_by_category
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.shortcuts import get_object_or_404
from django.test import TestCase, override_settings
from django.urls import reverse
from redis.exceptions import ConnectionError


@override_settings(
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'catalog-tests'}},
    CATALOG_CACHE_TTL=23,
)
class CatalogCacheTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user(email='cache-owner@example.com')
        cls.reader = users.create_user(email='cache-reader@example.com')
        cls.category = Category.objects.create(name='Первая категория')
        cls.other_category = Category.objects.create(name='Вторая категория')
        cls.product = Product.objects.create(
            name='Опубликованный товар', category=cls.category, owner=cls.owner, price=180, is_published=True
        )
        cls.draft = Product.objects.create(name='Скрытый товар', category=cls.category, owner=cls.owner, price=190)
        cls.other = Product.objects.create(
            name='Товар другой категории', category=cls.other_category, owner=cls.owner, price=200, is_published=True
        )

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_category_service_caches_all_products_by_category_with_configured_ttl(self):
        key = f'category_{self.category.pk}'
        with patch('catalog.services.cache.set', wraps=cache.set) as cache_set, self.assertNumQueries(1):
            products = get_products_by_category(self.category.pk)
        self.assertEqual(products, [self.draft, self.product])
        cache_set.assert_called_once_with(key, products, timeout=23)
        self.assertEqual(cache.get(key), products)
        with self.assertNumQueries(0):
            self.assertEqual(get_products_by_category(self.category.pk), products)

    def test_empty_category_is_cached_and_missing_category_returns_404(self):
        category = Category.objects.create(name='Пустая категория')
        self.assertContains(self.client.get(reverse('catalog:category_products', args=[category.pk])), 'пока нет')
        self.assertEqual(cache.get(f'category_{category.pk}'), [])
        self.assertEqual(self.client.get(reverse('catalog:category_products', args=[999999])).status_code, 404)

    def test_category_and_product_cache_do_not_share_owner_access(self):
        category_url = reverse('catalog:category_products', args=[self.category.pk])
        published_url = reverse('catalog:product_detail', args=[self.product.pk])
        draft_url = reverse('catalog:product_detail', args=[self.draft.pk])
        update_url = reverse('catalog:product_update', args=[self.product.pk])

        self.client.force_login(self.owner)
        self.assertContains(self.client.get(category_url), self.draft.name)
        self.assertContains(self.client.get(draft_url), self.draft.name)
        self.assertContains(self.client.get(published_url), update_url)

        self.client.force_login(self.reader)
        response = self.client.get(category_url)
        self.assertContains(response, self.product.name)
        self.assertNotContains(response, self.draft.name)
        self.assertNotContains(response, self.other.name)
        self.assertEqual(self.client.get(draft_url).status_code, 404)
        self.assertNotContains(self.client.get(published_url), update_url)

        self.client.logout()
        self.assertNotContains(self.client.get(category_url), self.draft.name)
        self.assertEqual(self.client.get(published_url).status_code, 302)

    def test_product_detail_uses_cached_payload_until_product_changes(self):
        self.client.force_login(self.owner)
        detail = reverse('catalog:product_detail', args=[self.product.pk])
        with patch('catalog.services.get_object_or_404', wraps=get_object_or_404) as load_product:
            self.assertContains(self.client.get(detail), self.product.name)
            self.assertContains(self.client.get(detail), self.product.name)
            self.assertEqual(load_product.call_count, 1)

        with self.captureOnCommitCallbacks(execute=True):
            self.product.name = 'Обновлённый товар'
            self.product.save(update_fields=('name', 'updated_at'))
        self.assertContains(self.client.get(detail), 'Обновлённый товар')

    def test_product_move_invalidates_both_categories(self):
        keys = (f'category_{self.category.pk}', f'category_{self.other_category.pk}')
        get_products_by_category(self.category.pk)
        get_products_by_category(self.other_category.pk)
        with self.captureOnCommitCallbacks(execute=True):
            self.product.category = self.other_category
            self.product.save(update_fields=('category', 'updated_at'))
        for key in keys:
            self.assertIsNone(cache.get(key))
        self.assertIn(self.product, get_products_by_category(self.other_category.pk))

    def test_category_service_uses_database_during_redis_outage(self):
        with patch('catalog.services.cache.get', side_effect=ConnectionError), self.assertLogs('catalog.services'):
            self.assertEqual(get_products_by_category(self.category.pk), [self.draft, self.product])
