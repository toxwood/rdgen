from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rdgenerator', '0002_githubrun_github_run_id'),
    ]

    operations = [
        migrations.CreateModel(
            name='AccessSetting',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('mode', models.CharField(choices=[('admin', 'Nur Admin'), ('users', 'Angemeldete Nutzer'), ('public', 'Öffentlich')], default='admin', max_length=10)),
            ],
        ),
    ]
