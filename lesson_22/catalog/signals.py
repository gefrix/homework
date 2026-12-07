from catalog.models import Category, Product
from catalog.services import invalidate_catalog_cache
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver


@receiver(pre_save, sender=Product)
def remember_product_category(sender, instance, using, raw, update_fields, **kwargs):
    instance._previous_category_id = None
    if raw or instance.pk is None:
        return
    if update_fields is None or {'category', 'category_id'} & update_fields:
        instance._previous_category_id = (
            sender.objects.using(using).filter(pk=instance.pk).values_list('category_id', flat=True).first()
        )


@receiver(post_save, sender=Product)
@receiver(post_delete, sender=Product)
def evict_product_cache(sender, instance, using, **kwargs):
    invalidate_catalog_cache(
        using=using,
        category_ids=(instance.category_id, getattr(instance, '_previous_category_id', None)),
        product=instance,
    )


@receiver(post_save, sender=Category)
@receiver(post_delete, sender=Category)
def evict_category_cache(sender, instance, using, **kwargs):
    invalidate_catalog_cache(using=using, category_ids=(instance.pk,))
