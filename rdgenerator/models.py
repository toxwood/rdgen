from django.db import models

class GithubRun(models.Model):
    id = models.IntegerField(verbose_name="ID",primary_key=True)
    uuid = models.CharField(verbose_name="uuid", max_length=100)
    status = models.CharField(verbose_name="status", max_length=100)
    github_run_id = models.BigIntegerField(null=True, blank=True)


ACCESS_MODES = [
    ('admin', 'Nur Admin'),
    ('users', 'Angemeldete Nutzer'),
    ('public', 'Öffentlich'),
]


class AccessSetting(models.Model):
    """Einzelner Datensatz mit dem aktuellen Zugriffsmodus des Generators."""
    mode = models.CharField(max_length=10, choices=ACCESS_MODES, default='admin')

    @classmethod
    def current_mode(cls):
        from django.conf import settings
        obj = cls.objects.filter(pk=1).first()
        return obj.mode if obj else settings.GENERATOR_ACCESS_DEFAULT

    @classmethod
    def set_mode(cls, mode):
        cls.objects.update_or_create(pk=1, defaults={'mode': mode})
