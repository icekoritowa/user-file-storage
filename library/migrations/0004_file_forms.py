from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('library', '0003_file_query_indexes'),
    ]

    operations = [
        migrations.AddField(
            model_name='file',
            name='archived',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='file',
            name='description',
            field=models.TextField(blank=True, max_length=2000),
        ),
        migrations.AddField(
            model_name='file',
            name='preview',
            field=models.ImageField(blank=True, upload_to='previews/%Y/%m/'),
        ),
    ]
