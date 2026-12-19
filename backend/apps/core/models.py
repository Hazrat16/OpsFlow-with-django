import uuid

from django.db import models


class BaseModel(models.Model):
    """UUID primary key + created/updated timestamps for every domain model.

    `abstract = True` means Django creates no table for this class: each
    subclass gets these three columns in its own table. It's inheritance of
    field definitions, not a shared table or a JOIN.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)  # set once, on INSERT
    updated_at = models.DateTimeField(auto_now=True)  # set on every save()

    class Meta:
        abstract = True
