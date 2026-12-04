from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("quizzes", "0021_trainer_signup_and_report_mail")]
    operations = [
        migrations.AddField(model_name="questions", name="topic",
                            field=models.CharField(blank=True, db_default="", default="", max_length=80)),
    ]
