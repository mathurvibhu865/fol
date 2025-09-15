

# from django.db import models
# from django.db.models.functions import Lower
# from django.utils import timezone
# from django.utils.text import slugify
# from autoslug import AutoSlugField
# # ---------- Base ----------

# class SoftDeleteModel(models.Model):
#     is_deleted = models.BooleanField(default=False)
#     deleted_at = models.DateTimeField(null=True, blank=True)

#     created_on = models.DateTimeField(auto_now_add=True)
#     updated_on = models.DateTimeField(auto_now=True)

#     # store creator from UserService without FK
#     created_by_id = models.IntegerField(null=True, blank=True)
#     created_by_username = models.CharField(max_length=150, blank=True)

#     class Meta:
#         abstract = True

#     def delete(self, using=None, keep_parents=False):
#         self.is_deleted = True
#         self.deleted_at = timezone.now()
#         self.save(update_fields=["is_deleted", "deleted_at"])


# # ---------- Taxonomy ----------

# class Folder(SoftDeleteModel):
#     name   = models.CharField(max_length=200)
#     slug   = AutoSlugField(populate_from='name', max_length=220)
#     parent = models.ForeignKey("self", null=True, blank=True,
#                                on_delete=models.CASCADE, related_name="children")

#     # scope (match your tenant hierarchy)
#     organization_id = models.IntegerField(null=True, blank=True)
#     company_id      = models.IntegerField(null=True, blank=True)
#     site_id         = models.IntegerField(null=True, blank=True)

#     class Meta:
#         constraints = [
#             models.UniqueConstraint(
#                 Lower("slug"), "parent", "site_id",
#                 name="uniq_folder_slug_parent_site_ci",
#             )
#         ]
#         indexes = [models.Index(fields=["site_id", "parent"])]
#         ordering = ["name"]

#     def save(self, *args, **kwargs):
#         if not self.slug:
#             self.slug = slugify(self.name)[:220] or "folder"
#         super().save(*args, **kwargs)

#     def __str__(self):
#         return self.name


# class Tag(SoftDeleteModel):
#     name = models.CharField(max_length=64)
#     slug = AutoSlugField(populate_from='name', max_length=70)
#     site_id = models.IntegerField(null=True, blank=True)

#     class Meta:
#         constraints = [
#             models.UniqueConstraint(Lower("slug"), "site_id", name="uniq_tag_slug_site_ci")
#         ]
#         ordering = ["name"]

#     def save(self, *args, **kwargs):
#         if not self.slug:
#             self.slug = slugify(self.name)[:70] or "tag"
#         super().save(*args, **kwargs)

#     def __str__(self):
#         return self.name


# # ---------- Documents ----------

# def doc_upload_path(instance, filename: str) -> str:
#     safe = (filename or "file").replace("/", "_")
#     code = getattr(getattr(instance, "document", None), "code", "doc")
#     ver  = getattr(instance, "version", "orig")
#     site = getattr(instance, "site_id", None) or getattr(getattr(instance, "document", None), "site_id", "na")
#     return f"docs/{site}/{code}/{ver}/{safe}"


# class Document(SoftDeleteModel):
#     STATUS_CHOICES = [("draft", "Draft"), ("published", "Published"), ("archived", "Archived")]

#     title = models.CharField(max_length=255)
#     code  = AutoSlugField(populate_from='title', max_length=80, help_text="Unique per site")

#     description = models.TextField(blank=True)
#     status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")

#     folder = models.ForeignKey(Folder, null=True, blank=True,
#                                on_delete=models.SET_NULL, related_name="documents")
#     tags   = models.ManyToManyField("Tag", through="DocumentTag", blank=True)

#     organization_id = models.IntegerField(null=True, blank=True)
#     company_id      = models.IntegerField(null=True, blank=True)
#     entity_id       = models.IntegerField(null=True, blank=True)
#     site_id         = models.IntegerField(null=True, blank=True)

#     # denormalized info for quick listing
#     current_version = models.PositiveIntegerField(default=0)
#     mime_type       = models.CharField(max_length=120, blank=True)
#     size_bytes      = models.BigIntegerField(default=0)
#     checksum        = models.CharField(max_length=64, blank=True)

