import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("quizzes", "0022_question_topic"),
        ("states", "0005_districttranslation_statetranslation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="QuizSession",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=12, unique=True)),
                ("lang", models.CharField(default="en", max_length=10)),
                ("village", models.CharField(blank=True, default="", max_length=120)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("closes_at", models.DateTimeField()),
                ("closed", models.BooleanField(default=False)),
                ("quiz", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="sessions", to="quizzes.quizzes")),
                ("training", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="sessions", to="quizzes.training")),
                ("started_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="quiz_sessions", to=settings.AUTH_USER_MODEL)),
                ("state", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to="states.states")),
                ("district", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to="states.district")),
            ],
        ),
        migrations.CreateModel(
            name="SessionParticipant",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("mobile_hash", models.CharField(max_length=64)),
                ("mobile_last4", models.CharField(blank=True, default="", max_length=4)),
                ("joined_at", models.DateTimeField(auto_now_add=True)),
                ("session", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="participants", to="quizzes.quizsession")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={"unique_together": {("session", "mobile_hash")}},
        ),
    ]
