"""Find stored library files that no material points to. Lists them; ``--delete`` removes them."""

from django.core.management.base import BaseCommand, CommandError

from apps.materials.services import MaterialError, MaterialService


class Command(BaseCommand):
    help = "List (or with --delete, remove) stored material files that no material points to."

    def add_arguments(self, parser):
        parser.add_argument("--delete", action="store_true", help="Remove them. This cannot be undone.")

    def handle(self, *args, delete=False, **options):
        try:
            orphans = MaterialService.orphaned_files(delete=delete)
        except MaterialError as exc:
            raise CommandError(exc.detail)

        for key in orphans:
            self.stdout.write(key)
        verb = "Deleted" if delete else "Found"
        hint = "" if delete or not orphans else " Run again with --delete to remove them."
        self.stdout.write(f"{verb} {len(orphans)} orphaned file(s).{hint}")