#     # simple check-out lock (no cross-service FK)
#     checked_out_by_id = models.IntegerField(null=True, blank=True)
#     checked_out_by_username = models.CharField(max_length=150, blank=True)
#     checked_out_at = models.DateTimeField(null=True, blank=True)

#     class Meta:
#         constraints = [
#             models.UniqueConstraint(Lower("code"), "site_id", name="uniq_document_code_site_ci")
#         ]
#         indexes = [
#             models.Index(fields=["site_id", "folder"]),
#             models.Index(fields=["status"]),
#         ]
#         ordering = ["title"]

#     def __str__(self):
#         return self.title

#     def add_version(self, *, file, uploaded_by_id=None, uploaded_by_username="",
#                     note="", mime_type="", checksum="", size=None):
#         next_ver = (self.current_version or 0) + 1
#         dv = DocumentVersion.objects.create(
#             document=self,
#             version=next_ver,
#             file=file,
#             uploaded_by_id=uploaded_by_id,
#             uploaded_by_username=uploaded_by_username,
#             note=note,
#             mime_type=mime_type or self.mime_type,
#             checksum=checksum or self.checksum,
#             size_bytes=size if size is not None else self.size_bytes,
#             site_id=self.site_id,
#         )
#         self.current_version = next_ver
#         self.mime_type = dv.mime_type or self.mime_type
#         self.size_bytes = dv.size_bytes or self.size_bytes
#         self.checksum = dv.checksum or self.checksum
#         self.save(update_fields=["current_version", "mime_type", "size_bytes", "checksum", "updated_on"])
#         return dv


# class DocumentVersion(SoftDeleteModel):
#     document   = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
#     version    = models.PositiveIntegerField()
#     file       = models.FileField(upload_to=doc_upload_path, max_length=500)

#     note       = models.CharField(max_length=255, blank=True)
#     mime_type  = models.CharField(max_length=120, blank=True)
#     checksum   = models.CharField(max_length=64, blank=True)
#     size_bytes = models.BigIntegerField(default=0)

#     uploaded_by_id = models.IntegerField(null=True, blank=True)
#     uploaded_by_username = models.CharField(max_length=150, blank=True)

#     site_id = models.IntegerField(null=True, blank=True)

#     class Meta:
#         constraints = [models.UniqueConstraint("document", "version", name="uniq_doc_version")]
#         ordering = ["-version"]

#     def __str__(self):
#         return f"{self.document.code} v{self.version}"


# class DocumentTag(models.Model):
#     document = models.ForeignKey(Document, on_delete=models.CASCADE)
#     tag      = models.ForeignKey(Tag, on_delete=models.CASCADE)

#     class Meta:
#         unique_together = [("document", "tag")]
#         indexes = [models.Index(fields=["tag_id", "document_id"])]


# # ---------- Sharing / ACL ----------

# class DocumentShare(SoftDeleteModel):
#     document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="share")

#     user_id       = models.IntegerField(null=True, blank=True)
#     role_id       = models.IntegerField(null=True, blank=True)
#     department_id = models.IntegerField(null=True, blank=True)

#     can_view     = models.BooleanField(default=True)
#     can_edit     = models.BooleanField(default=False)
#     can_download = models.BooleanField(default=True)
#     can_delete   = models.BooleanField(default=False)

#     class Meta:
#         indexes = [
#             models.Index(fields=["document", "user_id"]),
#             models.Index(fields=["document", "role_id"]),
#             models.Index(fields=["document", "department_id"]),
#         ]


# # ---------- Templates (optional) ----------

# class Template(SoftDeleteModel):
#     code = AutoSlugField(populate_from='name', max_length=80, unique=True)
#     name = models.CharField(max_length=150)
#     description = models.TextField(blank=True)
#     engine = models.CharField(
#         max_length=20,
#         choices=[("jinja", "Jinja2"), ("docx", "DOCX Merge")],
#         default="jinja",
#     )
#     body_text = models.TextField(blank=True)     # for jinja templates
#     file = models.FileField(upload_to="doc_templates/", blank=True)  # for .docx
#     defaults = models.JSONField(default=dict, blank=True)

#     class Meta:
#         ordering = ["name"]

#     def __str__(self):
#         return self.name


# # ---------- Audit ----------

