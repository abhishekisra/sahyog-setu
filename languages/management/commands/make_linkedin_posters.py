from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Redraw the LinkedIn posters (donors, CSR, NGO, founders) with today's impact numbers."

    def handle(self, *a, **k):
        from languages.linkedin_posters import make
        self.stdout.write("made: " + ", ".join(make()))
