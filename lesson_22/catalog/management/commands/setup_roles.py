from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = 'Создаёт группы модераторов продуктов и контент-менеджеров.'

    @transaction.atomic
    def handle(self, *args, **options):
        roles = (
            ('Модератор продуктов', 'catalog', 'product', ('can_unpublish_product', 'delete_product')),
            (
                'Контент-менеджер',
                'blog',
                'blogpost',
                ('view_blogpost', 'add_blogpost', 'change_blogpost', 'delete_blogpost'),
            ),
        )
        for name, app_label, model, codenames in roles:
            permissions = list(
                Permission.objects.filter(
                    content_type__app_label=app_label,
                    content_type__model=model,
                    codename__in=codenames,
                )
            )
            if len(permissions) != len(codenames):
                raise CommandError('Выполните migrate перед настройкой групп.')
            group, _ = Group.objects.get_or_create(name=name)
            group.permissions.set(permissions)
            self.stdout.write(self.style.SUCCESS(f'Настроена группа «{name}».'))