# class ActivityLog(models.Model):
#     ACTIONS = [
#         ("create", "Create"),
#         ("update", "Update"),
#         ("delete", "Delete"),
#         ("restore", "Restore"),
#         ("checkout", "Check out"),
#         ("checkin", "Check in"),
#         ("download", "Download"),
#         ("share", "Share/Permission change"),
#     ]
#     document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="activities")
#     actor_id = models.IntegerField(null=True, blank=True)
#     actor_username = models.CharField(max_length=150, blank=True)
#     action   = models.CharField(max_length=32, choices=ACTIONS)
#     at       = models.DateTimeField(auto_now_add=True)
#     meta     = models.JSONField(default=dict, blank=True)

#     class Meta:
#         indexes = [models.Index(fields=["document", "at"]), models.Index(fields=["action"])]
#         ordering = ["-at"]




from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError

# ---------- Config ----------

from django.db import models
from django.core.exceptions import ValidationError
from django.contrib.postgres.fields import ArrayField  # needs PostgreSQL
def doc_upload_path(instance, filename):
    # Customize folder structure if needed
    return f"documents/{filename}"

class MyModel(models.Model):
    file = models.FileField(max_length=500, upload_to=doc_upload_path)


class FileMime(models.TextChoices):
    PDF  = "application/pdf", "PDF"
    PNG  = "image/png", "PNG"
    JPEG = "image/jpeg", "JPEG"
    WEBP = "image/webp", "WEBP"
    GIF  = "image/gif", "GIF"

class FileConfig(models.Model):
    max_size_mb = models.PositiveIntegerField(default=5)
    allowed_types = ArrayField(
        base_field=models.CharField(max_length=64, choices=FileMime.choices),
        default=["application/pdf"],
        help_text="Select one or more MIME types allowed for uploads"
    )

    def allowed_types_list(self):
        return list(self.allowed_types or [])

# ---------- Folder ----------

class Folder(models.Model):
    name = models.CharField(max_length=255)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="children"
    )
    is_common = models.BooleanField(default=False)  # visible to all

    def __str__(self):
        return self.name


# ---------- File ----------

def validate_file(file):
    config = FileConfig.objects.first()
    if not config:
        return

    max_size = config.max_size_mb * 1024 * 1024
    if file.size > max_size:
        raise ValidationError(f"File size cannot exceed {config.max_size_mb} MB.")

    allowed_types = config.allowed_types_list()
    if allowed_types and hasattr(file, "content_type"):
        if file.content_type not in allowed_types:
            raise ValidationError(f"Unsupported file type: {file.content_type}")


class File(models.Model):
    folder = models.ForeignKey(
        Folder, null=True, blank=True, on_delete=models.CASCADE, related_name="files"
    )
    name = models.CharField(max_length=255)
    file = models.FileField(upload_to="uploads/", validators=[validate_file])

    # 👇 allow null/blank because we will set it automatically
    uploaded_by_id = models.PositiveIntegerField(null=True, blank=True, db_index=True)

    uploaded_at = models.DateTimeField(auto_now_add=True)
    is_common = models.BooleanField(default=False)

    def __str__(self):
        return self.name


# ---------- Personal Sharing ----------

class FileShare(models.Model):
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="shares")

    # replaced user FKs with integer ids
    shared_by_id = models.PositiveIntegerField(db_index=True)
    shared_with_id = models.PositiveIntegerField(db_index=True)

    shared_at = models.DateTimeField(auto_now_add=True)

    # Permissions
    can_view = models.BooleanField(default=True)
    can_edit = models.BooleanField(default=False)
    can_download = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)

    class Meta:
        unique_together = (("file", "shared_with_id"),)

    def __str__(self):
        return f"{self.file.name} → {self.shared_with_id}"


# ---------- Audit Log ----------

class AuditLog(models.Model):
    ACTIONS = [
        ("create", "Create"),
        ("update", "Update"),
        ("delete", "Delete"),
        ("share", "Share"),
        ("download", "Download")
    ]

    # replaced user FK with integer id (nullable to mimic SET_NULL behavior)
    user_id = models.PositiveIntegerField(null=True, blank=True, db_index=True)

    file = models.ForeignKey(File, null=True, blank=True, on_delete=models.CASCADE)
    folder = models.ForeignKey(Folder, null=True, blank=True, on_delete=models.CASCADE)
    action = models.CharField(max_length=20, choices=ACTIONS)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user_id} {self.action} at {self.timestamp}"