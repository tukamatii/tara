from django.core.management.base import BaseCommand, CommandError

from kegs.demo import DemoDisabled, reset_demo_data


class Command(BaseCommand):
    help = "Стирает клиентов, кеги и движения и заполняет базу демо-данными"

    def handle(self, *args, **options):
        try:
            simulation = reset_demo_data()
        except DemoDisabled as error:
            raise CommandError(str(error)) from error
        self.stdout.write(
            f"Demo data ready: {len(simulation.customers)} customers, "
            f"{len(simulation.kegs)} kegs, {len(simulation.movements)} movements"
        )
