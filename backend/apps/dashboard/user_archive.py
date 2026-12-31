"""Removing an account so that it can be restored."""

import json

from django.apps import apps
from django.core import serializers
from django.db import IntegrityError, connection, router, transaction
from django.db.models.deletion import Collector
from rest_framework.authtoken.models import Token

from apps.accounts.models import User

from .models import DeletedUser


class RestoreError(Exception):
    """The account cannot be restored; the message says why."""


def _snapshot(user) -> dict:
    """Everything deleting this user would remove, and every link it would blank."""
    collector = Collector(using=router.db_for_write(User), origin=user)
    collector.collect([user])

    rows = [obj for objs in collector.data.values() for obj in objs]
    rows += [obj for queryset in collector.fast_deletes for obj in queryset]
    # Sign-in tokens stay dead. Auto-created join rows are restored with the object that owns them.
    rows = [obj for obj in rows if not isinstance(obj, Token) and not obj._meta.auto_created]

    links = []
    for (field, new_value), groups in collector.field_updates.items():
        pairs = [(obj.pk, getattr(obj, field.attname)) for group in groups for obj in group]
        if new_value is None and pairs:
            links.append({"model": field.model._meta.label_lower, "field": field.attname, "rows": pairs})

    return {
        "rows": json.loads(serializers.serialize("json", rows)),
        "links": json.loads(json.dumps(links, default=str)),
    }


@transaction.atomic
def archive_and_delete(user, deleted_by: str) -> DeletedUser:
    entry = DeletedUser.objects.create(
        user_id=user.pk,
        email=user.email,
        username=user.username,
        deleted_by=deleted_by,
        data=_snapshot(user),
    )
    user.delete()
    return entry


def restore(entry: DeletedUser) -> None:
    if User.objects.filter(email__iexact=entry.email).exists():
        raise RestoreError("Another account now uses this email address.")
    if User.objects.filter(username__iexact=entry.username).exists():
        raise RestoreError("Another account now uses this username.")

    try:
        with transaction.atomic():
            items = list(serializers.deserialize(
                "json", json.dumps(entry.data["rows"]), ignorenonexistent=True
            ))
            for item in items:
                if type(item.object)._base_manager.filter(pk=item.object.pk).exists():
                    raise RestoreError("Some of this account's records already exist.")
            for item in items:
                item.save()
            for link in entry.data["links"]:
                manager = apps.get_model(link["model"])._base_manager
                for pk, value in link["rows"]:
                    # Only where still blank, so nothing set since is overwritten.
                    manager.filter(pk=pk, **{f"{link['field']}__isnull": True}).update(**{link["field"]: value})
            connection.check_constraints()  # fail here, not at commit
            entry.delete()
    except IntegrityError as exc:
        # For example, a Clash they played in was hosted by an account deleted later.
        raise RestoreError(
            "Records this account depends on are missing. Restore related deleted accounts first."
        ) from exc
